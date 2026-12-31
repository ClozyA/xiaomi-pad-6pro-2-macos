#!/usr/bin/env python3
"""Check the liuqin scheduler patch chain and run its selectors on the host."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

PATCHES = Path(__file__).resolve().parents[1] / "patches/xnu-12377"
EDGE = "sheng-edge-prime-cpu.patch"
CCIDX = "sheng-cpu-sched-ccidx.patch"
HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
STALE = re.compile(r"\(1ULL<<3\)\|\(1ULL<<4\)|0x18ULL|cpuid==3\|\|cpuid==4|a715_map", re.I)


def hunks(name):
    lines = (PATCHES / name).read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(("@@", "diff --git "))]
    for i, end in zip(starts, starts[1:] + [len(lines)]):
        if lines[i].startswith("diff --git "):
            source = lines[i].split()[-1]
            continue
        header = HEADER.match(lines[i])
        where = f"{name}:{i + 1}"
        if not header:
            raise SystemExit(f"{where}: invalid hunk header")
        body = lines[i + 1:end]
        if any(not line.startswith((" ", "-", "+")) for line in body):
            raise SystemExit(f"{where}: invalid diff line")
        old = [line[1:] for line in body if line[0] != "+"]
        new = [line[1:] for line in body if line[0] != "-"]
        if (len(old), len(new)) != (int(header[2] or 1), int(header[4] or 1)):
            raise SystemExit(f"{where}: counted -{len(old)} +{len(new)} in {lines[i]}")
        added = "".join(line[1:] for line in body if line.startswith("+"))
        if STALE.search("".join(added.split())):
            raise SystemExit(f"{where}: stale SM8550 selection")
        yield source, "\n".join(old), "\n".join(new)


def function(source, name):
    start = source.rindex("static inline ", 0, source.index("\n" + name + "("))
    return source[start:source.index("\n}", start) + 2]


series = (PATCHES / "series").read_text(encoding="utf-8").splitlines()
if series.index(EDGE) >= series.index(CCIDX):
    raise SystemExit("edge must precede ccidx")
edge, ccidx = list(hunks(EDGE)), list(hunks(CCIDX))
# Apply the overlapping hunks literally, including context and removed lines.
prim = next(new for path, _, new in edge if "\nsched_pick_idle_cpu(" in new)
for idx in (0, 1):
    path, before, after = ccidx[idx]
    if not path.endswith("/sched_prim.c") or prim.count(before) != 1:
        raise SystemExit(f"ccidx hunk {idx} does not match edge output")
    prim = prim.replace(before, after)
clutch = "\n".join(new for path, _, new in edge if path.endswith("/sched_clutch.c"))
rt = "\n".join(new for path, _, new in ccidx if path.endswith("/sched_rt.c"))

test = r"""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#define __AMP__ 1
#define BASEPRI_DEFAULT 31
#define BASEPRI_RTQUEUES 96
#define PSET_AMP_P 1
#define PROCESSOR_SET_NULL 0
#define TH_BUCKET_SHARE_BG 0
#define os_atomic_load(ptr, order) (*(ptr))
#define bit_count __builtin_popcountll
#define bit_test(map, cpu) ((map) & (1ULL << (cpu)))
typedef uint64_t cpumap_t;
typedef struct { int pset_type; uint64_t recommended_bitmask; unsigned pset_runnable_depth[1]; } pset_data, *processor_set_t;
typedef struct { int sched_pri; unsigned role; } thread_data, *thread_t;
static int sheng_edge_prime_cpu = 7, sheng_edge_ep_bg_keep = 1, sheng_edge_gold_spill_e = 1;
static volatile uint32_t sheng_sched_low_power;
static bool reserved;
#define sheng_sched_thread_prime_role(t) ((t)->role)
#define sheng_sched_thread_prime_role_ext(t) ((t)->role)
#define sheng_prime_reserved_for_render(p,t,r) reserved
#define sheng_sched_has_active_gpu_render() true
#define sheng_sched_cpu_running_role(cpu) 0u
#define pset_available_cpu_count(p) bit_count((p)->recommended_bitmask)
static int lsb_first(uint64_t map) { return map ? __builtin_ctzll(map) : -1; }
static int lsb_next(uint64_t map, int last) { return lsb_first(map & (~0ULL << (last + 1))); }
""" + "\n".join([
    function(prim, "sched_pick_idle_cpu"),
    function(rt, "sheng_rt_pick_p_cpu"),
    function(clutch, "sheng_edge_ep_bg_keep_active"),
    function(clutch, "sheng_edge_allow_gold_spill_to_e"),
]) + r"""
int main(void) {
    processor_set_t p = &(pset_data){PSET_AMP_P, 0, {5}};
    thread_t t = &(thread_data){79, 2};
    for (unsigned subset = 0; subset < 16; ++subset) {
        uint64_t map = subset << 4;
        uint64_t gold = map & 0x70;
        sheng_sched_low_power = 0;
        int rt_expected = (map & 0x80) ? 7 : (gold ? lsb_first(gold) : -1);
        assert(sheng_rt_pick_p_cpu(map) == rt_expected);
        /* In low-power mode, RT prefers idle Gold cores before waking Prime CPU 7. */
        sheng_sched_low_power = 1;
        int rt_lp_expected = gold ? lsb_first(gold) : (map ? 7 : -1);
        assert(sheng_rt_pick_p_cpu(map) == rt_lp_expected);
        sheng_sched_low_power = 0;
        /* Fallback for any non-0xF0 bit remains lsb_first(map), never -1. */
        assert(sheng_rt_pick_p_cpu(1ULL << 2) == 2);
        for (int mode = 0; mode < 4; ++mode) {
            reserved = mode == 1;
            sheng_sched_low_power = mode >= 2;
            /* mode 0: normal WS, mode 1: render-reserved WS, mode 2: low-power WS/FG, mode 3: low-power GPU render */
            t->role = mode == 3 ? 3 : 2;
            t->sched_pri = mode == 3 ? 47 : 79;
            int expected = (mode == 0 || mode == 3) ? rt_expected : (gold ? lsb_first(gold) : (map ? 7 : -1));
            assert(sched_pick_idle_cpu(p, map, -1, false, t) == expected);
            uint64_t reached = 0;
            for (int last = 3; last <= 7; ++last) {
                int cpu = sched_pick_idle_cpu(p, map, last, true, t);
                assert(cpu == -1 || (cpu >= 4 && cpu <= 7));
                if (cpu >= 0) reached |= 1ULL << cpu;
            }
            uint64_t expected_reached = (mode == 0 || mode == 3) ? ((map & 0x80) ? 0x80 : gold) : (gold ? gold : map);
            assert(reached == expected_reached);
        }
        sheng_sched_low_power = 0;
        t->role = 0;
        p->recommended_bitmask = map;
        bool parked = map != 0 && !(map & 0x40);
        assert(sheng_edge_ep_bg_keep_active(p) == parked);
        assert(sheng_edge_allow_gold_spill_to_e(p, t) == parked);
    }
}
"""

compiler = shutil.which(os.environ.get("CC", "gcc" if os.name == "nt" else "cc"))
if not compiler:
    raise SystemExit("Set CC to a C11 compiler")
env = os.environ.copy()
if os.name == "nt":
    env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]
with tempfile.TemporaryDirectory(prefix="liuqin-sched-") as tmp:
    exe = Path(tmp) / "sched.exe"
    subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", str(exe)],
                   input=test, text=True, check=True, env=env)
    subprocess.run([exe], check=True, env=env, timeout=30)
print(f"{len(edge) + len(ccidx)} hunks, idle patch overlap and 16 SM8475 P subsets passed")
