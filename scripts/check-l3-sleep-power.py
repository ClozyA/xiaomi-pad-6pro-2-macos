#!/usr/bin/env python3
"""Exercise liuqin power tables and EPSS votes without device hardware."""
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "drivers/LiuqinAdreno"
CPU = (ROOT / "package/CpuFreqProbe.cpp").read_text(encoding="utf-8")
GPU = (DRIVER / "PongAdrenoPlatform.cpp").read_text(encoding="utf-8")
SLEEP = (ROOT / "package/LiuqinSleep.cpp").read_text(encoding="utf-8")


def fragment(src, start, end):
    pos = src.index(start)
    return src[pos:src.index(end, pos)]


def ordered(src, *parts):
    pos = 0
    for part in parts:
        pos = src.index(part, pos) + len(part)


def check_sources():
    ordered((ROOT / "scripts/build-liuqin-gop-display-27.py").read_text(encoding="utf-8"),
            'weak, visibility("hidden"))) volatile uint32_t sheng_system_sleeping = 0;')
    for src in (CPU, GPU):
        ordered(src, 'extern "C" volatile uint32_t sheng_system_sleeping __attribute__((weak_import));')
    for message in ("WillNotSleep", "HasPoweredOn"):
        ordered(fragment(SLEEP, f"case kIOMessageSystem{message}:", "break;"),
                "__atomic_store_n(&sheng_system_sleeping, 0u, __ATOMIC_RELEASE)")
    ordered(fragment(CPU, "void governorThread(", 'extern "C" void sheng_cpufreq_sleep'),
            "IOLockLock(gLock)", "__atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE)",
            "auto &cur = gCur", "updateL3(ready, screenOff, sleeping, l3Ready, l3Down)",
            "cur[d] = sleeping ? 0u : l.count - 1;", "if (sleeping) {", "want = 0;",
            "IOLockUnlock(gLock)")
    ordered(GPU, "g_dcvs_lock = IOLockAlloc()", "PongAdrenoGmuStartPower(", "if (ps) return;",
            "g_gpu_cur = PongAdrenoPowerLevelCount - power_level;", "g_gpu_vote_dirty = false;",
            "__atomic_store_n(&g_gmu_power_ready, true, __ATOMIC_RELEASE)")
    ordered(fragment(GPU, "static void gpu_dcvs_loop(", "static void start_gpu_dcvs("),
            "IOLockLock(g_dcvs_lock)", "unsigned cur = g_gpu_cur;", "IOLockUnlock(g_dcvs_lock)",
            "for (;;)", "IOLockLock(g_dcvs_lock)", "__atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE)",
            "cur = g_gpu_cur;", "bool &vote_dirty = g_gpu_vote_dirty;",
            "lq_gpu_level_next(", "PongAdrenoGmuVotePerfLevel(&gmu, want, bus)",
            "g_gpu_cur = cur = want;", "IOLockUnlock(g_dcvs_lock)")
    ordered(GPU, 'extern "C" void sheng_gpu_sleep_quiesce(void)',
            "__atomic_load_n(&g_gmu_power_ready, __ATOMIC_ACQUIRE)", "IOLockLock(g_dcvs_lock)",
            "g_gpu_cur != 1u || g_gpu_vote_dirty", "PongAdrenoGmuVotePerfLevel(&gmu, 1u, bus)",
            "g_gpu_cur = 1u;", "g_gpu_vote_dirty = false;", "g_gpu_vote_dirty = true;",
            "IOLockUnlock(g_dcvs_lock)")
    thread = fragment(SLEEP, "void sleepThread(", "\n}")
    assert not re.search(r"\bIOSleep\s*\(\s*1000\s*\)", thread)
    restore = fragment(SLEEP, "void restore()", "\n}")
    assert not re.search(r"\b(?:IOLog|thread_wakeup\w*|\w*(?:lock|lck)\w*)\s*\(", restore, re.I)
    for message in ("HasPoweredOn", "WillNotSleep", "WillSleep"):
        case = fragment(SLEEP, f"case kIOMessageSystem{message}:", "break;")
        assert "logSleepWait();" in case, message
    ordered(fragment(SLEEP, "case kIOMessageSystemWillSleep:", "break;"),
            "__atomic_store_n(&sheng_system_sleeping, 1u, __ATOMIC_RELEASE)",
            "sheng_wifi_sleep_radio(1);", "if (sheng_cpufreq_sleep_quiesce) sheng_cpufreq_sleep_quiesce();",
            "if (sheng_gpu_sleep_quiesce) sheng_gpu_sleep_quiesce();")


POWER = r"""
#include <assert.h>
#include "PongAdrenoPower.h"
int main(void) {
    const uint8_t rail[] = {0,0, 64,0, 128,0, 0,1, 160,1};
    const uint8_t bcm[] = {0x40,0x42,0x0f,0, 4,0,0,0};
    const PongPowerInputs in = {
        0x07030002, 1,
        {0x30000,rail,sizeof rail}, {0x30004,rail,sizeof rail}, {0x30008,rail,sizeof rail},
        {0x50000,bcm,sizeof bcm}, {0x50004,bcm,sizeof bcm},
        {0x50008,bcm,sizeof bcm}, {0x5000c,bcm,sizeof bcm}
    };
    const unsigned floor = BOARD_GPU_FLOOR;
    assert(floor >= 1 && floor <= PongAdrenoPowerLevelCount);
    PongPowerTables idle;
    assert(PongAdrenoBuildPowerTables(&in, PongAdrenoPowerLevelCount - floor, &idle) == PongPowerSuccess);
    assert(idle.gpu_index == floor && idle.bus_index <= 5);
    assert(idle.bandwidth[31 + 8 * idle.bus_index + 2] == 0x40000000u);
    assert(idle.bus_index == 2);

    for (unsigned level = 0; level <= 12; level += 12) {
        PongPowerTables table;
        assert(PongAdrenoBuildPowerTables(&in, level, &table) == PongPowerSuccess);
        assert(table.gpu_index == (level ? 1u : 13u));
        for (unsigned i = 0; i < 12; ++i) {
            const uint32_t *row = &table.bandwidth[31 + 8*i];
            assert(row[2] == (i < 6 ? 0x40000000u : 0x60000008u));
            if (i) assert((row[0] & row[1] & 0x20000000u) != 0);
        }
    }
}
"""

# Compile the driver's LUT, vote, governor and sleep code with fake EPSS windows.
EPSS = r"""
#include <cassert>
#include <cstdint>
#include "GpuLevelPolicy.h"
#include "PongAdrenoPower.h"
#include "PongAdrenoPowerProfile.h"
#include "../../package/HeatLimit.h"
volatile uint32_t sleepFlag, *flag = &sleepFlag;
#define sheng_system_sleeping (*flag)
using event_t = void *;
constexpr int THREAD_UNINT = 0, NSEC_PER_MSEC = 1000000, THREAD_CONTINUE_NULL = 0;
void thread_wakeup(event_t) {}
void assert_wait_timeout(event_t, int, unsigned, int) {}
void IOSleep(unsigned) {}
void thread_block(int) {}
uint64_t fakeTime = 1;
uint64_t mach_absolute_time() { return fakeTime; }
int32_t (*light)[16] = nullptr;
#define native_backlight_stats (*light)
#include "../../package/InputWake.h"
#include "../../package/CpuFreqIdle.h"
InputWake gInputWake{};
uint32_t (*limits)[4] = nullptr;
#define native_heat_limit_pm (*limits)
struct IOMemoryMap;
struct IOLock { bool held; };
void IOLockLock(IOLock *l) { assert(!l->held); l->held = true; }
void IOLockUnlock(IOLock *l) { assert(l->held); l->held = false; }
""" + fragment(CPU, "constexpr unsigned kDomainCpus", "uint32_t rd32(") + r"""
static_assert(kL3Base == 0x17d90000);
bool ddrRest;
void liuqin_memory_speed(uint32_t load, bool boost, bool off, uint64_t ns) {
    assert(gLock->held);
    if (sheng_system_sleeping || !ns) assert(off && !boost);
    ddrRest = off || (!boost && !load);
}
uint32_t regs[5][kWindowSize / 4];
uint32_t rd32(uintptr_t va, uint32_t reg) { return regs[va][reg / 4]; }
void wr32(uintptr_t va, uint32_t reg, uint32_t value) {
    assert(gLock->held);
    if (sheng_system_sleeping) assert(value == 1); // minimum LUT row, including the first write
    regs[va][reg / 4] = value;
}
""" + fragment(CPU, "uint32_t lutKHz(", "\n") + "\n" + fragment(
    CPU, "struct Levels {", "// Touches on the screen") + fragment(
    CPU, 'extern "C" void sheng_cpufreq_sleep_quiesce', 'extern "C" void sheng_cpufreq_poll') + fragment(
    CPU, "volatile uint32_t native_cpufreq_gov", "extern volatile uint32_t native_adreno_method_stats") + r"""
uint32_t inputs, submits;
uint32_t userInputs() { return inputs; }
uint32_t gpuSubmits() { return submits; }
uint32_t *turnip = &submits, (*m2v)[22][4] = nullptr;
#define native_liuqin_gpu_submits (*turnip)
#define native_adreno_method_stats (*m2v)

void cpuSleep() {
    bool ready[3] = {}, l3Ready = false;
    unsigned down[3] = {}, quiet[3] = {}, l3Down = 0;
    unsigned changes[3] = {}, full[3] = {}, late[3] = {};
    uint64_t khzNs[3] = {}, busyNs[3] = {}, fullVote[3] = {}, fullState[3] = {};
    uint64_t t = 0, boostEnd = 0, frameEnd = 0;
    const uint64_t boostAbs = 10, frameAbs = 10, ns = 16000000;
    uint32_t touches = 0, recent = 0, submits = 0;
    bool screenOff = false, offBeforeWait = false;
    liuqin::CpuFreqIdle idlePolicy{true};
    const bool activity = false, sleepPending = false;
    for (unsigned va = 1; va <= 4; ++va) {
        unsigned rows[] = {30, 20, 40, 40};
        for (unsigned i = 0; i < 4; ++i) regs[va][kRegFreqLut / 4 + i] = (1u << 30) | rows[i];
    }
    auto tick = [&](bool idle = false) {
        ++t;
        if (!idle) { ++inputs; ++::submits; }
        bool settling = false;
        const uint32_t busyAll = idle ? 0 : 8000;
        uint64_t busy[3] = {};
        if (!idle) busy[0] = busy[1] = busy[2] = 1000;
        native_cpufreq_rec rec = {};
        [[maybe_unused]] uint64_t votes[3] = {}, states[3] = {};
""" + fragment(CPU[CPU.index("void governorThread("):], "        IOLockLock(gLock);",
               "        // Single governor writer") + r"""
        assert(!gLock->held);
        if (idle) return;
        assert(ddrRest == !!sheng_system_sleeping);
        const unsigned expected = sheng_system_sleeping ? 0 : 2;
        for (unsigned d = 0; d < 3; ++d)
            assert(ready[d] && gCur[d] == expected && gDomain[d].voted == gLevels[d].index[expected]);
        assert(l3Ready && gL3Cur == expected && gL3.voted == gL3Levels.index[expected]);
        if (sheng_system_sleeping) assert(!rec.flags);
    };
    // First-ever vote asleep, then repeat with initialized domains and live boost windows.
    for (unsigned pass = 0; pass < 3; ++pass) {
        __atomic_store_n(&sheng_system_sleeping, 1u, __ATOMIC_RELEASE);
        if (pass == 1) sheng_cpufreq_sleep_quiesce(); // pass 2 samples the flag before quiesce
        for (int i = 0; i < 5; ++i) tick();
        __atomic_store_n(&sheng_system_sleeping, 0u, __ATOMIC_RELEASE); // WillNotSleep
        tick(); tick();
        assert(boostEnd > t && frameEnd > t);
    }
    // Release both floors, drain the CPU and L3 votes, then enter long waits.
    const liuqin::Refresh refresh{60, false};
    for (int i = 0; i < 40; ++i) {
        tick(true);
        assert(idlePolicy.pollMs(refresh, false, false) == 16);
    }
    assert(!gCur[0] && !gCur[1] && !gCur[2] && !gL3Cur && !l3Down);
    for (int i = 0; i < 200; ++i) tick(true);
    assert(idlePolicy.pollMs(refresh, false, false) == 32);
    for (int i = 0; i < 450; ++i) tick(true);
    assert(idlePolicy.pollMs(refresh, false, false) == 64);
    idlePolicy.enabled = false;
    offBeforeWait = screenOff = true;
    for (int i = 0; i < 625; ++i) tick(true);
    assert(idlePolicy.pollMs(refresh, true, false) == 256);
    sleepFlag = 1;
    tick(true);
    sleepFlag = 0;
    assert(idlePolicy.pollMs(refresh, true, false) == 128);
    offBeforeWait = screenOff = false;
    idlePolicy.enabled = true;
    tick();
    assert(idlePolicy.pollMs(refresh, false, false) == 16);
}

IOLock gpuLock, *g_dcvs_lock = &gpuLock;
bool g_gpu_vote_dirty, g_gpu_reset_baseline, g_gmu_power_ready = true, fail;
unsigned g_gpu_cur = 2, calls, gmu, native_gpu_dcvs[15], native_liuqin_gpu_stats[8];
constexpr int PongGpuSuccess = 0, PongGpuTimeout = 1;
""" + fragment(GPU, '// Cumulative sleep vote outcomes', 'static bool g_gpu_reset_baseline') + r"""
int PongAdrenoGmuVotePerfLevel(unsigned *, unsigned level, unsigned bus) {
    assert(gpuLock.held);
    if (sheng_system_sleeping) assert(level == 1 && bus == 2);
    ++calls;
    return fail ? 1 : PongGpuSuccess;
}
uint32_t user_inputs() { return inputs; }
void absolutetime_to_nanoseconds(uint64_t t, uint64_t *ns) { *ns = t; }
""" + fragment(GPU, 'extern "C" void sheng_gpu_sleep_quiesce', 'extern "C" void liuqin_adreno_start_optional') + r"""
// GCC -Wextra rejects the enum/unsigned thermal-limit ternary in the kernel source.
void gpuSleep() {
    constexpr unsigned PongAdrenoPowerLevelCount = ::PongAdrenoPowerLevelCount;
    const unsigned floor = 2;
    const uint64_t wake_abs = 50000000, boost_abs = 300000000;
    uint64_t idle_since = 0, touch_end = 0, wake_end = 0, win_mhz = 0, win_busy = 0, win_ns = 0;
    uint64_t last_t = 0, last_busy = 0, counter = 0;
    unsigned cur = g_gpu_cur, touches = inputs, gmuReads = 0, coreReads = 0;
    bool was_sleeping = false, was_screen_off = false, idle = true, pacing = false;
    constexpr unsigned PongGpuCore = 0, windows[] = {0};
    auto gmu_busy_ticks = [&] { assert(gpuLock.held && !sleepFlag); ++gmuReads; return counter; };
    auto rd = [&](unsigned, unsigned reg) {
        assert(gpuLock.held && !sleepFlag && (reg == 0x2018 || reg == 0x201c));
        ++coreReads;
        return reg;
    };
""" + fragment(GPU, "    uint32_t mhz[PongAdrenoPowerLevelCount", "    IOLockLock(g_dcvs_lock);") + r"""
    auto tick = [&] {
        fakeTime += 16000000; ++inputs;
        do {
""" + fragment(GPU[GPU.index("static void gpu_dcvs_loop("):], "        IOLockLock(g_dcvs_lock);",
               "        if (win_ns >=") + r"""
        } while (false);
        assert(!was_screen_off);
        assert(!gpuLock.held && was_sleeping == bool(sheng_system_sleeping));
        assert(pacing == (!was_sleeping && win_ns != 0));
    };
    tick();
    assert(gmuReads == 1 && !coreReads && !win_ns);
    tick();
    assert(gmuReads == 2 && coreReads == 2);
    assert(g_gpu_cur > 1 && touch_end > fakeTime && wake_end > fakeTime);
    __atomic_store_n(&sheng_system_sleeping, 1u, __ATOMIC_RELEASE);
    fail = true;
    sheng_gpu_sleep_quiesce();
    assert(g_gpu_vote_dirty && liuqin_gpu_sleep_votes[1] == 1);
    fail = false;
    for (int i = 0; i < 5; ++i) {
        tick();
        assert(g_gpu_cur == 1 && !g_gpu_vote_dirty && idle && !load.run_ns && !load.at);
    }
    assert(liuqin_gpu_sleep_votes[0] == 1);
    sheng_gpu_sleep_quiesce();
    assert(liuqin_gpu_sleep_votes[3] == 1);
    noteSleepVote(2);
    assert(liuqin_gpu_sleep_votes[2] == 1);
    // A dirty vote must retry even when the cached level already matches.
    g_gpu_vote_dirty = true;
    unsigned before = calls;
    tick();
    assert(calls == before + 1 && !g_gpu_vote_dirty && g_gpu_cur == 1);
    assert(gmuReads == 2 && coreReads == 2 && !win_ns && !win_mhz && !win_busy);
    counter = 192000000;
    fakeTime += 10000000000ull;
    __atomic_store_n(&sheng_system_sleeping, 0u, __ATOMIC_RELEASE);
    tick();
    assert(gmuReads == 3 && coreReads == 2 && !win_ns && last_busy == counter && last_t == fakeTime);
    counter += 19200;
    tick();
    assert(win_ns == 16000000 && win_busy == 1000000);
    assert(!idle && mhz[g_gpu_cur] >= LQ_GPU_INPUT_MHZ);
    // The OS can suspend the governor before its first sleeping tick.
    sleepFlag = 1;
    sheng_gpu_sleep_quiesce();
    sleepFlag = 0;
    counter = 0;
    tick();
    assert(last_busy == 0 && last_t == fakeTime && !win_ns && !load.run_ns);
    tick();
    assert(win_ns == 16000000 && !win_busy);
}

int main() {
    IOLock lock = {};
    gLock = &lock;
    gL3.va = 4;
    regs[4][kRegEnable / 4] = 1;
    // Unsorted rows, a turbo-marked minimum below the CPU floor, cap and duplicate end.
    unsigned rows[] = {30, 10 | (1u << 16), 20, 40, 50, 50};
    for (unsigned i = 0; i < 6; ++i) regs[4][kRegFreqLut / 4 + i] = (1u << 30) | rows[i];
    gCapKHz = 40 * kXoKHz;
    gFloorKHz = 20 * kXoKHz;
    bool ready[3] = {true, true, true}, l3Ready = false;
    unsigned down = 0;
    for (unsigned d = 0; d < 3; ++d) {
        gDomain[d].va = d + 1;
        regs[d + 1][kRegEnable / 4] = 1;
        gLevels[d].count = 3 + d;
        gLevels[d].index[0] = 7;
    }
    auto tick = [&](bool off = false) {
        IOLockLock(gLock);
        updateL3(ready, off, false, l3Ready, down);
        IOLockUnlock(gLock);
        assert(gL3.voted == gL3Levels.index[gL3Cur]);
        assert(rd32(4, kRegL3Vote) == gL3Levels.index[gL3Cur]);
    };
    for (unsigned i = 0; i < 3; ++i) { tick(); assert(gL3Cur == 3); }
    tick();
    assert(gL3Levels.count == 4 && gL3Cur == 0 && gL3.voted == 1);
    assert(gL3.votedKHz == 10 * kXoKHz);
    gCur[0] = 1;
    tick();
    assert(gL3Cur == 2); // 50% of three steps rounds up
    gCur[2] = 4;
    tick();
    assert(gL3Cur == 3);
    tick(true);
    assert(gL3Cur == 0);
    gCur[1] = 2;
    tick();
    assert(gL3Cur == 3);
    sheng_cpufreq_sleep_quiesce();
    assert(ddrRest && !lock.held && gL3Cur == 0 && rd32(4, kRegL3Vote) == 1);
    for (unsigned d = 0; d < 3; ++d)
        assert(gCur[d] == 0 && rd32(d + 1, kRegPerfState) == 7);
    cpuSleep();
    gpuSleep();
}
"""


def run(name, code, standard, *sources):
    windows = os.name == "nt"
    cpp = standard == "c++17"
    compiler = os.getenv("CXX", "g++" if windows else "c++") if cpp else os.getenv("CC", "gcc" if windows else "cc")
    env = os.environ.copy()
    flags = [f"-std={standard}", "-Wall", "-Wextra", "-Werror", "-O1"]
    if windows:
        if binary := shutil.which(compiler):
            env["PATH"] = str(Path(binary).parent) + os.pathsep + env["PATH"]
    else:
        flags.append("-fsanitize=address,undefined")
    with tempfile.TemporaryDirectory(prefix="liuqin-power-") as tmp:
        source = Path(tmp) / (name + (".cpp" if cpp else ".c"))
        exe = Path(tmp) / (name + (".exe" if windows else ""))
        source.write_text(code, encoding="utf-8")
        subprocess.run([compiler, *flags, "-I", DRIVER, source, *sources, "-o", exe], check=True, env=env)
        subprocess.run([exe], check=True, env=env)


if __name__ == "__main__":
    check_sources()
    args = tomllib.loads((ROOT / "board.toml").read_text(encoding="utf-8"))["payload"]["kernel_args"]
    floors = [arg.split("=", 1)[1] for arg in args if arg.startswith("gpu-dcvs-min=")]
    if len(floors) != 1 or floors[0] != "2":
        raise ValueError("expected exactly one gpu-dcvs-min=2 in board.toml")
    run("power", f"#define BOARD_GPU_FLOOR {int(floors[0])}u\n" + POWER, "c11", DRIVER / "PongAdrenoPower.c")
    run("epss", EPSS, "c++17")
    print("PASS: GPU power tables, DCVS and sleep wiring, L3 scaling and CPU/L3 sleep votes")
