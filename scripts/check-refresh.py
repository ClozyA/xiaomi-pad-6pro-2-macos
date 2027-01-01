#!/usr/bin/env python3
"""Exercise the board policy and the actual governor waits without IOKit."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
status = (ROOT / "package/LiuqinStatus.cpp").read_text()
assert 'number("refresh-hz", liuqin::refresh(PE_boot_args()).hz);' in status
assert not re.search(r'PE_parse_boot_argn\s*\(\s*"vsync"', status)
probe = (ROOT / "package/DisplayTimingProbe.cpp").read_text()
assert "physical=unknown" in probe
assert "mdp.open(0, 0x1c)" in probe
assert "vsrc=%u intr=%x dsi=%u:%x=%x" in probe
assert "en=%x/%x cnt=%x/%x" in probe
assert "cnt2=%x/%x merr=%u edges=%u/%u df=%u/%u cflush=%u pending=%x" in probe
assert "r.enable[0], r.enable[1], r.count[0], r.count[1]" in probe
assert probe.index("request == TmRequest::Off") < probe.index("PE_current_console") < probe.index("bus.open()")
assert 'PE_parse_boot_argn("dpu"' not in probe and "native_dpu_stats[0]" not in probe
late = (ROOT / "package/LegacyDisplayProbe.cpp").read_text().split("void native_legacy_display_late_probe(void) {")[1]
assert late.index("sheng_dpu_probe();") < late.index("sheng_cpufreq_probe();") < late.index("liuqin_adreno_start_optional();")
assert 'number("boot-scan-hz", liuqin_tm_scan_hz());' in status
patch = (ROOT / "patches/gopframebuffer/0004-fixed-software-refresh.patch").read_text()
assert patch.count('-        unsigned hz=60;PE_parse_boot_argn("vsync"') == 2
assert "+        const unsigned hz=native_legacy_refresh_hz();" in patch
assert "+        const unsigned mode=0;" in patch and "+        const unsigned hwVb=0;" in patch
builder = (ROOT / "scripts/build-liuqin-gop-display-27.py").read_text()
assert "1000000000ull/hz,&vsyncInterval" in builder
assert "directBootStride" not in builder
for source, expr in (("package/CpuFreqProbe.cpp", "recent != 0 || lastT < boostEnd"),
                     ("drivers/LiuqinAdreno/PongAdrenoPlatform.cpp", "pacing")):
    code = (ROOT / source).read_text()
    assert "liuqin::refresh(PE_boot_args())" in code and f"refresh.pollMs({expr})" in code

reset = (ROOT / "package/BootReset.c").read_text()
commit = reset[reset.index("static int next_mark("):reset.index("int boot_reset_next(")]
TEST = r"""
#include <cassert>
#include <cstdio>
#include "NextStart.h"
#include "BootResetCore.h"
""" + commit + r"""
struct PMIC {
    unsigned char bytes[256] = {};
    int writes = 0, reads = 0, failWrite = 0, failRead = 0;
    bool permanent = false;
    static int read(void *p, unsigned char cell, unsigned char *v) {
        auto &m = *static_cast<PMIC *>(p);
        if (++m.reads == m.failRead) return 1;
        *v = m.bytes[cell];
        return 0;
    }
    static int write(void *p, unsigned char cell, unsigned char v) {
        auto &m = *static_cast<PMIC *>(p);
        if (++m.writes == m.failWrite || (m.permanent && m.writes > m.failWrite)) return 1;
        m.bytes[cell] = v;
        return 0;
    }
};
void restartTest() {
    char text[96];
    PMIC m;
    ns_cells c{PMIC::read, PMIC::write, &m};
    auto reset = [&] {
        m = PMIC{};
        m.bytes[BR_REBOOT_CELL] = 5;
        m.bytes[NS_CELL] = NS_TM120;
        m.bytes[NS_CELL+1] = (unsigned char)~NS_TM120;
    };
    for (int where = 2; where <= 3; ++where) for (int fault = 1; fault <= 10; ++fault) {
        reset();
        if (fault <= 4) m.failWrite = fault;
        else m.failRead = fault - 4;
        assert(next_commit(&c, where, text, sizeof text) == (fault >= 5 && fault <= 7 ? 61 : 62));
        if (fault >= 5 && fault <= 7) assert(!m.writes);
        assert(m.bytes[BR_REBOOT_CELL] == 5 && ns_get(&c) == NS_TM120);
    }
    reset();
    assert(next_commit(&c, 4, text, sizeof text) == 61 && !m.writes);
    m.bytes[NS_CELL] = 7;
    m.bytes[NS_CELL+1] = 0xf8;
    assert(next_commit(&c, 3, text, sizeof text) == 61 && !m.writes);
    reset();
    assert(!next_commit(&c, 3, text, sizeof text));
    assert(m.bytes[BR_REBOOT_CELL] == 1 && ns_get(&c) == NS_SETUP_PRE);
    assert(!next_commit(&c, 0, text, sizeof text) && ns_get(&c) == NS_NONE);
    reset();
    m.failWrite = 3;
    m.permanent = true;
    assert(next_commit(&c, 3, text, sizeof text) == 63);
    reset();
    m.failWrite = 2;
    assert(ns_set(&c, NS_NONE) == -2 && ns_get(&c) == NS_TM120);
    reset();
    assert(!next_commit(&c, 2, text, sizeof text));
    assert(m.bytes[BR_REBOOT_CELL] == 1 && ns_get(&c) == NS_SETUP);
    assert(!next_commit(&c, 1, text, sizeof text));
    assert(m.bytes[BR_REBOOT_CELL] == 5 && ns_get(&c) == NS_NONE);
}

#include <cstdint>
#include <initializer_list>
#include "RefreshPolicy.h"
extern "C" unsigned liuqin_tm_scan_hz() { return 0; }
#include "GpuLevelPolicy.h"
using event_t = void *;
constexpr int THREAD_UNINT = 0, THREAD_CONTINUE_NULL = 0, NSEC_PER_MSEC = 1000000;
uint32_t sleeping;
int32_t stats[16];
auto *sleepFlag = &sleeping;
auto *panel = &stats;
#define sheng_system_sleeping (*sleepFlag)
#define native_backlight_stats (*panel)
unsigned timeout;
void IOSleep(unsigned ms) { timeout = ms; }
void assert_wait_timeout(event_t, int, unsigned ms, int scale) {
    assert(scale == NSEC_PER_MSEC);
    timeout = ms;
}
uint64_t mach_absolute_time() { return 1; }
void thread_block(int) {}
void thread_wakeup(event_t) {}
#include "InputWake.h"

void check(const char *args, unsigned hz, unsigned ns, unsigned ms) {
    const auto mode = liuqin::refresh(args);
    assert(!mode.fallback && mode.hz == hz && mode.periodNs() == ns);
    // Upstream timer and IOMFB 32.32 interval agree to within 1 ns.
    const uint64_t interval = (1ull << 32) / mode.hz;
    const uint64_t attr = interval * 1000000000ull >> 32;
    assert(ns >= attr && ns - attr <= 1 && ns == 1000000000ull / mode.hz);
    assert((3040ull * 1823 * hz / 10000 > 65535) == (hz > 60));
    assert(mode.pollMs(true) == ms && mode.pollMs(false) == 16);
    for (unsigned enabled : {0u, 1u}) {
        InputWake wake{};
        wake.configure(enabled, 300);
        for (bool active : {false, true, false}) {
            timeout = 0;
            wake.wait(0, mode.pollMs(active));
            assert(timeout == (active ? ms : 16));
        }
    }
    // Same 6 ms job per frame: more of each high-rate budget is busy.
    const uint32_t levels[] = {0, 285, 580, 710, 900};
    lq_gpu_load load{};
    const unsigned want = lq_gpu_level_next(&load, levels, 4, 1, 2, 6000000, ns);
    assert(want == (hz == 60 ? 2u : hz == 120 ? 3u : 4u));
    unsigned cur = want;
    for (unsigned i = 0; i < 40; ++i)
        cur = lq_gpu_level_next(&load, levels, 4, 1, cur, 0, ms * 1000000ull);
    assert(cur == 1);
}
int main() {
    restartTest();
    check("vsync=60 vsync-fixed=1", 60, 16666666, 16);
    check("touch-fw=1 vsync=120\tvsync-fixed=1 ", 120, 8333333, 8);
    check("vsync-fixed=1 vsync=144 touch-fw=0", 144, 6944444, 7);
    assert(liuqin::refresh(nullptr).fallback);
    for (auto bad : {"", "vsync=120", "panel-hz=144", "vsync=144 vsync-fixed=0",
                     "vsync=144 vsync-fixed=1 vsync-fixed=1", "vsync= vsync-fixed=1",
                     "vsync=120 vsync=60 vsync-fixed=1", "vsync=144 vsync-fixed=10",
                     "vsync=120x vsync-fixed=1", "xvsync=144 vsync-fixed=1",
                     "vsync=0 vsync-fixed=1", "vsync=-1 vsync-fixed=1", "vsync=90 vsync-fixed=1",
                     "vsync=4294967416 vsync-fixed=1", "vsync=240 vsync-fixed=1"}) {
        const auto mode = liuqin::refresh(bad);
        assert(mode.fallback && mode.hz == 60 && mode.pollMs(true) == 16);
    }
}
"""
with tempfile.TemporaryDirectory() as directory:
    src = Path(directory) / "refresh.cpp"
    src.write_text(TEST)
    exe = src.with_suffix(".exe")
    for test in (src, ROOT / "package/tests/tm_dsi_host.cpp"):
        subprocess.run([os.getenv("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-I", ROOT / "package", "-I", ROOT / "drivers/LiuqinAdreno",
                        test, "-o", exe], check=True)
        subprocess.run([exe], check=True)
print("PASS: TM dual DSI boot gates, counter and VSYNC timing, VFP commit and rollback")
print("PASS: fixed refresh policy, intervals, governor waits, GPU budget and idle")
