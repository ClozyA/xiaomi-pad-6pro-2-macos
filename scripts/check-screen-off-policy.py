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
    check("CPU", cpu, f"const bool screenOff = (&native_backlight_stats && {off});",
          "const bool sleepPending = " + sleeping, "IOSleep(sleepPending ? 250 : (screenOff ? 128 : 16));",
          "IOLockLock(gLock);", "const bool sleeping = " + sleeping,
          "if (!screenOff && !sleeping && boostAbs", "if (!screenOff && !sleeping && frameAbs",
          "const bool framing = !screenOff && !sleeping &&", "const bool boost = !screenOff && !sleeping &&",
          "if (sleeping) { want = 0;",
          "if (prevCur > top || ((screenOff || sleeping) && prevCur > want)) down[d] = 4;", "IOLockUnlock(gLock);")
    check("GPU", gpu, "bool was_screen_off = false, was_sleeping = false;",
          "for (;;) { IOSleep(was_sleeping ? 250 : (was_screen_off ? 128 : 16));",
          "const bool screen_off = (&native_backlight_stats != nullptr) && "
          "(native_backlight_stats[0] >= 3) && (native_backlight_stats[2] == 0);",
          "was_screen_off = screen_off;", "IOLockLock(g_dcvs_lock);", "const bool sleeping = " + sleeping,
          "was_sleeping = sleeping;", "if (screen_off || sleeping) { want = 1; idle = true; load = {};",
          "if (want != cur || vote_dirty)", "IOLockUnlock(g_dcvs_lock);")
    check("thermal", thermal.read_text(encoding="utf-8"),
          'extern "C" { extern volatile int32_t native_backlight_stats[8] __attribute__((weak_import));')
    check("sampler", function(thermal, "samplerThread"),
          f"const bool screenOff = &native_backlight_stats != nullptr && {off};",
          "IOSleep(screenOff && gPeriodMs < 1000 ? 1000 : gPeriodMs);")
    check("heat", (PACKAGE / "HeatLimit.h").read_text(encoding="utf-8"), "HEAT_PERIOD_MS = 250,")
    check("heat", function(thermal, "heatThread"), "IOSleep(HEAT_PERIOD_MS);")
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

volatile uint32_t sheng_system_sleeping;
struct Levels { unsigned count; uint32_t khz[16]; };
unsigned cur[3], down[3], quiet[3], changes[3], vote[3];
void setLevel(unsigned d, unsigned level) { vote[d] = level; }

void tick(const Levels &l, unsigned d, bool screenOff, unsigned load, unsigned top) {
    const unsigned prevCur = cur[d];
    uint64_t busy[3] = {};
    busy[d] = load;
    const bool sleeping = __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE);
    const bool framing = false, boost = false;
    const unsigned gFramePct = 0;
    // POLICY
}

int main() {
    for (unsigned count : {3u, 12u, 13u}) {
        Levels l = {count, {}};
        for (unsigned i = 0; i < count; ++i) l.khz[i] = (i + 1) * 100000;
        const unsigned top = count - 1;
        for (unsigned d = 0; d < 3; ++d) {
            cur[d] = down[d] = 0;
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
    windows = os.name == "nt"
    compiler = os.getenv("CXX", "g++" if windows else "c++")
    env = os.environ.copy()
    if windows and (binary := shutil.which(compiler)):
        # Let MinGW's compiler helpers and the test load matching runtime DLLs.
        env["PATH"] = str(Path(binary).parent) + os.pathsep + env["PATH"]
    flags = ["-std=c++17", "-Wall", "-Wextra"]
    if not windows:
        flags.append("-fsanitize=address,undefined")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "policy.cpp"
        exe = Path(tmp) / ("policy.exe" if windows else "policy")
        source.write_text(HOST.replace("// POLICY", policy), encoding="utf-8")
        subprocess.run([compiler, *flags, str(source), "-o", str(exe)], check=True, env=env)
        subprocess.run([str(exe)], check=True, env=env)


if __name__ == "__main__":
    simulate(check_sources())
    print("Screen-off source checks and CPU governor simulation passed.")
