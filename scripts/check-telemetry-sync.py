#!/usr/bin/env python3
"""Compile the driver's window accounting, group snapshot and ring publisher on the host."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "package"


def source(name):
    return (PACKAGE / name).read_text(encoding="utf-8")


def fragment(text, start, stop):
    pos = text.index(start)
    return text[pos:text.index(stop, pos)]


cpu = source("CpuFreqProbe.cpp")
temp = source("ThermalProbe.cpp")
diag = source("BootDiagExport.c")
status = source("LiuqinStatus.cpp")
window = fragment(cpu, "const uint32_t prevStateKHz", "\n        }\n        IOLockUnlock")
publish = fragment(cpu, "const uint32_t n = __atomic_load_n(&native_cpufreq_count", "\n        }")
acquire = "__atomic_load_n(&native_cpufreq_count, __ATOMIC_ACQUIRE)"
if acquire not in fragment(diag, "cpufreq_kept = ", "if (cpufreq_kept)"):
    raise SystemExit("boot_diag_scan must acquire the published count")
if not publish.index("ring[") < publish.index("__atomic_store_n") or "__ATOMIC_RELEASE" not in publish:
    raise SystemExit("publish the count with release only after filling the slot")
for reader in (fragment(temp, "void heatThread(", "void heatFailSafe("),
               source("ThermalLevel.cpp")):
    if "sheng_thermal_snapshot(groups)" not in reader:
        raise SystemExit("missing temperature snapshot consumer")

if "sheng_thermal_status(groups)" not in status or "sheng_thermal_sample(" in status:
    raise SystemExit("status must use the cached temperature reader")

test = r"""
#include <atomic>
#include <cassert>
#include <cstring>
#include <map>
#include <string>
#include <thread>
#include "HeatLimit.h"
#include "CpuFreqIdle.h"
#include "ThermalProbe.h"
#include "LiuqinStatus.h"
constexpr unsigned reads = 1000000;
""" + fragment(cpu, "struct native_cpufreq_rec {", "\n") + r"""
static_assert(sizeof(native_cpufreq_rec) == 32);
volatile uint64_t native_cpufreq_sum[3], native_cpufreq_state_sum[3], native_cpufreq_sum_ns;
volatile uint32_t native_cpufreq_seq;
""" + fragment(status, "static uint64_t cpuSnapshot", "class LiuqinStatus") + r"""
void addWindow(uint64_t ns, const uint64_t votes[3], const uint64_t states[3]) {
""" + fragment(cpu, "// Single governor writer", "if (native_cpufreq_rec *ring") + r"""
}
void cumulative() {
    std::atomic<bool> stop{false};
    std::thread writer([&] {
        for (uint64_t i = 1; !stop.load(); ++i) {
            const uint64_t ns = i % 17 + 1;
            uint64_t votes[3], states[3];
            for (unsigned d = 0; d < 3; ++d) {
                votes[d] = ns * (900 + d);
                states[d] = ns * (600 + d);
            }
            addWindow(ns, votes, states);
            if (!(i % 32)) std::this_thread::yield();
        }
    });
    auto reader = [] {
        uint64_t prev = 0, v[3] = {}, s[3] = {};
        for (unsigned i = 0; i < reads / 2; ) {
            uint64_t votes[3], states[3];
            const auto ns = cpuSnapshot(votes, states);
            if (!ns) continue;
            assert(ns >= prev);
            if (ns == prev) continue;
            ++i;
            for (unsigned d = 0; d < 3; ++d) {
                assert(votes[d] - v[d] == (ns - prev) * (900 + d));
                assert(states[d] - s[d] == (ns - prev) * (600 + d));
                v[d] = votes[d]; s[d] = states[d];
            }
            prev = ns;
        }
        assert(prev);
    };
    std::thread other(reader);
    reader();
    other.join();
    stop = true;
    writer.join();
}
volatile uint32_t native_cpufreq_max[3], native_cpufreq_throttle[9];
uint32_t caps[4];
#define native_heat_limit_pm (*limitsArray)
uint32_t (*limitsArray)[4] = &caps;
void buildLevels(unsigned) { assert(false); }
void windowTest(unsigned before, unsigned load, unsigned reg, unsigned cap,
                unsigned after, unsigned expectedLate) {
    constexpr unsigned d = 1, kRegDomainState = 0, kXoKHz = 19200, gFramePct = 60;
    constexpr uint64_t ns = 16000000;
    struct { unsigned va; uint32_t preKHz; } w = {};
    struct { unsigned count; uint32_t khz[3]; } l = {3, {600000, 1200000, 2000000}};
    bool ready[3] = {true,true,true}, framing = false, screenOff = false, sleeping = false, boost = false;
    unsigned cur[3] = {0,before}, quiet[3] = {}, down[3] = {0,3}, changes[3] = {};
    unsigned full[3] = {}, late[3] = {};
    uint64_t busy[3] = {0,load}, busyNs[3] = {}, khzNs[3] = {}, fullVote[3] = {}, fullState[3] = {};
    auto rd32 = [&](unsigned, unsigned) { return reg; };
    auto setLevel = [&](unsigned, unsigned) { reg = 99; };
    native_cpufreq_rec rec = {};
    liuqin::CpuFreqIdle idlePolicy{true};
    bool settling = false;
    caps[d] = cap;
    native_cpufreq_sum[d] = 0;
    native_cpufreq_state_sum[d] = 0;
    const unsigned vote = l.khz[before] / 1000, state = reg * 19200 / 1000;
    uint64_t votes[3] = {}, states[3] = {};
    do {
""" + window + r"""
    } while (false);
    addWindow(ns, votes, states);
    if (before != after) assert(settling);
    assert(cur[d] == after && late[d] == expectedLate);
    assert(khzNs[d] == vote * ns && native_cpufreq_sum[d] == vote * ns);
    assert(native_cpufreq_state_sum[d] == (state ? state : vote) * ns);
    assert(rec.vote_mhz[d] == vote && rec.state_mhz[d] == state && rec.busy_pm[d] == load);
}
#undef native_heat_limit_pm

volatile int32_t native_thermal_now[THERMAL_GROUPS];
uint64_t fakeNow = 1;
uint64_t mach_absolute_time() { return fakeNow; }
void absolutetime_to_nanoseconds(uint64_t ticks, uint64_t *ns) { *ns = ticks; }
bool gReady = true;
unsigned samples;
""" + fragment(temp, "static volatile uint32_t gTempSeq", "unsigned gPeriodMs;") + r"""
void publishTemperature(int32_t *now) {
""" + fragment(temp, "__atomic_fetch_add(&gTempSeq", "\n    for (unsigned g = 0; g < THERMAL_GROUPS; ++g) {") + r"""
}
void sampleTemperatures() {
    int32_t now[THERMAL_GROUPS] = {};
    now[THERMAL_GROUP_GPU] = 40000 + ++samples;
    publishTemperature(now);
}
""" + fragment(temp, "static bool readTemperatures(", '\nextern "C" void sheng_thermal_sample') + r"""
void cachedStatus() {
    int32_t out[THERMAL_GROUPS];
    assert(sheng_thermal_status(out) && samples == 1);
    fakeNow += 1500000000;
    assert(sheng_thermal_status(out) && samples == 1);
    ++fakeNow;
    assert(sheng_thermal_status(out) && samples == 2);
    fakeNow += 1000000000;
    publishTemperature(out); // heat thread
    fakeNow += 1000000000;
    assert(sheng_thermal_status(out) && samples == 2);
    for (auto &v : out) v = THERMAL_NONE;
    publishTemperature(out);
    gBusy = 1;
    assert(!sheng_thermal_status(out) && samples == 2);
    gBusy = 0;
    assert(sheng_thermal_status(out) && samples == 3);
}
void temperatures() {
    int32_t out[THERMAL_GROUPS];
    gTempSeq = 1;
    assert(!sheng_thermal_snapshot(out));
    gTempSeq = 0;
    std::atomic<bool> stop{false};
    std::thread writer([&] {
        for (unsigned i = 1; !stop.load(); ++i) {
            int32_t now[THERMAL_GROUPS];
            for (unsigned g = 0; g < THERMAL_GROUPS; ++g) now[g] = int32_t(i + g);
            publishTemperature(now);
        }
    });
    unsigned good = 0;
    while (good < reads) {
        if (!sheng_thermal_snapshot(out) || !out[0]) continue;
        for (unsigned g = 1; g < THERMAL_GROUPS; ++g) assert(out[g] == out[0] + int(g));
        ++good;
    }
    stop = true;
    writer.join();
}

""" + fragment(cpu, "enum {kCpuFreqRing", ";") + r""";
native_cpufreq_rec ring[kCpuFreqRing];
volatile uint32_t native_cpufreq_count;
native_cpufreq_rec record(uint32_t id) {
    native_cpufreq_rec r;
    memset(&r, id & 255, sizeof r);
    r.abs = id;
    r.reserved = ~id;
    return r;
}
void tail() {
    // Prevent a full lap during a read. Publication alone cannot pin a reused slot.
    std::atomic<uint32_t> consumed{0};
    std::atomic<bool> stop{false};
    std::thread writer([&] {
        for (uint32_t id = 1; !stop.load(); ++id) {
            while (id - consumed.load() > kCpuFreqRing) if (stop.load()) return;
            const auto rec = record(id);
""" + publish + r"""
        }
    });
    uint32_t last = 0;
    for (unsigned i = 0; i < reads; ) {
        const uint32_t count = """ + acquire + r""";
        if (count == last) continue;
        const auto expected = record(count);
        assert(!memcmp(&ring[(count - 1) & (kCpuFreqRing - 1)], &expected, sizeof expected));
        consumed = last = count;
        ++i;
    }
    stop = true;
    writer.join();
}

void fields() {
    uint32_t native_heat_limit_pm[] = {1000, 650, 600, 450};
    uint64_t sums[3] = {}, stateSums[3] = {}, sumNs = 0;
    std::map<std::string, unsigned> values;
    auto number = [&](const char *key, unsigned value) { values[key] = value; };
    auto sheng_power_read_mode = [] { return 1u; };
    auto liuqin_cpu_launch_count = [] { return 3u; };
    auto liuqin_gpu_launch_count = [] { return 2u; };
    for (unsigned pass = 1; pass <= 2; ++pass) {
        native_cpufreq_sum_ns = pass * 100;
        for (unsigned d = 0; d < 3; ++d) {
            native_cpufreq_sum[d] = 100 * (900 + d) * pass;
            native_cpufreq_state_sum[d] = 100 * (500 + d + (pass == 2 ? 700 + d : 0));
        }
""" + fragment(status, "uint32_t limit = HEAT_FULL", "int32_t groups[") + r"""
    }
    for (unsigned d = 0; d < 3; ++d) {
        auto id = std::to_string(d);
        assert(values.at("cpu"+id+"-actual-mhz") == 700+d);
        assert(values.at("cpu"+id+"-mhz") == 900+d);
        assert(values.at("heat-cpu"+id) == native_heat_limit_pm[d]);
    }
    assert(values.at("power-mode") == 1 && values.at("cpu-limit-pct") == 60);
    assert(values.at("launch-cpu") == 3 && values.at("launch-gpu") == 2);
    uint32_t native_gpu_dcvs[15] = {}, extra[5] = {};
    native_gpu_dcvs[4] = 73;
    for (bool present : {false, true}) {
        char line[512];
        uint32_t (*optional)[5] = present ? &extra : nullptr;
#define native_gpu_dcvs_extra (*optional)
#define BL_DC_STR
#define DD_PUT(...) snprintf(line, sizeof line, __VA_ARGS__)
""" + fragment(diag, "static const char f_dcvs[]", "\n  }") + r"""
        assert(strstr(line, "[gpu dcvs] level=0 changes=0 failed=0 busy=73% touch=0 wake=0 "));
        assert(strstr(line, present ? "disp_hint=0 disp_wake=0 disp_boost=0 therm_cap=0 cool=0"
                                    : "disp_hint=- disp_wake=- disp_boost=- therm_cap=- cool=-"));
    }
}
int main() {
    cumulative();
    windowTest(0, 950, 25, HEAT_FULL, 2, 1);
    windowTest(2, 100, 75, HEAT_FULL, 1, 0);
    windowTest(1, 950, 50, 600, 1, 0);
    windowTest(1, 950, 50, heat_limit_saver(1), 1, 0);
    windowTest(0, 950, 0, HEAT_FULL, 2, 0);
    fields();
    temperatures();
    gTempTime = 0;
    cachedStatus();
    tail();
}
"""

compiler = shutil.which(os.environ.get("CXX") or ("g++" if os.name == "nt" else "c++"))
if not compiler:
    raise SystemExit("Set CXX to a C++17 compiler")
env = os.environ.copy()
if os.name == "nt":
    env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]
with tempfile.TemporaryDirectory(prefix="liuqin-telemetry-") as folder:
    binary = Path(folder, "telemetry.exe")
    subprocess.run([compiler, "-std=c++17", "-O2", "-pthread", "-Wall", "-Wextra", "-Werror",
                    "-I", str(PACKAGE), "-x", "c++", "-", "-o", str(binary)],
                   input=test, text=True, encoding="utf-8", check=True, env=env)
    subprocess.run([binary], check=True, env=env, timeout=90)
print("telemetry: PASS (windows, caps, fields, 1M CPU differences, 1M thermal snapshots, 1M tails, 0 mismatches)")
