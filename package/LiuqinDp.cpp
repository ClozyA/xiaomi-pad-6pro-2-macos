// SPDX-License-Identifier: BSD-2-Clause-Patent
// liuqin DPTX0. One worker owns all display MMIO and buffer lifetimes.
// Neither GLINK nor the system sleep notifier programs the display.
#include <IOKit/IOLib.h>
#include <IOKit/IOLocks.h>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/IODeviceMemory.h>
#include <kern/clock.h>
#include <kern/thread.h>
#include <mach/mach_time.h>
#include <pexpert/pexpert.h>
#include "LiuqinDpScan.h"

extern "C" {
bool liuqin_dp_usb_ready(void);
bool liuqin_dp_usb_route(unsigned orientation, unsigned pin);
bool liuqin_dp_identity(void);
extern volatile uint32_t native_legacy_turned, native_legacy_panel_off;
extern volatile uint32_t native_legacy_stage, native_legacy_transfer_calls;
extern volatile int32_t native_backlight_stats[16];
extern volatile uint32_t sheng_system_sleeping __attribute__((weak_import));
}

namespace liuqin_dp {
uint32_t stats[Count];
namespace {
IOLock *lock;
Mode selection;
unsigned epoch, interrupts;
bool active, blocked;

uint64_t deadline(unsigned ms) {
    uint64_t d;
    clock_interval_to_deadline(ms, kMillisecondScale, &d);
    return d;
}
bool asleep() {
    return &sheng_system_sleeping && __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE);
}
bool dark() {
    return asleep() || native_legacy_panel_off ||
        (native_backlight_stats[0] >= 3 && native_backlight_stats[2] == 0);
}

struct Window {
    IOMemoryMap *map;
    volatile uint32_t *words;
    bool open(unsigned pa, unsigned bytes) {
        auto *range = IODeviceMemory::withRange(pa, bytes);
        if (!range) return false;
        map = range->map(kIOMapAnywhere | kIOMapInhibitCache);
        range->release();
        if (!map || map->getLength() < bytes || map->getPhysicalAddress() != pa) return false;
        words = reinterpret_cast<volatile uint32_t *>(map->getVirtualAddress());
        return words != nullptr;
    }
    void close() {
        OSSafeReleaseNULL(map);
        words = nullptr;
    }
};

struct Bus {
    unsigned generation;
    Window win[4];
    bool open(bool display) {
        return win[Cc].open(0x0af00000, 0xa000) && win[Qmp].open(0x088e8000, 0x3000) &&
               win[Tx].open(0x0ae90000, 0x1800) && (!display || win[Mdp].open(0x0ae01000, 0x47000));
    }
    void close() {for (auto &entry : win) entry.close();}
    unsigned read(Block b, unsigned off) {
        const auto value = win[b].words[off / 4];
        __asm__ volatile("dmb oshld" ::: "memory");
        return value;
    }
    void write(Block b, unsigned off, unsigned value) {
        win[b].words[off / 4] = value;
        __asm__ volatile("dsb oshst" ::: "memory");
    }
    void delay(unsigned us) {
        if (us >= 1000) IOSleep((us + 999) / 1000);
        else IODelay(us);
    }
    bool identity() const {return liuqin_dp_identity();}
    unsigned irq() const {return __atomic_load_n(&interrupts, __ATOMIC_ACQUIRE);}
    unsigned copyCount() const {return __atomic_load_n(&native_legacy_transfer_calls, __ATOMIC_ACQUIRE);}
    bool panelReady() const {
        return __atomic_load_n(&native_legacy_stage, __ATOMIC_ACQUIRE) == 10 && native_legacy_turned;
    }
    bool cancelled() const {
        return __atomic_load_n(&epoch, __ATOMIC_ACQUIRE) != generation || dark();
    }
    void pause(unsigned ms) const {
        IOLockLock(lock);
        if (!cancelled()) IOLockSleepDeadline(lock, &epoch, deadline(ms), THREAD_UNINT);
        IOLockUnlock(lock);
    }
};

struct Buffer {
    IOBufferMemoryDescriptor *memory;
    uint32_t *pixels;
    unsigned pa;
    bool prepared;
    bool reserve(unsigned bytes) {
        const auto opts = IOOptionBits(kIODirectionOut) | IOOptionBits(kIOMemoryPhysicallyContiguous) |
                          IOOptionBits(kIOMemoryMapperNone);
        memory = IOBufferMemoryDescriptor::inTaskWithPhysicalMask(kernel_task, opts, bytes, 0xffffc000ull);
        if (!memory || memory->prepare() != kIOReturnSuccess) return false;
        prepared = true;
        IOByteCount count = 0;
        const auto start = memory->getPhysicalSegment(0, &count);
        pixels = static_cast<uint32_t *>(memory->getBytesNoCopy());
        if (!pixels || count < bytes || !fits(start, bytes)) return false;
        pa = unsigned(start);
        return true;
    }
    void release() {
        if (prepared) memory->complete();
        OSSafeReleaseNULL(memory);
        prepared = false;
        pixels = nullptr;
        pa = 0;
    }
};

struct Desktop {
    Window panel;
    unsigned pitch, front, generation;
    Buffer buffers[2];
    bool source() {
        PE_Video v{};
        if (!native_legacy_turned || PE_current_console(&v) || v.v_rotate ||
            v.v_baseAddr != 0xb8000000u || v.v_width != 1800 || v.v_height != 2880 ||
            v.v_depth != 32 || v.v_rowBytes % 4 || v.v_rowBytes < 7200 || v.v_rowBytes > 8192) return false;
        pitch = unsigned(v.v_rowBytes / 4);
        return panel.open(unsigned(v.v_baseAddr), pitch * 4 * 2880);
    }
    bool reserve(const Timing &t) {
        const unsigned bytes = t.width * t.height * 4;
        for (auto &b : buffers) if (!b.reserve(bytes)) {
            for (auto &entry : buffers) entry.release();
            return false;
        }
        return true;
    }
    bool draw(Bus &io, const Timing &t, unsigned index) {
        auto &b = buffers[index];
        const unsigned words = t.width * t.height;
        generation = io.copyCount();
        if (!mirror(t, panel.words, pitch, b.pixels, words, [&] {return io.cancelled();})) return false;
        for (unsigned i = 0; i < words; i += 16)
            __asm__ volatile("dc cvac, %0" :: "r"(b.pixels + i) : "memory");
        __asm__ volatile("dsb sy" ::: "memory");
        return !io.cancelled();
    }
    void release() {
        for (auto &b : buffers) b.release();
        panel.close();
    }
};

// The controller is boot-resident. A timed-out detach leaves its descriptors
// pinned here and disallows reuse, even after another plug notification.
Desktop desktop;

bool session(unsigned generation, unsigned event, bool &sawHigh) {
    Bus io{generation, {}};
    Link<Bus> link{io, (event & 3) == 2};
    Scan<Bus> scan{io};
    stage(Phase::Usb);
    for (unsigned i = 0; !liuqin_dp_usb_ready() && i < 200 && !io.cancelled(); ++i) io.pause(100);
    if (io.cancelled() || !liuqin_dp_usb_ready()) return true;
    if (!waitForPanel(io, selection)) return true;
    stage(Phase::Clock);
    bool safe = true;
    if (io.open(selection == Mode::Mirror) && link.available() && !io.cancelled()) {
        stage(Phase::Mux);
        if (liuqin_dp_usb_route(event & 3, (event >> 4) & 15)) run(io, link, scan, desktop, selection, sawHigh);
        safe = scan.stop();
        if (safe) {
            desktop.release();
            safe = link.end() && liuqin_dp_usb_route(0, 0);
        }
    }
    io.close();
    return safe;
}

void worker(void *, wait_result_t) {
    IOLockLock(lock);
    for (;;) {
        const unsigned event = sample(Event);
        if (blocked || !event || dark()) {
            stage(blocked ? Phase::StopFailed : !event ? Phase::Waiting : Phase::Suspended);
            if (event && !blocked && !asleep()) IOLockSleepDeadline(lock, &epoch, deadline(500), THREAD_UNINT);
            else IOLockSleep(lock, &epoch, THREAD_UNINT);
            continue;
        }
        const unsigned generation = __atomic_load_n(&epoch, __ATOMIC_ACQUIRE);
        active = true;
        IOLockUnlock(lock);
        publish(Attempts, sample(Attempts) + 1);
        publish(Width, 0);
        publish(Height, 0);
        publish(Frames, 0);
        publish(EdidModes, 0);
        publish(AuxStatus, 0);
        publish(LinkStatus, 0);
        bool sawHigh = event & kHpd;
        const bool safe = session(generation, event, sawHigh);
        IOLockLock(lock);
        blocked = !safe;
        active = false;
        publish(LinkRate, 0);
        publish(Lanes, 0);
        publish(Width, 0);
        publish(Height, 0);
        IOLockWakeup(lock, &active, false);
        // A failed session waits for a real cable/HPD edge. IRQ toggles
        // never cause an endless plug/reset cycle.
        while (!blocked && generation == __atomic_load_n(&epoch, __ATOMIC_ACQUIRE) &&
               bool(sample(Event) & kHpd) == sawHigh && !dark())
            IOLockSleep(lock, &epoch, THREAD_UNINT);
    }
}
} // namespace

void notify(uint32_t event) {
    auto *l = __atomic_load_n(&lock, __ATOMIC_ACQUIRE);
    if (!l) {
        publish(Event, event);
        stage(event ? Phase::Detected : Phase::Waiting);
        return;
    }
    IOLockLock(l);
    const auto action = change(sample(Event), event);
    publish(Event, event);
    if (action.restart) __atomic_add_fetch(&epoch, 1u, __ATOMIC_RELEASE);
    if (action.irq) __atomic_add_fetch(&interrupts, 1u, __ATOMIC_RELEASE);
    if (action.wake) IOLockWakeup(l, &epoch, false);
    IOLockUnlock(l);
}

void sleepChanged() {
    auto *l = __atomic_load_n(&lock, __ATOMIC_ACQUIRE);
    if (!l) return;
    IOLockLock(l);
    __atomic_add_fetch(&epoch, 1u, __ATOMIC_RELEASE);
    IOLockWakeup(l, &epoch, false);
    if (asleep()) {
        const auto until = deadline(750);
        while (active && IOLockSleepDeadline(l, &active, until, THREAD_UNINT) != THREAD_TIMED_OUT) {}
    }
    IOLockUnlock(l);
}

void start(Mode mode) {
    if (mode == Mode::Off) return;
    selection = mode;
    stage(sample(Event) ? Phase::Detected : Phase::Waiting);
    if (mode == Mode::Detect) return;
    auto *l = IOLockAlloc();
    if (!l) {stage(Phase::Busy); return;}
    __atomic_store_n(&lock, l, __ATOMIC_RELEASE);
    thread_t thread = nullptr;
    if (kernel_thread_start(worker, nullptr, &thread) == KERN_SUCCESS) thread_deallocate(thread);
    else stage(Phase::Busy);
}
} // namespace liuqin_dp
