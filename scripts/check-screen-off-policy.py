#!/usr/bin/env python3
"""Check liuqin screen-off timers and run the governor policy on the host."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "package"


def function(path, name):
    source = path.read_text(encoding="utf-8")
    match = re.search(r"^( *)" + r"(?:static )?void " + name + r"\([^)]*\)\s*\{", source, re.M)
    if not match:
        raise ValueError(f"{path}: missing {name}")
    return source[match.end():source.index("\n" + match[1] + "}", match.end())]


def check(name, body, *snippets):
    """Require code fragments in execution order, ignoring whitespace and line comments."""
    code = "".join(re.sub(r"//.*", "", body).split())
    pos = 0
    for snippet in snippets:
        key = "".join(snippet.split())
        start = code.find(key, pos)
        if start < 0:
            raise ValueError(f"{name}: missing or out of order: {snippet}")
        pos = start + len(key)


def check_sources():
    cpu = function(PACKAGE / "CpuFreqProbe.cpp", "governorThread")
    gpu = function(ROOT / "drivers/LiuqinAdreno/PongAdrenoPlatform.cpp", "gpu_dcvs_loop")
    thermal = PACKAGE / "ThermalProbe.cpp"
    buttons = function(PACKAGE / "ButtonProbe.cpp", "buttonsThread")
    backlight = PACKAGE / "AppleARMBacklight.cpp"
    off = "native_backlight_stats[0] >= 3 && native_backlight_stats[2] == 0"
    sleeping = "&sheng_system_sleeping != nullptr && __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE);"
    source = (PACKAGE / "CpuFreqProbe.cpp").read_text(encoding="utf-8")
    check("panel", source, 'extern "C" void sheng_cpufreq_panel_wake(void) {',
          "__atomic_store_n(&gPanelWake, 1u, __ATOMIC_RELEASE);", "thread_wakeup(event_t(&gPanelWake));",
          "bool samplePanel(", "native_backlight_stats[0] >= 3 &&",
          "__atomic_load_n(&native_backlight_stats[2], __ATOMIC_ACQUIRE) == 0;",
          "syncPanelPower(screenOff, wasOff);", "return screenOff;")
    check("wait", function(PACKAGE / "CpuFreqProbe.cpp", "waitForPanelWake"),
          "assert_wait_timeout(event_t(&gPanelWake), THREAD_UNINT, ms, NSEC_PER_MSEC);",
          "if (__atomic_load_n(&gPanelWake, __ATOMIC_ACQUIRE)) thread_wakeup(event_t(&gPanelWake));",
          "thread_block(THREAD_CONTINUE_NULL);")
    check("CPU", cpu, "__atomic_exchange_n(&gPanelWake, 0u, __ATOMIC_ACQUIRE);",
          "const bool offBeforeWait = samplePanel(wasOff, seen);",
          "const bool sleepPending = " + sleeping, "if (sleepPending) IOSleep(ms);",
          "else if (offBeforeWait) waitForPanelWake(ms);", "else gInputWake.wait(boostEnd, refresh.pollMs(recent != 0 || lastT < boostEnd));",
          "const bool screenOff = samplePanel(wasOff, seen);", "if (!dt) continue;", "gInputWake.acknowledge();",
          "IOLockLock(gLock);", "const bool sleeping = " + sleeping,
          "if (!screenOff && !sleeping && boostAbs", "if (!screenOff && !sleeping && frameAbs",
          "const bool framing = !screenOff && !sleeping &&", "const bool boost = !screenOff && !sleeping &&",
          "for (unsigned d = 0; d <= 3; ++d)", "updateL3(ready, screenOff, sleeping, l3Ready, l3Down);",
          "if (sleeping) { want = 0;",
          "if (prevCur > top || ((screenOff || sleeping) && prevCur > want)) down[d] = 4;", "IOLockUnlock(gLock);")
    check("GPU", gpu, "bool was_screen_off = false, was_sleeping = false;",
          "for (;;) { if (was_sleeping || was_screen_off) IOSleep(was_sleeping ? 250 : 128);",
          "else gInputWake.wait(touch_end, refresh.pollMs(pacing));",
          "IOLockLock(g_dcvs_lock);", "const bool sleeping = " + sleeping,
          "const bool screen_off = (&native_backlight_stats != nullptr) && "
          "(native_backlight_stats[0] >= 3) && (native_backlight_stats[2] == 0);",
          "was_screen_off = screen_off;", "if (sleeping || g_gpu_reset_baseline) { last_t = 0;",
          "if (!sleeping) { const uint64_t busy = gmu_busy_ticks();",
          "if (!ns) {", "IOLockUnlock(g_dcvs_lock); continue;", "gInputWake.acknowledge();",
          "was_sleeping = sleeping;", "if (screen_off || sleeping) { want = 1; idle = true; load = {};",
          "if (want != cur || vote_dirty)", "IOLockUnlock(g_dcvs_lock);")
    check("thermal", thermal.read_text(encoding="utf-8"),
          'extern "C" { extern volatile int32_t native_backlight_stats[8] __attribute__((weak_import));',
          'extern "C" void sheng_thermal_panel_wake(void) {',
          "__atomic_store_n(&gHeatPanelWake, 1u, __ATOMIC_RELEASE);", "thread_wakeup(event_t(&gHeatPanelWake));")
    check("sampler", function(thermal, "samplerThread"),
          f"const bool screenOff = &native_backlight_stats != nullptr && {off};",
          "IOSleep(screenOff && gPeriodMs < 1000 ? 1000 : gPeriodMs);")
    check("heat", (PACKAGE / "HeatLimit.h").read_text(encoding="utf-8"),
          "HEAT_PERIOD_MS = 250,", "HEAT_IDLE_PERIOD_MS = 1000,", "HEAT_COOL_MC = 65000,")
    check("heat wait", function(thermal, "waitForHeatPanelWake"),
          "assert_wait_timeout(event_t(&gHeatPanelWake), THREAD_UNINT, HEAT_IDLE_PERIOD_MS, NSEC_PER_MSEC);",
          "if (__atomic_load_n(&gHeatPanelWake, __ATOMIC_ACQUIRE)) thread_wakeup(event_t(&gHeatPanelWake));",
          "thread_block(THREAD_CONTINUE_NULL);")
    check("heat", function(thermal, "heatThread"), "uint32_t periodMs = HEAT_PERIOD_MS;",
          "if (periodMs == HEAT_IDLE_PERIOD_MS) waitForHeatPanelWake(); else IOSleep(HEAT_PERIOD_MS);",
          "if (!sheng_thermal_snapshot(groups)) { periodMs = HEAT_PERIOD_MS; continue; }",
          "mc[i] = groups[group[i]];", "now |= limit[i].pm != HEAT_FULL;",
          "__atomic_exchange_n(&gHeatPanelWake, 0u, __ATOMIC_ACQUIRE);",
          "const bool screenOff = &native_backlight_stats != nullptr && native_backlight_stats[0] >= 3 &&",
          "__atomic_load_n(&native_backlight_stats[2], __ATOMIC_ACQUIRE) == 0;",
          "periodMs = heat_limit_period_ms(screenOff, now, mc);",
          "if (now == limited && (!now || ++looks < 60000 / HEAT_PERIOD_MS)) continue;")
    check("buttons", buttons, "nanoseconds_to_absolutetime(50000000ull, &pollTicks);",
          "nanoseconds_to_absolutetime(200000000ull, &idlePollTicks);",
          "const bool blReady = (&native_backlight_stats && native_backlight_stats[0] >= 3);",
          f"const bool screenOff = &native_backlight_stats && {off};",
          "bool busyPoll = (mask != 0) || (hallOk && lidCand != lidState) || (swallow != 0);",
          "#if defined(XNU_TARGET_OS_OSX) && XNU_TARGET_OS_OSX",
          "busyPoll = busyPoll || (powerUntil != 0) || powerPress.held || (powerPress.due != 0);",
          "#endif", "if (native_buttons_stats[0] == 3) {",
          "assert_wait_deadline((event_t)&gEvents, THREAD_UNINT, mach_absolute_time() + "
          "((screenOff && !busyPoll) ? idlePollTicks : pollTicks));",
          "if (gEvents != seen)", "else { IOSleep((screenOff && !busyPoll) ? 200 : 50);")
    check("backlight", backlight.read_text(encoding="utf-8"),
          'extern "C" void sheng_cpufreq_panel_wake(void) __attribute__((weak_import));',
          'extern "C" void sheng_thermal_panel_wake(void) __attribute__((weak_import));',
          "void publishBrightness(", "__atomic_exchange_n(&native_backlight_stats[2], level, __ATOMIC_RELEASE);",
          "if ((previous == 0) == (level == 0)) return;",
          "if (level != 0) {", "if (sheng_cpufreq_panel_wake) sheng_cpufreq_panel_wake();",
          "if (sheng_thermal_panel_wake) sheng_thermal_panel_wake();", "}",
          "case StepWriteMsb:", "if (ok) publishBrightness((int32_t)e.sending);",
          "if (native_backlight_stats[2] == 0) publishBrightness((int32_t)level);",
          "native_backlight_stats[0] = impersonated ? 4 : 3;")
    wake = function(backlight, "wakeFired")
    check("wake", wake, "&gWaking", "sender->setTimeoutMS(20);", "self->darkWatch",
          "if (ns < 600ull * NSEC_PER_MSEC) {", "sender->setTimeoutMS(50);",
          "if (frames - self->darkFrames >= 2)", "sender->setTimeoutMS(200);")
    return cpu


HOST = r"""
#include <cassert>
#include <cstdint>
#include <initializer_list>
#include <vector>
#include "HeatLimit.h"

volatile uint32_t sheng_system_sleeping;
struct Levels { unsigned count; uint32_t khz[16]; };
unsigned cur[3], down[3], quiet[3], changes[3], vote[3];
void setLevel(unsigned d, unsigned level) { vote[d] = level; }

void tick(const Levels &l, unsigned d, bool screenOff, unsigned load, unsigned top,
          bool framing = false, bool boost = false) {
    const unsigned prevCur = cur[d];
    uint64_t busy[3] = {};
    busy[d] = load;
    const bool sleeping = __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE);
    const unsigned gFramePct = 75;
    // POLICY
}

// Only the scheduler and hardware are simulated. An unregistered wake is lost.
using event_t = void *;
constexpr int THREAD_UNINT = 0, THREAD_CONTINUE_NULL = 0, NSEC_PER_MSEC = 1000000;
event_t waiting;
static uint32_t gHeatPanelWake;
unsigned elapsed, wakes, timeoutMs;
void (*early)(), (*during)();
void thread_wakeup(event_t event) {
    ++wakes;
    if (waiting == event) waiting = nullptr;
}
void assert_wait_timeout(event_t event, int, unsigned ms, int scale) {
    assert(!waiting && (ms == 16 || ms == 8 || ms == 7 || ms == (event == &gHeatPanelWake ? 1000u : 128u)) && scale == NSEC_PER_MSEC);
    timeoutMs = ms;
    if (early) early();
    waiting = event;
}
void thread_block(int) {
    if (waiting && during) { elapsed = 1; during(); }
    if (waiting) elapsed = timeoutMs;
    waiting = nullptr;
}
void IOSleep(unsigned ms) { elapsed = ms; if (during) during(); }
volatile int32_t stats[16] = {3, 0, 1};
uint32_t edges, submitsCount, inputs, native_cpufreq_boosts, native_cpufreq_frame[2];
auto *panel = &stats;
auto *counter = &edges;
auto *gpu = &submitsCount;
auto *sleepFlag = &sheng_system_sleeping;
#define native_backlight_stats (*panel)
#define native_backlight_edges (*counter)
#define native_liuqin_gpu_submits (*gpu)
#define native_adreno_method_stats (*static_cast<uint32_t *>(nullptr))
#define sheng_system_sleeping (*sleepFlag)
uint32_t userInputs() { return inputs; }
uint32_t gpuSubmits() { return submitsCount; }
std::vector<int> notifications;
void (*sheng_wifi_awdl_panel_power)(int) = [](int on) { notifications.push_back(on); };
uint64_t mach_absolute_time();
#include "InputWake.h"
#include "CpuFreqIdle.h"
liuqin::CpuFreqIdle idlePolicy{false};
liuqin::Refresh refresh{60, false};
static InputWake gInputWake;
// HELPERS
auto activityHook = &sheng_cpufreq_activity_wake;
#define sheng_cpufreq_activity_wake activityHook
auto wakeHook = &sheng_cpufreq_panel_wake;
void (*liuqin_touch_wake)() = nullptr;
auto heatWakeHook = &sheng_thermal_panel_wake;
#define sheng_thermal_panel_wake heatWakeHook
#define sheng_cpufreq_panel_wake wakeHook
void publishBrightness(int32_t level) {
    // PUBLISH
}
void light() { publishBrightness(42); }
void dark() { publishBrightness(0); }
uint64_t mach_absolute_time() { return elapsed; }
bool ddrOff;
void liuqin_memory_speed(uint32_t, bool boost, bool off, uint64_t) {
    assert(!off || !boost);
    ddrOff = off;
}
void cycle(void (*action)(), bool before = false) {
    static bool wasOff;
    static uint32_t seen, touches, submits, recent = 1;
    uint64_t lastT = 0, boostAbs = 300, frameAbs = 100, boostEnd = 0, frameEnd = 0;
    early = before ? action : nullptr;
    during = before ? nullptr : action;
    elapsed = 0;
    do {
        // WAIT
        (void)activity;
        const bool sleeping = false;
        const uint32_t busyAll = 8000;
        const uint64_t ns = 16000000;
        // FEEDBACK
        assert(ddrOff == screenOff);
        Levels l = {12, {}};
        for (unsigned i = 0; i < l.count; ++i) l.khz[i] = (i + 1) * 100000;
        for (unsigned d = 0; d < 3; ++d) tick(l, d, screenOff, 1000, 11, framing, boost);
    } while (false);
}

void report() {
    ++inputs;
    gInputWake.notify();
}

void testInputWake() {
    for (unsigned enabled : {0u, 1u}) {
        gInputWake.configure(enabled, 300);
        const unsigned start = wakes;
        cycle(report);
        assert(elapsed == (enabled ? 1u : 16u));
        assert(wakes == start + enabled && cur[1] == 11 && cur[2] == 11);
        assert(native_cpufreq_boosts == 2 + enabled);
    }
    const unsigned start = wakes;
    cycle(report, true); // input arrives inside registration, before the wait is visible
    assert(elapsed == 0 && wakes == start + 2);
    early = during = nullptr;
    // A zero-length sample must leave the report pending for the retry.
    assert(gInputWake.pending == 1);
    gInputWake.wait(0);
    assert(elapsed == 0);
    gInputWake.acknowledge();
    report(); report(); report();
    assert(wakes == start + 4);
    elapsed = 0;
    gInputWake.wait(0); // already pending before registration
    assert(elapsed == 0);
    gInputWake.acknowledge();
    during = report;
    gInputWake.wait(300);
    assert(elapsed == 16 && !gInputWake.pending);
    during = nullptr;
    elapsed = 300;
    report();
    assert(gInputWake.pending == 1); // exact expiry
    gInputWake.acknowledge();
    stats[2] = 0;
    report();
    stats[2] = 1;
    sheng_system_sleeping = 1;
    report();
    sheng_system_sleeping = 0;
    gInputWake.configure(1, 0);
    report();
    assert(!gInputWake.pending);

    // Independent governors must not consume one another's notifications.
    InputWake gpu{};
    gpu.configure(1, 300);
    gInputWake.configure(1, 300);
    gpu.notify();
    gInputWake.notify();
    gInputWake.acknowledge();
    assert(gpu.pending == 1);
    elapsed = 0;
    gpu.wait(0);
    assert(elapsed == 0);
    gpu.acknowledge();
}

void testLaunch() {
    InputWake cpu{}, gpu{};
    cpu.configure(1, 300, 1200, 150);
    gpu.configure(1, 300, 1200, 80);
    uint64_t end = 0;
    elapsed = 100;
    cpu.launch(); // background launch, no report
    assert(!cpu.pending);
    cpu.notify(); gpu.notify();
    cpu.acknowledge(); gpu.acknowledge();
    cpu.wait(400); gpu.wait(400);
    elapsed = 460;
    cpu.launch();
    assert(cpu.pending && !gpu.pending);
    cpu.acknowledge();
    cpu.extend(462, true, end);
    assert(end == 610 && cpu.extensions == 1);
    elapsed = 710;
    cpu.launch(); // a second client cannot extend the same report
    assert(!cpu.pending);
    gpu.launch();
    gpu.wait(400); // signal before registration
    gpu.acknowledge();
    gpu.extend(712, true, end);
    assert(end == 790 && gpu.extensions == 1);

    elapsed = 800;
    cpu.notify(); cpu.acknowledge();
    cpu.wait(1100);
    elapsed = 1040;
    cpu.launch(); // coalesce into the ongoing boost without waking twice
    assert(!cpu.pending);
    end = 1100;
    cpu.extend(1050, true, end);
    assert(end == 1190 && cpu.extensions == 2);
    elapsed = 1200;
    cpu.notify(); cpu.acknowledge();
    elapsed = 2400;
    cpu.launch(); // expired at the boundary
    assert(!cpu.pending);
    cpu.notify(); cpu.acknowledge();
    elapsed = 2800;
    cpu.launch();
    cpu.extend(2801, false, end); // quiesce wins over a racing launch
    cpu.acknowledge();
    cpu.extend(2802, true, end);
    assert(!end && cpu.extensions == 2);
    stats[2] = 0;
    cpu.notify();
    stats[2] = 1;
    cpu.launch();
    assert(!cpu.pending);

    for (unsigned window : {0u, 1200u}) {
        InputWake shortBoost{};
        shortBoost.configure(1, 50, window, 150);
        elapsed = 3000;
        shortBoost.notify(); shortBoost.acknowledge();
        elapsed = 3100;
        shortBoost.launch();
        shortBoost.extend(3101, true, end);
        assert(end == (window ? 3150u : 0u));
    }
    for (unsigned enabled : {0u, 1u}) {
        InputWake disabled{};
        disabled.configure(enabled, enabled ? 0 : 300, 1200, 150);
        disabled.notify(); disabled.launch();
        assert(!disabled.pending && !disabled.launchUntil);
    }
}

int main() {
    cycle(dark);
    assert(elapsed == 16 && cur[0] == 6 && cur[1] == 4 && cur[2] == 4);
    assert(notifications == std::vector<int>{0});
    ++inputs; ++submitsCount;
    cycle(light);
    assert(elapsed == 1 && native_cpufreq_boosts == 1 && native_cpufreq_frame[1] == 1);
    assert(cur[0] == 11 && cur[1] == 11 && cur[2] == 11);
    assert((notifications == std::vector<int>{0, 1}));
    const unsigned previous = wakes;
    publishBrightness(43);
    assert(wakes == previous);
    cycle(dark);
    cycle(light, true);  // dt == 0, wake just before assert_wait_timeout
    assert(elapsed == 0 && (notifications == std::vector<int>{0, 1, 0, 1}));
    cycle(dark);
    cycle([] { light(); dark(); light(); });
    cycle(nullptr);
    assert(elapsed == 16 && (notifications == std::vector<int>{0, 1, 0, 1, 0, 1, 0, 1}));
    cycle(dark);
    cycle(nullptr);
    assert(elapsed == 128 && notifications.size() == 9 && notifications.back() == 0);
    light();
    testInputWake();
    testLaunch();
    for (unsigned hz : {60u, 120u, 144u}) {
        refresh = {hz, false};
        for (unsigned n = 0; n < 5; ++n) cycle(nullptr);
        assert(elapsed == 16);
        ++submitsCount;
        cycle(nullptr);
        assert(elapsed == 16);
        const auto floors = native_cpufreq_frame[1];
        ++submitsCount;
        cycle(nullptr);
        assert(elapsed == (hz == 60 ? 16u : hz == 120 ? 8u : 7u));
        assert(native_cpufreq_frame[1] == floors + 1);
    }
    for (unsigned timing : {0u, 1u, 2u}) {
        dark();
        __atomic_exchange_n(&gHeatPanelWake, 0u, __ATOMIC_ACQUIRE);
        early = timing == 1 ? light : nullptr;
        during = timing == 2 ? light : nullptr;
        elapsed = 0;
        waitForHeatPanelWake();
        assert(elapsed == (timing == 0 ? 1000u : timing == 1 ? 0u : 1u));
    }
    for (unsigned count : {3u, 12u, 13u}) {
        Levels l = {count, {}};
        for (unsigned i = 0; i < count; ++i) l.khz[i] = (i + 1) * 100000;
        const unsigned top = count - 1;
        for (unsigned d = 0; d < 3; ++d) {
            cur[d] = down[d] = quiet[d] = 0;
            tick(l, d, false, 1000, top);
            assert(cur[d] == top && vote[d] == top);
            __atomic_store_n(&sheng_system_sleeping, 1u, __ATOMIC_RELEASE);
            for (unsigned i = 0; i < 5; ++i) {
                tick(l, d, false, 1000, top);
                assert(cur[d] == 0 && vote[d] == 0);
            }
            __atomic_store_n(&sheng_system_sleeping, 0u, __ATOMIC_RELEASE);
            tick(l, d, false, 1000, top);
            assert(cur[d] == top && vote[d] == top);
            tick(l, d, true, 1000, top);
            const unsigned cap = d == 0 ? count / 2 : (count > 3 ? count / 3 : 0);
            assert(cur[d] == cap && vote[d] == cap);
            tick(l, d, true, 0, top);
            assert(cur[d] == 0 && vote[d] == 0);
        }
        tick(l, 0, false, 1000, top);
        for (unsigned i = 1; i <= 4; ++i) {
            tick(l, 0, false, 0, top);
            assert(cur[0] == (i < 4 ? top : 0) && vote[0] == cur[0]);
        }
        tick(l, 0, false, 1000, top);
        tick(l, 0, false, 1000, 1);
        assert(cur[0] == 1 && vote[0] == 1);
    }
}
"""


def simulate(cpu):
    # Use the production load selection and voting code, skipping hardware telemetry.
    start = cpu.index("unsigned want =")
    telemetry = cpu.index("if (busy[d] >= 500", start)
    floors = cpu.index("if (framing)", telemetry)
    end = cpu.index("const uint64_t voteNs", floors)
    policy = cpu[start:telemetry] + cpu[floors:end]
    source_text = (PACKAGE / "CpuFreqProbe.cpp").read_text(encoding="utf-8")
    helpers = source_text[source_text.index("static uint32_t gPanelWake;"):source_text.index("namespace {")]
    helpers += source_text[source_text.index("void syncPanelPower("):source_text.index("uint32_t gpuSubmits()")]
    thermal = PACKAGE / "ThermalProbe.cpp"
    heat = thermal.read_text(encoding="utf-8")
    helpers += heat[heat.index('extern "C" void sheng_thermal_panel_wake'):heat.index("namespace {")]
    helpers += "void waitForHeatPanelWake() {" + function(thermal, "waitForHeatPanelWake") + "\n}\n"
    publish = function(PACKAGE / "AppleARMBacklight.cpp", "publishBrightness")
    wait = cpu[cpu.index("__atomic_exchange_n(&gPanelWake"):cpu.index("uint64_t busy[3]")]
    feedback = cpu[cpu.index("if (!screenOff && !sleeping && boostAbs"):cpu.index("rec.flags =")]
    ddr_start = cpu.index("liuqin_memory_speed(", cpu.index("updateL3("))
    feedback += "\n        " + cpu[ddr_start:cpu.index(";", ddr_start) + 1] + "\n"
    program = HOST.replace("// POLICY", policy).replace("// HELPERS", helpers).replace("// PUBLISH", publish)
    program = program.replace("// WAIT", wait).replace("// FEEDBACK", feedback)
    windows = os.name == "nt"
    compiler = os.getenv("CXX", "g++" if windows else "c++")
    env = os.environ.copy()
    if windows and (binary := shutil.which(compiler)):
        # Let MinGW's compiler helpers and the test load matching runtime DLLs.
        env["PATH"] = str(Path(binary).parent) + os.pathsep + env["PATH"]
    flags = ["-std=c++17", "-Wall", "-Wextra", "-I", str(PACKAGE)]
    if not windows:
        flags.append("-fsanitize=address,undefined")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "policy.cpp"
        exe = Path(tmp) / ("policy.exe" if windows else "policy")
        source.write_text(program, encoding="utf-8")
        subprocess.run([compiler, *flags, str(source), "-o", str(exe)], check=True, env=env)
        subprocess.run([str(exe)], check=True, env=env)


if __name__ == "__main__":
    simulate(check_sources())
    print("Screen-off source checks, CPU governor and thermal wake simulations passed.")
