// SPDX-License-Identifier: BSD-2-Clause-Patent
// Default-off CPU frequency control for the SM8550 EPSS frequency domains and the EPSS L3. `cpufreq=<n>`:
//   1  read-only: report each domain's enable bit, current/requested level and its highest LUT entry
//   2  additionally request that highest non-turbo level in domain 0 (the boot CPU's cluster)
//   3  the same in every domain once it reads enabled, and the highest L3 level
//   4  govern CPU domains and scale L3 with the highest relative CPU level
// Optional `cpufreq-cap=<MHz>`: mode 3 requests the highest non-turbo level at or below it (domains and L3).
// Register layout is the qcom-cpufreq-hw "epss" data of the pinned mainline tree (reg_enable 0x0, reg_domain_state 0x20,
// reg_dcvs_ctrl 0xb0, reg_freq_lut 0x100 with 4-byte rows, reg_perf_state 0x320, per-core perf_state rows +4*i for the
// policy's other CPUs when dcvs_ctrl bit 0 is set); the three domain windows come from the cpufreq@17d91000 node of
// sm8550.dtsi, their CPU counts from the cpus' qcom,freq-domain (3, 4, 1). The L3 is osm-l3.c "qcom,epss-l3" (the sm8550
// node interconnect@17d90000): REG_ENABLE 0x0, LUT 0x100 with 4-byte rows, vote EPSS_REG_L3_VOTE 0x90; only those three
// offsets are touched there. LUT row: bits 31:30 source, 18:16 core count (1 = turbo), 7:0 L value; an L value is a
// multiple of the 19.2 MHz bi_tcxo_div2 clock, source 0 is GPLL0/2.
// A cluster whose cores are all off reads enable 0 and state 0 (int-143 read at 7 s, before the secondary cores ran), so the
// probe maps the windows once and sheng_cpufreq_poll(), called every log round, votes each domain the first time it reads
// enabled and refreshes the row. Nothing here is validated on the device until a boot has shown it.
// Mode 4 normally waits up to 16 ms (128 ms screen-off, 256 ms after 10 s of quiet darkness). cpufreq-idle-backoff=1
// permits 32/64 ms quiet waits with activity wake independent of input boost.
// CPU busy share is 1 - idle time over the window (sheng_cpu_idle_mach, a kernel helper
// over recount), a domain's the share of its busiest CPU. The domain gets the lowest LUT level at or above 1.25 x busy x its current
// frequency (schedutil's margin), the highest allowed level once a CPU is 90 % busy (a hispeed jump). Upshifts are immediate.
// Downshifts wait 4 consecutive windows unless the screen is off or the vote exceeds the thermal cap.
// Levels stay between `cpufreq-min=<MHz>` (default 0) and mode 3's highest
// non-turbo level (or the cap). The XNU CPU numbers follow the DTS cpu order: cpus 0-2 are the A510 cores (domain 0, the E cluster),
// cpus 3-6 the A715/A710 cores (domain 1), cpu 7 the X3 (domain 2).
// Touch boost: when the touch report count moves, the P domains (1, 2) hold their highest allowed level until
// `cpufreq-boost-ms=<ms>` (default 300, 0 = off) after the last report, so an app launch or a scroll starts at full speed
// instead of ramping by 1.25x per window. Outside a boost the P domains stop at the lowest level at or above half their highest
// one, and go lower only after 12 windows in a row under 10 % busy.
// Frame floor: GPU submits (TurnipMetal or m2v) in 2 of the last 4 windows keep every domain at or above
// `cpufreq-frame-pct=<n>` (default 60) % of its highest level for `cpufreq-frame-ms=<ms>` (default 300, 0 = off), the E
// domain included: the render server also runs on the A510 cores (i566 profile: 23 % of backboardd's samples on cpus 0-2) and they
// sat at 307 MHz. i565 held the P domains at the top during frames and counted a domain's busy share as the sum of its CPUs: d1 then
// never left 2803 MHz (99 % busy), so both are gone; a touch still holds the P domains at the top.
// Throttle count: in a window where a domain's busiest CPU was at least half busy, its domain state (the frequency the hardware
// runs, which also drops while the whole cluster idles) under 80 % of the vote counts as a throttled window, with the lowest seen.
// Ramp count: over the last 10 s, per domain, the windows whose busiest CPU was at least 90 % busy (such a cluster is rarely all
// idle at the read), how many of them still ran under a vote below the highest level (the window before the jump), and the running
// frequency in them as a percentage of the vote. The first two say what the governor's reaction costs, the third what the firmware
// limit costs. macOS runs 56 to 61, 10 s rows at 95 % busy or more: the mean vote was 98.8 to 100 % of the highest level in all 146,
// while the hardware ran d1 under 80 % of its vote in 15 to 36 % of those windows (as low as 1171 MHz of 2803), d2 in 2 to 13 %
// and d0 in none. The limit grows with the time all clusters stay loaded (run56 d1: 3 % of the windows at 50 s, 60 % at 200 s).
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <pexpert/pexpert.h>
#include <kern/thread.h>
#include <kern/sched_prim.h>
#include <mach/mach_time.h>
#include "HeatLimit.h"
#include "ShengPowerPolicy.h"

extern "C" volatile uint32_t sheng_system_sleeping __attribute__((weak_import));
extern "C" volatile int32_t native_backlight_stats[16] __attribute__((weak_import));
extern "C" uint32_t native_backlight_edges __attribute__((weak_import));

extern "C" {
char native_cpufreq_row[120];
volatile uint32_t native_cpufreq_stage;
// Mode 4, per domain over the last 10 s: level changes, mean MHz, mean busy % of the busiest CPU
volatile uint32_t native_cpufreq_gov[9];
// Mode 4, per domain the sum of MHz x ns since the governor started, the ns it covers, and the highest level in MHz (LiuqinStatus.cpp)
volatile uint32_t native_cpufreq_seq;
volatile uint64_t native_cpufreq_sum[3], native_cpufreq_sum_ns;
// Domain state MHz x ns, falling back to the vote when the register reads zero.
volatile uint64_t native_cpufreq_state_sum[3];
volatile uint32_t native_cpufreq_max[3];
// Mode 4: touch boosts started since boot
volatile uint32_t native_cpufreq_boosts;
// Mode 4: frame floors started, sampling windows spent in one
volatile uint32_t native_cpufreq_frame[2];
// Mode 4, per domain: busy windows (busiest CPU >= 50 %), throttled ones among them, lowest domain state (MHz) in a throttled one
volatile uint32_t native_cpufreq_throttle[9];
// Mode 4, per domain over the last 10 s: windows whose busiest CPU was at least 90 % busy, those of them voted below the allowed level,
// the running frequency in them as a percentage of the vote
volatile uint32_t native_cpufreq_ramp[9];
// Mode 4, one record per governor window while the diagnostic export holds a ring (BootDiagExport.c kernel.cpufreq.bin): the window's end
// (mach units), per domain the voted and the running frequency (MHz, the domain state register) and the busiest CPU's busy share (per
// mille), and flags (1 touch boost, 2 frame floor). native_cpufreq_count counts every record; the ring keeps the last CpuFreqRing.
struct native_cpufreq_rec {uint64_t abs; uint16_t vote_mhz[3], state_mhz[3], busy_pm[3]; uint16_t flags; uint32_t reserved;};
struct native_cpufreq_rec *native_cpufreq_ring;
volatile uint32_t native_cpufreq_count;
extern volatile uint32_t native_adreno_method_stats[22][4] __attribute__((weak_import));
extern volatile uint32_t native_liuqin_gpu_submits __attribute__((weak_import));
extern volatile uint32_t native_hid_input_events[8] __attribute__((weak_import));
extern volatile uint32_t native_keyboard_input_count __attribute__((weak_import));   // LiuqinKeyboard.cpp
extern volatile uint32_t native_heat_limit_pm[4] __attribute__((weak_import));   // ThermalProbe.cpp
uint64_t sheng_cpu_idle_mach(int cpu);
void sheng_wifi_awdl_panel_power(int on) __attribute__((weak_import));   // WifiAwdl.cpp
void liuqin_memory_speed(uint32_t busyPm, int touched, int screenOff, uint64_t ns);   // MemorySpeed.cpp
}
static_assert(sizeof(native_cpufreq_rec) == 32, "cpufreq record");
enum {kCpuFreqRing = 32768};   // BootDiagExport.c CpuFreqRing

#include "InputWake.h"
#include "CpuFreqIdle.h"

static InputWake gInputWake;
extern "C" void sheng_cpufreq_input_wake(void) {
    gInputWake.notify();
}
extern "C" void liuqin_cpu_launch(void) {
    if (sheng_power_read_mode() != SHENG_PM_LOW_POWER) gInputWake.launch();
}
extern "C" uint32_t liuqin_cpu_launch_count(void) {
    return __atomic_load_n(&gInputWake.extensions, __ATOMIC_RELAXED);
}

static uint32_t gPanelWake;

extern "C" void sheng_cpufreq_activity_wake(void) {
    gInputWake.notifyActivity();
}

extern "C" void sheng_cpufreq_panel_wake(void) {
    gInputWake.notifyActivity();
    __atomic_store_n(&gPanelWake, 1u, __ATOMIC_RELEASE);
    thread_wakeup(event_t(&gPanelWake));
}

namespace {
// SM8475 (liuqin): 3 EPSS domains (4x A510 cpus 0-3, 3x A710 cpus 4-6, 1x X2 cpu 7).
constexpr uint64_t kDomainBase[3] = {0x17d91000, 0x17d92000, 0x17d93000};
constexpr unsigned kDomainCpus[3] = {4, 3, 1};
constexpr uint64_t kL3Base = 0x17d90000;
constexpr uint64_t kWindowSize = 0x1000;
constexpr uint32_t kRegEnable = 0x0, kRegDomainState = 0x20, kRegDcvsCtrl = 0xb0, kRegFreqLut = 0x100, kRegPerfState = 0x320;
constexpr uint32_t kRegL3Vote = 0x90;
constexpr unsigned kLutEntries = 40;
constexpr uint32_t kXoKHz = 19200;        // bi_tcxo_div2
constexpr uint32_t kGpllHalfKHz = 300000; // GPLL0 600 MHz / CLK_HW_DIV 2

struct Window {
    IOMemoryMap *map;
    uintptr_t va;
    int voted;          // level written, -1 none
    uint32_t votedKHz;
    uint32_t preKHz;    // domain state the first time it read enabled, before the vote
    bool perCore;       // cached kRegDcvsCtrl bit 0
};
Window gDomain[3], gL3;
unsigned gMode;
uint32_t gCapKHz;
IOLock *gLock;

uint32_t rd32(uintptr_t base, uint32_t reg) {
    uint32_t v;
    const uintptr_t addr = base + reg;
    __asm__ volatile("ldr %w0, [%1]" : "=r"(v) : "r"(addr) : "memory");
    return v;
}
void wr32(uintptr_t base, uint32_t reg, uint32_t value) {
    const uintptr_t addr = base + reg;
    __asm__ volatile("str %w0, [%1]\n\tdsb sy" :: "r"(value), "r"(addr) : "memory");
}
uint32_t lutKHz(uint32_t row) {return (row >> 30) ? kXoKHz * (row & 0xff) : kGpllHalfKHz;}

// Highest non-turbo LUT level (at or below the cap when one is set); the table ends at two equal frequencies.
int pickLevel(uintptr_t va, bool turboMatters, uint32_t *khzOut, unsigned *rowsOut) {
    int best = -1; uint32_t bestKHz = 0, prev = 0; unsigned rows = 0;
    for (unsigned i = 0; i < kLutEntries; ++i) {
        uint32_t row = rd32(va, kRegFreqLut + i * 4);
        uint32_t khz = lutKHz(row);
        if (i > 0 && khz == prev) break;
        rows = i + 1;
        prev = khz;
        if (turboMatters && ((row >> 16) & 7) == 1) continue;
        if (gCapKHz && khz > gCapKHz) continue;
        if (khz >= bestKHz) {best = (int)i; bestKHz = khz;}
    }
    if (khzOut) *khzOut = bestKHz;
    if (rowsOut) *rowsOut = rows;
    return best;
}

bool mapWindow(Window &w, uint64_t base) {
    IODeviceMemory *memory = IODeviceMemory::withRange(base, kWindowSize);
    w.map = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache) : nullptr;
    if (memory) memory->release();
    w.va = w.map ? static_cast<uintptr_t>(w.map->getVirtualAddress()) : 0;
    w.voted = -1;
    return w.va != 0;
}

void voteDomain(unsigned d) {
    Window &w = gDomain[d];
    uint32_t khz = 0;
    int level = pickLevel(w.va, true, &khz, nullptr);
    if (level < 0) return;
    w.preKHz = (rd32(w.va, kRegDomainState) & 0xff) * kXoKHz;
    wr32(w.va, kRegPerfState, (uint32_t)level);
    if (rd32(w.va, kRegDcvsCtrl) & 1)
        for (unsigned c = 1; c < kDomainCpus[d]; ++c) wr32(w.va, kRegPerfState + c * 4, (uint32_t)level);
    w.voted = level;
    w.votedKHz = khz;
}

void voteL3() {
    uint32_t khz = 0;
    int level = pickLevel(gL3.va, false, &khz, nullptr);
    if (level < 0) return;
    wr32(gL3.va, kRegL3Vote, (uint32_t)level);
    gL3.voted = level;
    gL3.votedKHz = khz;
}

void refreshRow() {
    char *out = native_cpufreq_row;
    const size_t cap = sizeof(native_cpufreq_row);
    unsigned n = (unsigned)snprintf(out, cap, "CPUFREQ");
    for (unsigned d = 0; d < 3 && n < cap; ++d) {
        Window &w = gDomain[d];
        if (!w.va) {n += (unsigned)snprintf(out + n, cap - n, " d%u:nomap", d); continue;}
        uint32_t enable = rd32(w.va, kRegEnable) & 1, state = (rd32(w.va, kRegDomainState) & 0xff) * kXoKHz / 1000;
        if (w.voted >= 0)
            n += (unsigned)snprintf(out + n, cap - n, " d%u:e%u c%u v%d@%u pre%u", d, enable, state, w.voted, w.votedKHz / 1000,
                                    w.preKHz / 1000);
        else
            n += (unsigned)snprintf(out + n, cap - n, " d%u:e%u c%u p%u", d, enable, state, rd32(w.va, kRegPerfState));
    }
    if (n < cap) {
        if (!gL3.va) snprintf(out + n, cap - n, " L3:nomap");
        else if (gL3.voted >= 0) snprintf(out + n, cap - n, " L3:e%u v%d@%u", rd32(gL3.va, kRegEnable) & 1, gL3.voted, gL3.votedKHz / 1000);
        else snprintf(out + n, cap - n, " L3:e%u", rd32(gL3.va, kRegEnable) & 1);
    }
}

// Mode 4: the governor (SM8475: 4x A510 cpus 0-3, 3x A710 cpus 4-6, 1x X2 cpu 7).
constexpr int kCpuDomain[] = {0, 0, 0, 0, 1, 1, 1, 2};
constexpr unsigned kCpus = sizeof kCpuDomain / sizeof kCpuDomain[0];
struct Levels {
    unsigned count;
    uint8_t index[kLutEntries];   // LUT rows in ascending frequency
    uint32_t khz[kLutEntries];
};
Levels gLevels[3];
Levels gL3Levels;
unsigned gCur[3] = {}, gL3Cur = 0; // protected by gLock
uint32_t gFloorKHz;
unsigned gBoostMs, gFrameMs, gFramePct;

void readLevels(Levels &l, uintptr_t va, bool turboMatters) {
    l.count = 0;
    uint32_t prev = 0;
    for (unsigned i = 0; i < kLutEntries; ++i) {
        const uint32_t row = rd32(va, kRegFreqLut + i * 4), khz = lutKHz(row);
        if (i > 0 && khz == prev) break;
        prev = khz;
        if ((turboMatters && ((row >> 16) & 7) == 1) || (gCapKHz && khz > gCapKHz)) continue;
        unsigned at = l.count;
        while (at > 0 && l.khz[at - 1] > khz) {l.khz[at] = l.khz[at - 1]; l.index[at] = l.index[at - 1]; --at;}
        l.khz[at] = khz; l.index[at] = (uint8_t)i; ++l.count;
    }
}

void buildL3Levels() {
    readLevels(gL3Levels, gL3.va, false);
}

void buildLevels(unsigned d) {
    Levels &l = gLevels[d];
    readLevels(l, gDomain[d].va, true);
    gDomain[d].perCore = (rd32(gDomain[d].va, kRegDcvsCtrl) & 1u) != 0;
    // Drop the levels under the floor, keeping at least the highest.
    unsigned first = 0;
    while (first + 1 < l.count && l.khz[first] < gFloorKHz) ++first;
    for (unsigned i = first; i < l.count; ++i) {l.khz[i - first] = l.khz[i]; l.index[i - first] = l.index[i];}
    l.count -= first;
}

void setLevel(unsigned d, unsigned at) {
    Window &w = gDomain[d];
    const uint32_t level = gLevels[d].index[at];
    wr32(w.va, kRegPerfState, level);
    if (w.perCore)
        for (unsigned c = 1; c < kDomainCpus[d]; ++c) wr32(w.va, kRegPerfState + c * 4, level);
    w.voted = (int)level;
    w.votedKHz = gLevels[d].khz[at];
}

void setL3Level(unsigned at) {
    wr32(gL3.va, kRegL3Vote, gL3Levels.index[at]);
    gL3.voted = gL3Levels.index[at];
    gL3.votedKHz = gL3Levels.khz[at];
}

void updateL3(const bool ready[3], bool screenOff, bool sleeping, bool &l3Ready, unsigned &l3Down) {
    if (!gL3.va || !(rd32(gL3.va, kRegEnable) & 1)) return;
    if (!l3Ready) {
        buildL3Levels();
        if (!gL3Levels.count) return;
        gL3Cur = sleeping ? 0u : gL3Levels.count - 1;
        setL3Level(gL3Cur);
        l3Ready = true;
    }
    unsigned maxRatioPm = 0;
    for (unsigned d = 0; d < 3; ++d) {
        const unsigned count = gLevels[d].count;
        if (!ready[d] || !count) continue;
        const unsigned ratio = count > 1 ? (gCur[d] * 1000u) / (count - 1u) : 1000u;
        if (ratio > maxRatioPm) maxRatioPm = ratio;
    }
    const unsigned top = gL3Levels.count - 1u;
    unsigned l3Want = (screenOff || sleeping) ? 0u : (maxRatioPm * top + 500u) / 1000u;
    if (l3Want > top) l3Want = top;
    if ((screenOff || sleeping) && gL3Cur > l3Want) l3Down = 4;
    if (l3Want > gL3Cur || (l3Want < gL3Cur && ++l3Down >= 4)) {
        gL3Cur = l3Want;
        l3Down = 0;
        setL3Level(l3Want);
    } else if (l3Want == gL3Cur) {
        l3Down = 0;
    }
}

// Touches on the screen and input from the keyboard cover.
uint32_t userInputs() {
    return (&native_hid_input_events ? __atomic_load_n(&native_hid_input_events[6], __ATOMIC_RELAXED) : 0)
         + (&native_keyboard_input_count ? __atomic_load_n(&native_keyboard_input_count, __ATOMIC_RELAXED) : 0);
}

void syncPanelPower(bool screenOff, bool &wasOff) {
    if (screenOff == wasOff) return;
    wasOff = screenOff;
    if (sheng_wifi_awdl_panel_power) sheng_wifi_awdl_panel_power(!screenOff);
}

bool samplePanel(bool &wasOff, uint32_t &seen) {
    // Edges alternate from an initially lit panel. Replay even a full off/on
    // cycle between samples, keeping AWDL work off the backlight work loop.
    const uint32_t edges = &native_backlight_edges ? __atomic_load_n(&native_backlight_edges, __ATOMIC_ACQUIRE) : seen;
    const bool screenOff = &native_backlight_stats && native_backlight_stats[0] >= 3 &&
                           __atomic_load_n(&native_backlight_stats[2], __ATOMIC_ACQUIRE) == 0;
    while (seen != edges) syncPanelPower((++seen & 1u) != 0, wasOff);
    // Brightness can already reflect the next edge before its count is published.
    syncPanelPower(screenOff, wasOff);
    return screenOff;
}

void waitForPanelWake(unsigned ms) {
    assert_wait_timeout(event_t(&gPanelWake), THREAD_UNINT, ms, NSEC_PER_MSEC);
    // Register first so a wake between sampling and registration cannot be lost.
    if (__atomic_load_n(&gPanelWake, __ATOMIC_ACQUIRE)) thread_wakeup(event_t(&gPanelWake));
    thread_block(THREAD_CONTINUE_NULL);
}

uint32_t gpuSubmits() {
    return (&native_adreno_method_stats ? native_adreno_method_stats[5][0] + native_adreno_method_stats[19][0]
                                        + native_adreno_method_stats[21][0] : 0u)
         + (&native_liuqin_gpu_submits ? __atomic_load_n(&native_liuqin_gpu_submits, __ATOMIC_RELAXED) : 0u);
}

void governorThread(void *, wait_result_t) {
    uint64_t lastIdle[kCpus] = {}, lastT = mach_absolute_time();
    for (unsigned c = 0; c < kCpus; ++c) lastIdle[c] = sheng_cpu_idle_mach((int)c);
    unsigned down[3] = {}, quiet[3] = {};
    bool l3Ready = false;
    unsigned l3Down = 0;
    bool ready[3] = {};
    uint64_t boostAbs = 0, boostEnd = 0;
    nanoseconds_to_absolutetime((uint64_t)gBoostMs * 1000000, &boostAbs);
    unsigned inputWake = 1;
    PE_parse_boot_argn("cpufreq-input-wake", &inputWake, sizeof(inputWake));
    uint32_t touches = userInputs();
    unsigned launch = 1;
    PE_parse_boot_argn("app-boost", &launch, sizeof(launch));
    uint64_t window = 0, pulse = 0;
    nanoseconds_to_absolutetime(1200000000ull, &window);
    nanoseconds_to_absolutetime(150000000ull, &pulse);
    gInputWake.configure(inputWake, boostAbs, launch ? window : 0, pulse);
    uint64_t frameAbs = 0, frameEnd = 0;
    nanoseconds_to_absolutetime((uint64_t)gFrameMs * 1000000, &frameAbs);
    const auto refresh = liuqin::refresh(PE_boot_args());
    unsigned backoff = 0;
    PE_parse_boot_argn("cpufreq-idle-backoff", &backoff, sizeof(backoff));
    liuqin::CpuFreqIdle idlePolicy{backoff == 1};
    if (idlePolicy.enabled) {
        gInputWake.enableActivity();
        IOLog("CPUFREQ bright idle backoff enabled: 32 ms at 3 s, 64 ms at 10 s\n");
    }
    uint32_t submits = gpuSubmits(), recent = 0;
    uint64_t winNs = 0, khzNs[3] = {}, busyNs[3] = {};
    uint32_t changes[3] = {};
    uint32_t full[3] = {}, late[3] = {};
    uint64_t fullVote[3] = {}, fullState[3] = {};   // sums of MHz over the windows counted in full
    bool wasOff = false;
    uint32_t seen = 0;
    for (;;) {
        __atomic_exchange_n(&gPanelWake, 0u, __ATOMIC_ACQUIRE);
        const bool offBeforeWait = samplePanel(wasOff, seen);
        const bool sleepPending = &sheng_system_sleeping != nullptr &&
                                  __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE);
        const unsigned ms = idlePolicy.pollMs(refresh, offBeforeWait, sleepPending);
        if (sleepPending) IOSleep(ms);
        else if (offBeforeWait) waitForPanelWake(ms);
        else if (idlePolicy.enabled) gInputWake.wait(boostEnd, ms);
        else gInputWake.wait(boostEnd, refresh.pollMs(recent != 0 || lastT < boostEnd));
        const bool screenOff = samplePanel(wasOff, seen);
        const uint64_t t = mach_absolute_time(), dt = t - lastT;
        lastT = t;
        if (!dt) continue;
        gInputWake.acknowledge();
        const bool activity = idlePolicy.enabled && gInputWake.takeActivity();
        uint64_t busy[3] = {};   // per mille of the busiest CPU
        uint32_t busyAll = 0;    // of all of them together
        for (unsigned c = 0; c < kCpus; ++c) {
            const uint64_t idle = sheng_cpu_idle_mach((int)c), di = idle - lastIdle[c];
            lastIdle[c] = idle;
            const uint64_t b = di >= dt ? 0 : (dt - di) * 1000 / dt;
            const int d = kCpuDomain[c];
            busyAll += (uint32_t)b;
            if (b > busy[d]) busy[d] = b;
        }
        uint64_t ns = 0;
        absolutetime_to_nanoseconds(dt, &ns);
        winNs += ns;
        native_cpufreq_rec rec = {};
        uint64_t votes[3] = {}, states[3] = {};
        rec.abs = t;
        bool settling = false;
        IOLockLock(gLock);
        // Quiesce may have run during the wait or while we sampled CPU load.
        const bool sleeping = &sheng_system_sleeping != nullptr &&
                              __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE);
        if (!screenOff && !sleeping && boostAbs && userInputs() != touches) {
            touches = userInputs();
            if (t >= boostEnd) native_cpufreq_boosts = native_cpufreq_boosts + 1;
            boostEnd = t + boostAbs;
        }
        gInputWake.extend(t, !screenOff && !sleeping, boostEnd);
        if (!screenOff && !sleeping && frameAbs && (&native_adreno_method_stats || &native_liuqin_gpu_submits)) {
            const uint32_t now = gpuSubmits();
            recent = ((recent << 1) | (now != submits)) & 15;
            submits = now;
            if (__builtin_popcount(recent) >= 2) {
                if (t >= frameEnd) native_cpufreq_frame[0] = native_cpufreq_frame[0] + 1;
                frameEnd = t + frameAbs;
            }
        }
        const bool framing = !screenOff && !sleeping && (t < frameEnd);
        if (framing) native_cpufreq_frame[1] = native_cpufreq_frame[1] + 1;
        const bool boost = !screenOff && !sleeping && (t < boostEnd);
        rec.flags = (boost ? 1 : 0) | (framing ? 2 : 0);
        auto &cur = gCur;
        for (unsigned d = 0; d <= 3; ++d) {
            // Vote L3 and DDR after CPU domains so an RPMh wait never delays CPU upshifts.
            if (d == 3) {
                updateL3(ready, screenOff, sleeping, l3Ready, l3Down);
                liuqin_memory_speed(busyAll, boost, screenOff || sleeping, ns);
                idlePolicy.sampleDark(ns, offBeforeWait && screenOff && !sleepPending && !sleeping,
                                      busyAll < 100 && !settling && !l3Down && !gL3Cur &&
                                      !gCur[0] && !gCur[1] && !gCur[2]);
                break;
            }
            Window &w = gDomain[d];
            if (!w.va || !(rd32(w.va, kRegEnable) & 1)) continue;
            Levels &l = gLevels[d];
            const uint32_t prevStateKHz = (rd32(w.va, kRegDomainState) & 0xff) * kXoKHz;
            if (!ready[d]) {
                buildLevels(d);
                if (!l.count) continue;
                w.preKHz = prevStateKHz;
                cur[d] = sleeping ? 0u : l.count - 1;
                native_cpufreq_max[d] = l.khz[l.count - 1] / 1000;
            }
            const unsigned prevCur = cur[d];
            if (!ready[d]) {
                setLevel(d, prevCur);
                ready[d] = true;
            }
            const unsigned top = &native_heat_limit_pm
                ? heat_limit_top(l.khz, 0, l.count - 1, native_heat_limit_pm[d]) : l.count - 1;
            unsigned want = l.count - 1;
            if (busy[d] < 900) {
                const uint64_t need = l.khz[prevCur] * busy[d] * 125 / 100000;
                want = 0;
                while (want + 1 < l.count && l.khz[want] < need) ++want;
            }
            if (busy[d] >= 500 && prevCur < l.count) {
                volatile uint32_t *th = &native_cpufreq_throttle[d * 3];
                th[0] = th[0] + 1;
                if (prevStateKHz && prevStateKHz * 5 < l.khz[prevCur] * 4) {
                    th[1] = th[1] + 1;
                    if (!th[2] || prevStateKHz / 1000 < th[2]) th[2] = prevStateKHz / 1000;
                }
                if (busy[d] >= 900 && prevStateKHz) {
                    ++full[d];
                    if (prevCur < top) ++late[d];
                    fullVote[d] += l.khz[prevCur] / 1000;
                    fullState[d] += prevStateKHz / 1000;
                }
            }
            if (framing)
                while (want + 1 < l.count && (uint64_t)l.khz[want] * 100 < (uint64_t)l.khz[l.count - 1] * gFramePct) ++want;
            if (sleeping) {
                want = 0;
            } else if (d == 0 && screenOff) {
                if (want > l.count / 2) want = l.count / 2;
            } else if (d > 0) {
                quiet[d] = busy[d] < 100 ? quiet[d] + 1 : 0;
                if (screenOff) {
                    const unsigned cap = l.count > 3 ? l.count / 3 : 0;
                    if (want > cap) want = cap;
                } else if (boost) want = l.count - 1;
                else if (quiet[d] < 12)
                    while (want + 1 < l.count && l.khz[want] * 2 < l.khz[l.count - 1]) ++want;
            }
            if (want > top) want = top;
            if (prevCur > top || ((screenOff || sleeping) && prevCur > want)) down[d] = 4;   // at once
            if (want > cur[d]) {
                cur[d] = want; down[d] = 0; setLevel(d, want); ++changes[d];
            } else if (want < cur[d]) {
                if (++down[d] >= 4) {cur[d] = want; down[d] = 0; setLevel(d, want); ++changes[d];}
            } else {
                down[d] = 0;
            }
            // The new vote applies to the next window.
            const uint64_t voteNs = (uint64_t)l.khz[prevCur] / 1000 * ns;
            const uint64_t stateNs = (uint64_t)(prevStateKHz ? prevStateKHz : l.khz[prevCur]) / 1000 * ns;
            khzNs[d] += voteNs;
            votes[d] = voteNs;
            states[d] = stateNs;
            busyNs[d] += busy[d] * ns / 10;
            rec.vote_mhz[d] = (uint16_t)(l.khz[prevCur] / 1000);
            rec.state_mhz[d] = (uint16_t)(prevStateKHz / 1000);
            rec.busy_pm[d] = (uint16_t)busy[d];
            if ((idlePolicy.enabled || screenOff) && (cur[d] != prevCur || down[d] || (d && quiet[d] < 12)))
                settling = true;
        }
        IOLockUnlock(gLock);
        if (idlePolicy.enabled) {
            // Also sample legacy GPU counters when the frame floor is disabled.
            bool gpu = recent != 0;
            if (!frameAbs) {
                const uint32_t now = gpuSubmits();
                gpu = now != submits;
                submits = now;
            }
            idlePolicy.sample(ns, activity || offBeforeWait || sleepPending || screenOff || sleeping,
                              gpu, boost, framing, busy[0] >= 100 || busy[1] >= 100 || busy[2] >= 100,
                              settling || l3Down);
        }
        // Single governor writer. Keep MMIO and blocking operations outside the odd interval.
        __atomic_fetch_add(&native_cpufreq_seq, 1, __ATOMIC_ACQ_REL);
        for (unsigned d = 0; d < 3; ++d) {
            __atomic_fetch_add(&native_cpufreq_sum[d], votes[d], __ATOMIC_RELAXED);
            __atomic_fetch_add(&native_cpufreq_state_sum[d], states[d], __ATOMIC_RELAXED);
        }
        __atomic_fetch_add(&native_cpufreq_sum_ns, ns, __ATOMIC_RELAXED);
        __atomic_fetch_add(&native_cpufreq_seq, 1, __ATOMIC_RELEASE);
        if (native_cpufreq_rec *ring = native_cpufreq_ring) {
            const uint32_t n = __atomic_load_n(&native_cpufreq_count, __ATOMIC_RELAXED);
            ring[n & (kCpuFreqRing - 1)] = rec;
            __atomic_store_n(&native_cpufreq_count, n + 1u, __ATOMIC_RELEASE);
        }
        if (winNs >= 10000000000ull) {
            for (unsigned d = 0; d < 3; ++d) {
                native_cpufreq_gov[d * 3] = changes[d];
                native_cpufreq_gov[d * 3 + 1] = (uint32_t)(khzNs[d] / winNs);
                native_cpufreq_gov[d * 3 + 2] = (uint32_t)(busyNs[d] / winNs);
                changes[d] = 0; khzNs[d] = busyNs[d] = 0;
                native_cpufreq_ramp[d * 3] = full[d];
                native_cpufreq_ramp[d * 3 + 1] = late[d];
                native_cpufreq_ramp[d * 3 + 2] = fullVote[d] ? (uint32_t)(fullState[d] * 100 / fullVote[d]) : 0;
                full[d] = late[d] = 0; fullVote[d] = fullState[d] = 0;
            }
            winNs = 0;
        }
    }
}
}

extern "C" void sheng_cpufreq_sleep_quiesce(void) {
    if (!gLock) return;
    IOLockLock(gLock);
    liuqin_memory_speed(0, false, true, 0);
    for (unsigned d = 0; d < 3; ++d) {
        if (gDomain[d].va && (rd32(gDomain[d].va, kRegEnable) & 1) && gLevels[d].count) {
            setLevel(d, 0);
            gCur[d] = 0;
        }
    }
    if (gL3.va && (rd32(gL3.va, kRegEnable) & 1) && gL3Levels.count) {
        setL3Level(0);
        gL3Cur = 0;
    }
    IOLockUnlock(gLock);
}

extern "C" void sheng_cpufreq_poll(void) {
    if (!gMode || !gLock) return;
    IOLockLock(gLock);
    for (unsigned d = 0; d < 3; ++d) {
        Window &w = gDomain[d];
        bool wanted = gMode == 3 || (gMode == 2 && d == 0);
        if (w.va && wanted && w.voted < 0 && (rd32(w.va, kRegEnable) & 1)) voteDomain(d);
    }
    if (gL3.va && gMode >= 3 && gL3.voted < 0 && (rd32(gL3.va, kRegEnable) & 1)) voteL3();
    refreshRow();
    native_cpufreq_stage = 2;
    IOLockUnlock(gLock);
}

extern "C" void sheng_cpufreq_probe(void) {
    unsigned mode = 0, capMHz = 0, minMHz = 0, boostMs = 300, frameMs = 300, framePct = 60;
    PE_parse_boot_argn("cpufreq", &mode, sizeof(mode));
    PE_parse_boot_argn("cpufreq-cap", &capMHz, sizeof(capMHz));
    PE_parse_boot_argn("cpufreq-min", &minMHz, sizeof(minMHz));
    PE_parse_boot_argn("cpufreq-boost-ms", &boostMs, sizeof(boostMs));
    PE_parse_boot_argn("cpufreq-frame-ms", &frameMs, sizeof(frameMs));
    gBoostMs = boostMs;
    PE_parse_boot_argn("cpufreq-frame-pct", &framePct, sizeof(framePct));
    gFrameMs = frameMs;
    gFramePct = framePct > 100 ? 100 : framePct;
    gFloorKHz = minMHz * 1000;
    if (!mode || gLock) return;
    gLock = IOLockAlloc();
    if (!gLock) return;
    native_cpufreq_stage = 1;
    gCapKHz = capMHz * 1000;
    unsigned l3Enable = 1;
    PE_parse_boot_argn("cpufreq-l3", &l3Enable, sizeof(l3Enable));
    for (unsigned d = 0; d < 3; ++d) mapWindow(gDomain[d], kDomainBase[d]);
    if (mode >= 3 && l3Enable == 1) mapWindow(gL3, kL3Base);
    gMode = mode;
    sheng_cpufreq_poll();
    if (mode >= 4) {
        thread_t thread = nullptr;
        if (kernel_thread_start(governorThread, nullptr, &thread) == KERN_SUCCESS) thread_deallocate(thread);
    }
}
