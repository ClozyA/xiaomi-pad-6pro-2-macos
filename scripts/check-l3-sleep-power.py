#!/usr/bin/env python3
"""Exercise liuqin power tables and EPSS votes without device hardware."""
import os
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
    ordered(fragment(CPU, "void governorThread(", 'extern "C" void sheng_cpufreq_sleep'),
            "IOLockLock(gLock)", "auto &cur = gCur", "updateL3(ready, screenOff, l3Ready, l3Down)",
            "IOLockUnlock(gLock)")
    ordered(GPU, "g_dcvs_lock = IOLockAlloc()", "PongAdrenoGmuStartPower(", "if (ps) return;",
            "g_gpu_cur = PongAdrenoPowerLevelCount - power_level;", "g_gpu_vote_dirty = false;",
            "__atomic_store_n(&g_gmu_power_ready, true, __ATOMIC_RELEASE)")
    ordered(fragment(GPU, "static void gpu_dcvs_loop(", "static void start_gpu_dcvs("),
            "IOLockLock(g_dcvs_lock)", "unsigned cur = g_gpu_cur;", "IOLockUnlock(g_dcvs_lock)",
            "for (;;)", "IOLockLock(g_dcvs_lock)", "cur = g_gpu_cur;", "bool &vote_dirty = g_gpu_vote_dirty;",
            "lq_gpu_level_next(", "PongAdrenoGmuVotePerfLevel(&gmu, want, bus)",
            "g_gpu_cur = cur = want;", "IOLockUnlock(g_dcvs_lock)")
    ordered(GPU, 'extern "C" void sheng_gpu_sleep_quiesce(void)',
            "__atomic_load_n(&g_gmu_power_ready, __ATOMIC_ACQUIRE)", "IOLockLock(g_dcvs_lock)",
            "g_gpu_cur != 1u || g_gpu_vote_dirty", "PongAdrenoGmuVotePerfLevel(&gmu, 1u, bus)",
            "g_gpu_cur = 1u;", "g_gpu_vote_dirty = false;", "g_gpu_vote_dirty = true;",
            "IOLockUnlock(g_dcvs_lock)")
    ordered(fragment(SLEEP, "case kIOMessageSystemWillSleep:", "break;"),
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
struct IOMemoryMap;
struct IOLock { bool held; };
void IOLockLock(IOLock *l) { assert(!l->held); l->held = true; }
void IOLockUnlock(IOLock *l) { assert(l->held); l->held = false; }
""" + fragment(CPU, "constexpr unsigned kDomainCpus", "uint32_t rd32(") + r"""
uint32_t regs[5][kWindowSize / 4];
uint32_t rd32(uintptr_t va, uint32_t reg) { return regs[va][reg / 4]; }
void wr32(uintptr_t va, uint32_t reg, uint32_t value) {
    assert(gLock->held);
    regs[va][reg / 4] = value;
}
""" + fragment(CPU, "uint32_t lutKHz(", "\n") + "\n" + fragment(
    CPU, "struct Levels {", "// Touches on the screen") + fragment(
    CPU, 'extern "C" void sheng_cpufreq_sleep_quiesce', 'extern "C" void sheng_cpufreq_poll') + r"""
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
        updateL3(ready, off, l3Ready, down);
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
    assert(!lock.held && gL3Cur == 0 && rd32(4, kRegL3Vote) == 1);
    for (unsigned d = 0; d < 3; ++d)
        assert(gCur[d] == 0 && rd32(d + 1, kRegPerfState) == 7);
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
