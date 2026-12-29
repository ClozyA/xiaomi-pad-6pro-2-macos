#!/usr/bin/env python3
"""Host checks of drivers/LiuqinAdreno/GpuLevelPolicy.h: the level the GPU settles at for the loads the tablet has shown."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "GpuLevelPolicy.h"
// SM8475's levels (PongAdrenoPowerLevels), lowest first
static const uint32_t kMHz[14] = {0, 220, 285, 324, 364, 439, 515, 580, 645, 710, 765, 815, 862, 900};
enum {kTop = 13, kFloor = 5};
static unsigned checks;
static void check(bool ok, const char *what) {++checks; if (!ok) {fprintf(stderr, "FAIL: %s\n", what); exit(1);}}
struct run {unsigned level, highest, changes; uint64_t mean, top_after_us; double busy;};
// One job of `job_us` (as long as it takes at 900 MHz) every `period_us`, from level `start`, for `seconds`; a job that is late starts when
// the one before it is done. The figures are of the second half; top_after_us: when the top level was first asked for.
static struct run play(unsigned start, uint64_t job_us, uint64_t period_us, unsigned seconds, uint64_t window_us) {
    struct lq_gpu_load s;
    memset(&s, 0, sizeof(s));
    struct run r = {start, 0, 0, 0, 0, 0};
    double left = 0, busy = 0, all = 0, sum = 0;
    uint64_t next = 0, now = 0;
    const uint64_t end = (uint64_t)seconds * 1000000;
    while (now < end) {
        uint64_t used = 0;
        for (uint64_t i = 0; i < window_us; i += 10, now += 10) {
            if (job_us && now >= next) {left += job_us * 900.0; next += period_us;}
            if (left > 0) {left -= 10.0 * kMHz[r.level]; used += 10;}
        }
        const unsigned want = lq_gpu_level_next(&s, kMHz, kTop, kFloor, r.level, used * 1000, window_us * 1000);
        check(want >= kFloor && want <= kTop, "within the levels");
        check(want + 1 >= r.level, "down by one level at a time");
        if (now > end / 2) {
            busy += used; all += window_us; sum += kMHz[r.level] * (double)window_us;
            if (want != r.level) ++r.changes;
            if (r.level > r.highest) r.highest = r.level;
        }
        if (want == kTop && !r.top_after_us) r.top_after_us = now;
        r.level = want;
    }
    r.mean = (uint64_t)(sum / all);
    r.busy = busy * 100 / all;
    return r;
}
// Screen on, no input or thermal cap. Start rested and apply the loop's wake minimum after the load vote.
static void check_wake(unsigned floor, unsigned period_us) {
    struct lq_gpu_load load = {0};
    unsigned cur = floor, highest = 0, sum = 0, next = 0, last_active = 0, wake_end = 0;
    bool idle = true;
    enum {window = 16000, windows = 120};
    for (unsigned t = window; t <= windows * window; t += window) {
        // Both periods place each 500 us pulse entirely within one sample.
        const bool active = next < t;
        if (active) next += period_us;
        unsigned want = lq_gpu_level_next(&load, kMHz, kTop, floor, cur, active ? 500000 : 0, window * 1000);
        if (!active && t - last_active >= 80000) {
            want = floor;
            idle = true;
        }
        if (active) {
            last_active = t;
            check(idle, "each pulse follows idle");
            idle = false;
            wake_end = t + 50000;
        }
        if (t < wake_end) {
            const unsigned least = lq_gpu_level_for(kMHz, kTop, LQ_GPU_WAKE_MHZ);
            if (want < least) want = least;
        }
        cur = want;
        if (cur > highest) highest = cur;
        sum += kMHz[cur];
    }
    check(highest == 7, "light wakes reach 580 MHz and never exceed it");
    check(sum / windows < 600, "light wakes keep the mean below 600 MHz");
    printf("floor %u, period %u us: peak %u MHz, mean %u MHz\n", floor, period_us, kMHz[highest], sum / windows);

    // Keep the history, rest for 96 ms, then saturate three consecutive windows.
    for (unsigned i = 0; i < 6; ++i)
        cur = lq_gpu_level_next(&load, kMHz, kTop, floor, cur, 0, window * 1000);
    cur = floor;
    for (unsigned i = 0; i < LQ_GPU_SPAN; ++i) {
        cur = lq_gpu_level_next(&load, kMHz, kTop, floor, cur, window * 1000, window * 1000);
        if (cur < 7) cur = 7;
    }
    check(cur == kTop, "heavy work after idle reaches 900 MHz within the wake window");
}
int main(void) {
    for (uint64_t window = 16000; window <= 18000; window += 500) {
        // The desktop of 2026-12-26: 43 frames a second of 8.1 ms at 900 MHz (35 % busy there).
        struct run r = play(kTop, 8100, 23200, 20, window);
        check(r.highest < kTop && r.mean >= 515 && r.mean <= 765, "the desktop's frames leave the top level");
        check(r.busy < 65, "and the GPU still rests between them");
        check(play(kFloor, 8100, 23200, 20, window).highest <= 10, "also when it starts from the floor");
        // A video in the settings page on 2026-12-26: 57 frames a second of 10 ms (57 % busy at 900 MHz).
        r = play(kTop, 10000, 17500, 20, window);
        check(r.mean >= 765 && r.mean <= 862 && r.busy < 70, "a video leaves the top level too");
        // Lighter: 30 frames a second of 3 ms.
        r = play(kTop, 3000, 33300, 20, window);
        check(r.level == kFloor && r.mean == kMHz[kFloor], "a light desktop comes down to the floor");
        // Nothing to do.
        r = play(kTop, 0, 1000, 4, window);
        check(r.level == kFloor && !r.changes, "an idle GPU comes down to the floor and stays there");
        // More than it can do: the top, soon, and it stays there.
        r = play(kFloor, 30000, 25000, 10, window);
        check(r.level == kTop && r.mean == 900 && !r.changes, "a full load keeps the top level");
        check(r.top_after_us <= 5 * window, "and has it within five windows");
        // 60 frames a second of 12 ms at 900 MHz: only the top is fast enough.
        r = play(kFloor, 12000, 16667, 10, window);
        check(r.mean >= 860, "a game that needs the clock gets it");
    }
    check(lq_gpu_level_for(kMHz, kTop, LQ_GPU_INPUT_MHZ) == 9, "input asks for 710 MHz");
    check(lq_gpu_level_for(kMHz, kTop, LQ_GPU_WAKE_MHZ) == 7, "wake asks for 580 MHz");
    check_wake(kFloor, 96000);
    check_wake(kFloor, 100000);
    check_wake(1, 96000);
    check_wake(1, 100000);
    printf("PASS: %u GPU level checks\n", checks);
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix='liuqin-gpu-levels-') as directory:
    source, binary = Path(directory, 'main.c'), Path(directory, 'main.exe' if os.name == 'nt' else 'main')
    source.write_text(MAIN)
    cc = os.environ.get('CC', 'gcc' if os.name == 'nt' else 'cc')
    flags = [] if os.name == 'nt' else ['-fsanitize=address,undefined']
    env = os.environ.copy()
    if os.name == 'nt' and (compiler := shutil.which(cc)):
        env['PATH'] = str(Path(compiler).parent) + os.pathsep + env['PATH']
    subprocess.run([cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-O1', *flags,
                    '-I', str(ROOT / 'drivers/LiuqinAdreno'), str(source), '-o', str(binary)], check=True, env=env)
    subprocess.run([str(binary)], check=True, env={**env, 'ASAN_OPTIONS': 'detect_leaks=0'})
