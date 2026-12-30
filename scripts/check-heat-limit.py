#!/usr/bin/env python3
"""Host checks of package/HeatLimit.h: what the limit does to a processor that heats up as the tablet's did on 2026-12-26."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = r"""
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "HeatLimit.h"
#include "ThermalProbe.h"
static unsigned checks;
static void check(bool ok, const char *what) {++checks; if (!ok) {fprintf(stderr, "FAIL: %s\n", what); exit(1);}}
// Cores 4 to 6 as a list of their size; the GPU's levels by number, the first unused (PongAdrenoPowerLevels).
static const uint32_t kCpu[] = {633600, 768000, 883200, 998400, 1113600, 1228800, 1344000, 1478400, 1593600, 1728000, 1843200, 1958400,
                                2073600, 2169600, 2284800, 2400000, 2515200, 2630400, 2745600};
enum {kTop = sizeof(kCpu) / sizeof(kCpu[0]) - 1};
static const uint32_t kGpu[14] = {0, 220, 285, 324, 364, 439, 515, 580, 645, 710, 765, 815, 862, 900};

// Two bodies: the core, which follows its power within about a second, on the tablet, which takes minutes. HOT is what the core comes to
// at the highest frequency; the power goes with the frequency and the square of the voltage, 0.6 at the lowest to 1 at the highest.
struct run {double end, highest, mean_pm; uint32_t least; unsigned changes;};
static struct run play(struct heat_limit *s, double start, double hot, double load, unsigned seconds) {
    const double room = 30;
    double body = room + (start - room) * 0.6, core = start, sum = 0;
    struct run r = {0, 0, 0, HEAT_FULL, 0};
    const unsigned looks = seconds * 1000 / HEAT_PERIOD_MS;
    for (unsigned i = 0; i < looks; ++i) {
        const uint32_t before = s->pm;
        heat_limit_next(s, HEAT_CPU_MC, (int32_t)(core * 1000));
        const double f = kCpu[heat_limit_top(kCpu, 0, kTop, s->pm)] / (double)kCpu[kTop], v = 0.5 + 0.5 * f;
        const double power = load * f * v * v, dt = HEAT_PERIOD_MS / 1000.0;
        core += (body + (hot - room) * 0.4 * power - core) * (1 - exp(-dt / 1.0));
        body += (room + (hot - room) * 0.6 * power - body) * (1 - exp(-dt / 90.0));
        if (core > r.highest) r.highest = core;
        if (i >= looks / 2) {
            sum += s->pm;
            r.changes += s->pm != before;
            if (s->pm < r.least) r.least = s->pm;
            if (core > r.end) r.end = core;   // the highest of the second half
        }
    }
    r.mean_pm = sum / (looks - looks / 2);
    return r;
}

int main(void) {
    // Cross each group's cool, boundary, hot and missing readings with both flags.
    const int32_t readings[] = {64999, 65000, 90000, INT32_MIN};
    for (unsigned pattern = 0; pattern < 256; ++pattern) {
        int32_t mc[4];
        for (unsigned i = 0; i < 4; ++i) mc[i] = readings[(pattern >> (2 * i)) & 3u];
        for (unsigned off = 0; off < 2; ++off)
            for (unsigned limited = 0; limited < 2; ++limited)
                check(heat_limit_period_ms(off, limited, mc) == (off && !limited && pattern == 0 ? 1000u : 250u),
                      "screen, thermal cap and four sensor groups select the sampling period");
    }
    struct heat_limit s = {HEAT_FULL, 0};
    struct run r = play(&s, 95, 95, 1, 600);
    printf("95 degrees without a limit: %.1f at most later, %.0f per mille in the mean, %u at least, %.1f changes a minute\n", r.end,
           r.mean_pm, r.least, r.changes / 5.0);
    check(r.end <= 87 && r.mean_pm >= 700 && r.least >= HEAT_LEAST && r.changes <= 5 * 30, "held near 85 without falling to the least");
    r = play(&s, 60, 60, 0.3, 60);
    check(s.pm == HEAT_FULL, "everything again when it is cool");

    s = (struct heat_limit){HEAT_FULL, 0};
    r = play(&s, 45, 80, 1, 600);
    check(r.least == HEAT_FULL && r.highest < 85, "nothing below the limit");
    r = play(&s, 90, 130, 1, 600);
    printf("130 degrees without a limit: %.1f at most later, %u per mille at least\n", r.end, r.least);
    check(r.end < 95, "a load that would pass the alarm stays below it");

    // Look by look.
    s = (struct heat_limit){HEAT_FULL, 0};
    heat_limit_next(&s, 85000, 84999); check(s.pm == 1000, "below");
    heat_limit_next(&s, 85000, 85000); check(s.pm == 950, "at the limit one step");
    heat_limit_next(&s, 85000, 90000); check(s.pm == 800, "far above three");
    heat_limit_next(&s, 85000, INT32_MIN); check(s.pm == 800, "no reading changes nothing");
    for (unsigned i = 0; i < 100; ++i) heat_limit_next(&s, 85000, INT32_MIN);
    check(s.pm == 800, "and is not cool");
    for (unsigned i = 0; i < 100; ++i) heat_limit_next(&s, 85000, 82000);
    check(s.pm == 800, "between the two it stays");
    for (unsigned i = 0; i < 3; ++i) heat_limit_next(&s, 85000, 81999);
    heat_limit_next(&s, 85000, 82000);
    for (unsigned i = 0; i < 3; ++i) heat_limit_next(&s, 85000, 81999);
    check(s.pm == 800, "a warm look between starts the count again");
    heat_limit_next(&s, 85000, 81999); check(s.pm == 850, "one step up after four");
    for (unsigned i = 0; i < 100; ++i) heat_limit_next(&s, 85000, 95000);
    check(s.pm == HEAT_LEAST, "not below the least");
    heat_limit_next(&s, 85000, 105000); check(s.pm == 0, "the alarm");
    heat_limit_next(&s, 85000, 90000); check(s.pm == 0, "holds while it is hot");
    for (unsigned i = 0; i < 4; ++i) heat_limit_next(&s, 85000, 70000);
    check(s.pm == HEAT_LEAST, "and ends at the least");
    for (unsigned i = 0; i < 12 * 4; ++i) heat_limit_next(&s, 85000, 70000);
    check(s.pm == HEAT_FULL, "12 s from there to everything");

    check(heat_limit_top(kCpu, 0, kTop, 1000) == kTop && heat_limit_top(kCpu, 0, kTop, 0) == 0, "the ends of the list");
    check(kCpu[heat_limit_top(kCpu, 0, kTop, 800)] == 2169600, "the highest that keeps to it");
    check(heat_limit_top(kGpu, 1, 13, 1000) == 13 && heat_limit_top(kGpu, 1, 13, 0) == 1, "the GPU has no level 0");
    check(kGpu[heat_limit_top(kGpu, 1, 13, HEAT_LEAST)] == 324, "its least");
    check(heat_limit_top(kCpu, 0, 0, 0) == 0, "a list of one");

    // Whose temperature counts: the two groups of big cores share the hotter one's, the small cores and the GPU have their own.
    const int32_t mc[4] = {70000, 80000, 89000, 60000}, other[4] = {70000, 88000, INT32_MIN, 60000};
    check(heat_limit_by(0, mc) == 70000 && heat_limit_by(3, mc) == 60000, "their own");
    check(heat_limit_by(1, mc) == 89000 && heat_limit_by(2, mc) == 89000, "the neighbour's");
    check(heat_limit_by(1, other) == 88000 && heat_limit_by(2, other) == 88000, "the one that has a reading");
    for (unsigned hot = 1; hot <= 2; ++hot) {
        for (unsigned part = 1; part <= 2; ++part) {
            int32_t pair[4] = {70000, 70000, 70000, 60000};
            pair[hot] = 96000;
            s = (struct heat_limit){HEAT_FULL, 0};
            for (unsigned i = 0; i < 4; ++i) heat_limit_next(&s, HEAT_CPU_MC, heat_limit_by(part, pair));
            check(s.pm == 400, "96 C throttles both clusters");
            pair[hot] = INT32_MIN;
            for (unsigned i = 0; i < 100; ++i) {
                heat_limit_next(&s, HEAT_CPU_MC, heat_limit_by(part, pair));
                check(s.pm == 400 && s.cool == 0, "one cool reading cannot release either cluster");
            }
            pair[hot] = 70000;
            for (unsigned i = 0; i < 48; ++i) heat_limit_next(&s, HEAT_CPU_MC, heat_limit_by(part, pair));
            check(s.pm == 1000, "both cool again for 12 s");

            pair[hot] = INT32_MIN;
            pair[3 - hot] = INT32_MIN;
            check(heat_limit_by(part, pair) == INT32_MIN, "both missing");
            pair[3 - hot] = 84999;
            check(heat_limit_by(part, pair) == INT32_MIN, "one reading below threshold");
            pair[3 - hot] = 85000;
            check(heat_limit_by(part, pair) == 85000, "one reading at threshold");
            pair[3 - hot] = 88000;
            heat_limit_next(&s, HEAT_CPU_MC, heat_limit_by(part, pair));
            check(s.pm == 950, "one hot reading throttles both");
            pair[3 - hot] = 105000;
            heat_limit_next(&s, HEAT_CPU_MC, heat_limit_by(part, pair));
            check(s.pm == 0, "one alarm protects both");
        }
    }
    const uint32_t zeros[] = {0, 0, 0}, validZero[] = {THERMAL_STATUS_VALID | 0}, stable[] = {0x190, 0x190};
    int32_t picked = THERMAL_NONE;
    check(!thermal_pick(zeros, 3, &picked), "zero bus words are not readings");
    check(thermal_pick(validZero, 1, &picked) && picked == 0, "valid zero degrees");
    check(thermal_pick(stable, 2, &picked) && picked == 40000, "matching nonzero words without VALID");
    printf("PASS heat limit: %u checks\n", checks);
    return 0;
}
"""


def main():
    with tempfile.TemporaryDirectory() as work:
        windows = os.name == 'nt'
        for key, default, suffix, standard in (('CC', 'gcc' if windows else 'cc', 'c', 'c11'),
                                               ('CXX', 'g++' if windows else 'c++', 'cpp', 'c++17')):
            compiler = os.environ.get(key, default)
            env = os.environ.copy()
            if windows:
                compiler = shutil.which(compiler) or compiler
                env['PATH'] = str(Path(compiler).parent) + os.pathsep + env['PATH']
            source = Path(work, 'main.' + suffix)
            source.write_text(MAIN)
            exe = Path(work, suffix + ('.exe' if windows else ''))
            subprocess.run([compiler, '-std=' + standard, '-Wall', '-Wextra', '-Werror',
                            '-I', str(ROOT / 'package'), str(source), '-lm', '-o', str(exe)], check=True, env=env)
            subprocess.run([str(exe)], check=True, env=env)


if __name__ == '__main__':
    main()
