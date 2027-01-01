// SPDX-License-Identifier: BSD-2-Clause-Patent
// One bounded experiment before driver startup. ABL retains the framebuffer.
// Keep the old BootLog bulk/pipe probe disabled, including for dpu=2.
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IODeviceMemory.h>
#include <mach/mach_time.h>
#include <pexpert/pexpert.h>
#include "TmDsi.h"

namespace {
using namespace liuqin;
using namespace liuqin::tm;

struct Window {
    IOMemoryMap *mapping;
    uintptr_t address;

    bool open(uint32_t offset, uint32_t bytes) {
        auto *memory = IODeviceMemory::withRange(kMdp + offset, bytes);
        if (!memory) return false;
        mapping = memory->map(kIOMapAnywhere | kIOMapInhibitCache);
        memory->release();
        if (mapping && mapping->getLength() >= bytes && mapping->getPhysicalAddress() == kMdp + offset)
            address = mapping->getVirtualAddress();
        return address != 0;
    }
    void close() { if (mapping) mapping->release(); }
};

struct Mmio {
    Window mdp, ctl, interfaces, hosts;
    bool open() {
        return mdp.open(0, 0x1c) && ctl.open(kCtl, 0x114) &&
               interfaces.open(liuqin::tm::intf(0), 0x1300) && hosts.open(dsi(0), 0x2400);
    }
    void close() { hosts.close(); interfaces.close(); ctl.close(); mdp.close(); }

    volatile uint32_t *reg(uint32_t off) const {
        const uintptr_t at = off >= dsi(0) ? hosts.address + (off - dsi(0)) :
            off >= liuqin::tm::intf(0) ? interfaces.address + (off - liuqin::tm::intf(0)) :
            off >= kCtl ? ctl.address + (off - kCtl) : mdp.address + off;
        return reinterpret_cast<volatile uint32_t *>(at);
    }
    uint32_t read(uint32_t off) const {
        const uint32_t v = *reg(off);
        __asm__ volatile("dmb oshld" ::: "memory");
        return v;
    }
    void write(uint32_t off, uint32_t v) const {
        *reg(off) = v;
        __asm__ volatile("dsb oshst" ::: "memory");
    }
    uint64_t nowUs() const {
        uint64_t ns = 0;
        absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
        return ns / 1000;
    }
    void pauseUs(unsigned us) const { IODelay(us); }
};

unsigned scanHz, scanState;

Result probe(TmRequest request) {
    Result r{};
    if (request == TmRequest::Off) return r;
    r.state = State::Rejected;
    PE_Video video{};
    if (request == TmRequest::Invalid || PE_current_console(&video) || !video.v_baseAddr ||
        video.v_rotate || video.v_width != 1800 || video.v_height != 2880 ||
        video.v_depth != 32 || video.v_rowBytes < 1800 * 4) return r;

    Mmio bus{};
    r.state = State::MapFailed;
    if (bus.open()) r = run(bus, request);
    bus.close();
    return r;
}
} // namespace

extern "C" {
volatile uint32_t native_dpu_stats[20];
volatile uint32_t native_dpu_pipes[54];
volatile uint32_t native_dpu_more[40];

unsigned liuqin_tm_scan_hz(void) { return __atomic_load_n(&scanHz, __ATOMIC_ACQUIRE); }
unsigned liuqin_tm_scan_state(void) { return __atomic_load_n(&scanState, __ATOMIC_ACQUIRE); }

// WillSleep, before ArmCpu masks interrupts. Never acknowledge VSYNC, enable
// counters or touch unverified handoffs. Reads are opt-in even for Tianma.
void liuqin_display_sleep_audit(void) {
    unsigned enabled = 0;
    if (liuqin_tm_scan_hz() != 120 ||
        !PE_parse_boot_argn("sleep-display-audit", &enabled, sizeof enabled) || enabled != 1) return;
    Mmio bus{};
    if (bus.open()) {
        IOLog("liuqin sleep: display intf=%x/%x dsi_ctrl=%x/%x period=%x/%x\n",
              bus.read(liuqin::tm::intf(0) + kEnable), bus.read(liuqin::tm::intf(1) + kEnable),
              bus.read(dsi(0) + kCtrl), bus.read(dsi(1) + kCtrl),
              bus.read(liuqin::tm::intf(0) + kPeriod), bus.read(liuqin::tm::intf(1) + kPeriod));
    } else IOLog("liuqin sleep: display mapping unavailable\n");
    bus.close();
}

int boot_refresh_request(int hz);

void sheng_dpu_probe(void) {
    const char *args = PE_boot_args();
    const auto target = requestedRefresh(args);
    auto request = tmRequest(args, target);
    if (tmRequest(args, target, true) == TmRequest::Hz120 && boot_refresh_request(0) == 120)
        request = TmRequest::Hz120;
    const auto r = probe(request);
    __atomic_store_n(&scanHz, r.hz, __ATOMIC_RELEASE);
    __atomic_store_n(&scanState, unsigned(r.state), __ATOMIC_RELEASE);
    if (request != TmRequest::Off)
        IOLog("liuqin-tm: state=%u dpu=%x ctl=%x en=%x/%x cnt=%x/%x h=%x/%x v=%u/%u "
              "cnt2=%x/%x merr=%u edges=%u/%u df=%u/%u cflush=%u pending=%x "
              "vsrc=%u intr=%x dsi=%u:%x=%x before-us=%u/%u attempt-us=%u/%u scan-hz=%u\n",
              unsigned(r.state), r.version, r.active, r.enable[0], r.enable[1], r.count[0], r.count[1],
              r.hsync[0], r.hsync[1], r.period[0], r.period[1],
              r.countAfter[0], r.countAfter[1], unsigned(r.before.error),
              r.before.edges[0], r.before.edges[1], r.before.delta[0], r.before.delta[1],
              unsigned(r.counterFlush), r.flush,
              unsigned(r.usedVsync), r.intrStatus, r.dsiIdx, r.dsiOff, r.dsiVal,
              r.beforeUs[0], r.beforeUs[1], r.afterUs[0], r.afterUs[1], r.hz);
    const auto mode = refresh(args);
    IOLog("liuqin-display: ABL/GOP software target=%uHz period=%uns fallback=%u physical=unknown dpu-scan-hz=%u\n",
          mode.hz, mode.periodNs(), unsigned(mode.fallback), r.hz);
}
}
