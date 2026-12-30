#!/usr/bin/env python3
"""Host checks of hal/ShengAudioVolume.h: the output volume over macOS's volume steps."""
import os
import subprocess
from host_flags import ASAN
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = r"""
#include <stdio.h>
#include <stdlib.h>
#include "ShengAudioVolume.h"
static unsigned checks;
static void check(int ok, const char *what) {++checks; if (!ok) {fprintf(stderr, "FAIL: %s\n", what); exit(1);}}
int main(void) {
    check(sheng_volume_to_db(0) == SHENG_VOLUME_MIN_DB && sheng_volume_to_scalar(SHENG_VOLUME_MIN_DB) == 0, "the bottom");
    check(sheng_volume_to_db(1) == 0 && sheng_volume_to_db(2) == 0 && sheng_volume_to_scalar(3) == 1, "never above the samples as they are");
    const float invalid[] = {NAN, INFINITY, -INFINITY};
    for (unsigned i = 0; i < 3; ++i) {
        float v = invalid[i];
        check(sheng_volume_scalar(v) == 0 && sheng_volume_milli(v) == 0, "invalid scalar");
        check(sheng_volume_to_db(v) == SHENG_VOLUME_MIN_DB && sheng_volume_to_scalar(v) == 0, "invalid conversion");
        check(sheng_volume_gain(v) == 0, "invalid gain");
    }
    check(sheng_volume_gain(-1) == 0 && sheng_volume_gain(-0.0f) == 0 && sheng_volume_gain(0) == 0, "exact mute");
    check(sheng_volume_gain(nextafterf(0, 1)) > 0, "positive scalar above mute");
    check(sheng_volume_gain(nextafterf(1, 0)) <= 1 && sheng_volume_gain(nextafterf(1, 2)) == 1, "unity boundary");
    check(sheng_volume_milli(2) == 1000 && sheng_volume_milli(-1) == 0, "diagnostic limits");
    float last = SHENG_VOLUME_MIN_DB - 1;
    for (int i = 0; i <= 16000; ++i) {
        const float v = (float)i / 16000, db = sheng_volume_to_db(v);
        check(db > last && db <= 0, "louder with every step");
        check(fabsf(sheng_volume_to_scalar(db) - v) < 1e-4f, "there and back");
        last = db;
    }
    // The ninth start: the first step of the curve before, -36 * (15/16)^2 dB, was as loud as a MacBook Air's third.
    check(fabsf(sheng_volume_to_db(3.0f / 16) - -36.0f * 225 / 256) < 1.5f, "the third step is as loud as the first one was");
    check(sheng_volume_to_db(1.0f / 16) <= -40, "the first step is quiet");
    printf("audio volume: PASS (%u checks)\n", checks);
    return 0;
}
"""
with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / 'main.c'
    source.write_text(MAIN)
    subprocess.run([os.environ.get('CC') or 'cc', '-std=c11', '-Wall', '-Wextra', '-Werror', *ASAN, '-I',
                    str(ROOT / 'hal'), str(source), '-o', folder + '/t', '-lm'], check=True)
    subprocess.run([folder + '/t'], check=True)
