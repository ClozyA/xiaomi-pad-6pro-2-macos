#!/usr/bin/env python3
"""Exercise the CPU idle policy and actual wake hooks against a lossy scheduler."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
cpu = (ROOT / "package/CpuFreqProbe.cpp").read_text()
builder = (ROOT / "scripts/build-liuqin-gop-display-27.py").read_text()
assert "KITS / 'CpuFreqIdle.h'" in builder
assert 'unsigned backoff = 0;' in cpu and 'PE_parse_boot_argn("cpufreq-idle-backoff"' in cpu
assert "idlePolicy{backoff == 1}" in cpu and "if (idlePolicy.enabled) gInputWake.wait(boostEnd, ms);" in cpu
assert "settling || l3Down" in cpu and "cur[d] != prevCur || down[d]" in cpu
hooks = cpu[cpu.index("static InputWake gInputWake;"):cpu.index("namespace {")]

TEST = r"""
#include <cassert>
#include <initializer_list>
#include "CpuFreqIdle.h"
using event_t = void *;
constexpr int THREAD_UNINT = 0, THREAD_CONTINUE_NULL = 0, NSEC_PER_MSEC = 1000000;
constexpr uint64_t second = 1000000000ull;
constexpr unsigned SHENG_PM_LOW_POWER = 1;
unsigned sheng_power_read_mode() { return 0; }
uint32_t sleepFlag, *sleepPtr = &sleepFlag;
int32_t stats[16] = {3, 0, 1}, (*panel)[16] = &stats;
#define sheng_system_sleeping (*sleepPtr)
#define native_backlight_stats (*panel)
uint64_t now = 1;
uint64_t mach_absolute_time() { return now; }

event_t registered;
unsigned timeout, wakes, timing;
void (*report)();
void thread_wakeup(event_t event) {
    if (event == registered) registered = nullptr;
    ++wakes;
}
void assert_wait_timeout(event_t event, int, unsigned ms, int scale) {
    assert(!registered && scale == NSEC_PER_MSEC);
    timeout = ms;
    if (timing == 1) report();  // scheduler has not installed the waiter yet
    registered = event;
    if (timing == 2) report();  // registered, before the pending check
}
void thread_block(int) {
    if (report && timing == 3) report();  // armed, after the pending check
    if (report && timeout > 16) assert(!registered);
    registered = nullptr;
}
void IOSleep(unsigned ms) { assert(!report); timeout = ms; }
#include "InputWake.h"
""" + hooks + r"""
using liuqin::CpuFreqIdle;
constexpr liuqin::Refresh fast{144, false};
void quiet(CpuFreqIdle &p, uint64_t ns) {
    p.sample(ns, false, false, false, false, false, false);
}
void burst() {
    for (int i = 0; i < 100; ++i) sheng_cpufreq_activity_wake();
}

int main() {
    CpuFreqIdle p{true}, baseline{false};
    quiet(baseline, 600 * second);
    assert(baseline.pollMs(fast, false, false) == 16);
    baseline.sample(second, false, false, false, true, false, false);
    assert(baseline.pollMs(fast, false, false) == 16);
    quiet(p, 3 * second - 1);
    assert(p.pollMs(fast, false, false) == 16);
    quiet(p, 1);
    assert(p.pollMs(fast, false, false) == 32);
    quiet(p, 7 * second - 1);
    assert(p.pollMs(fast, false, false) == 32);
    quiet(p, 1);
    assert(p.pollMs(fast, false, false) == 64);
    for (unsigned hz : {60u, 120u, 144u}) {
        const liuqin::Refresh r{hz, false};
        for (unsigned age : {1u, 3u, 10u}) {
            for (unsigned event = 0; event < 6; ++event) {
                p = {true};
                quiet(p, age * second);
                // input/panel, GPU, input or launch boost, frame, load, pending vote
                p.sample(64'000'000, event == 0, event == 1, event == 2,
                         event == 3, event == 4, event == 5);
                assert(p.pollMs(r, false, false) == r.pollMs(event >= 1 && event <= 3));
                quiet(p, 3 * second - 1);
                assert(p.pollMs(r, false, false) == 16);
            }
            for (bool sleep : {false, true}) {
                p = {true};
                quiet(p, age * second);
                assert(p.pollMs(r, true, sleep) == (sleep ? 250u : 128u));
                assert(p.pollMs(r, false, false) == 16);
            }
        }
    }
    for (bool bright : {false, true}) {
        CpuFreqIdle dark{bright};
        for (unsigned i = 0; i < 10; ++i) {
            assert(dark.pollMs(fast, true, false) == 128);
            dark.sampleDark(second, true, true);
        }
        assert(dark.pollMs(fast, true, false) == 256);
        dark.sampleDark(1, true, false);
        assert(dark.pollMs(fast, true, false) == 128);
        unsigned polls = 0;
        for (unsigned ms = 0; ms < 3600000;) {
            unsigned interval = dark.pollMs(fast, true, false);
            dark.sampleDark(interval * 1000000ull, true, true);
            ms += interval;
            ++polls;
        }
        assert(polls == 14102);
        assert(dark.pollMs(fast, false, false) == 16 && dark.pollMs(fast, true, false) == 128);
        for (int i = 0; i < 10; ++i) dark.sampleDark(second, true, true);
        assert(dark.pollMs(fast, true, true) == 250 && dark.pollMs(fast, true, false) == 128);
    }
    burst();
    assert(!wakes && !gInputWake.takeActivity());
    for (unsigned i = 0; i < 1000; ++i) {
        p.sample(16'000'000, false, false, i < 500, i >= 500, false, false);
        assert(p.pollMs(fast, false, false) == 7);
    }
    assert(p.pollMs(fast, false, true) == 250);
    for (unsigned enabled : {0u, 1u}) for (unsigned duration : {0u, 300u}) {
        for (unsigned ms : {32u, 64u}) for (timing = 0; timing <= 3; ++timing) {
            for (auto hook : {burst, sheng_cpufreq_input_wake, sheng_cpufreq_panel_wake}) {
                gInputWake = {};
                gInputWake.configure(enabled, duration, 1200, 150);
                gInputWake.enableActivity();
                report = hook;
                wakes = 0;
                if (!timing) report();
                gInputWake.wait(0, ms);
                assert(timeout == ms);
                if (hook == burst) assert(wakes == 1);
                if (hook == sheng_cpufreq_input_wake && enabled && duration)
                    assert(gInputWake.pending && gInputWake.eligibleUntil);
                else
                    assert(gInputWake.takeActivity() && !gInputWake.eligibleUntil);
                gInputWake.acknowledge();
            }
        }
    }
    wakes = 0;
    report = burst;
    timing = 3;
    for (unsigned ms : {7u, 8u, 16u}) {
        gInputWake.wait(0, ms);
        assert(!wakes && gInputWake.takeActivity());
    }
    report = nullptr;
    for (unsigned ms : {7u, 8u, 16u, 64u}) {
        gInputWake.wait(0, ms);
        burst(); // after timeout, before consuming the sample
        assert(!wakes && gInputWake.takeActivity() && !gInputWake.takeActivity());
    }
    // An input-authorized launch arriving during a long wait still wakes and extends.
    gInputWake.notify();
    gInputWake.acknowledge();
    now = 400;
    timing = 3;
    report = liuqin_cpu_launch;
    gInputWake.wait(0, 64);
    uint64_t until = 0;
    gInputWake.extend(now, true, until);
    assert(until == 550 && liuqin_cpu_launch_count() == 1);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "idle.cpp"
    src.write_text(TEST)
    exe = src.with_suffix(".exe")
    subprocess.run([os.getenv("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", ROOT / "package", src, "-o", exe], check=True)
    subprocess.run([exe], check=True)
print("PASS: CPU bright idle boundaries, activity reset, wake races and launch boost")
