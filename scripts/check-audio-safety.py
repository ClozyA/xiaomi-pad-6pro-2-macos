#!/usr/bin/env python3
"""Exercise the board's boot-argument conversion and CS35L41 programs without IOKit."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "package"
PRELUDE = r"""
#include <assert.h>
#include <limits.h>
#include <string.h>
#include "LiuqinCs35l41.h"
#include "ShengAudioVolume.h"

static bool present;
static uint64_t argument;
static bool PE_parse_boot_argn(const char *name, void *out, int size) {
    assert(!strcmp(name, "audio-vol-att") && size == sizeof argument);
    if (present) memcpy(out, &argument, sizeof argument);
    return present;
}
"""
MAIN = r"""
static Cs35Step steps[CS35_MAX_STEPS];
static void update(unsigned count, unsigned reg, unsigned mask, unsigned value) {
    assert(count && count <= CS35_MAX_STEPS);
    unsigned found = 0;
    for (unsigned i = 0; i < count; ++i) {
        const Cs35Step &s = steps[i];
        if (s.op == Cs35Update && s.reg == reg && s.mask == mask) {
            assert(s.value == value);
            ++found;
        }
    }
    assert(found == 1);
}

static void program(unsigned gain, int volume, int expected) {
    const unsigned slot = gain & 1;
    unsigned n = cs35_init_program(steps, slot, gain, volume);
    assert(steps[0].op == Cs35Read && steps[0].reg == CS35_DEVID);
    update(n, CS35_SP_FRAME_RX_SLOT, 0x3f, slot);
    update(n, CS35_AMP_GAIN_CTRL, 0x3e0, (gain > 20 ? 20 : gain) << 5);
    update(n, CS35_AMP_DIG_VOL_CTRL, 0x3ff8, (expected == 0 ? 0u : 2048u + expected) << 3);
}

int main() {
    assert(CS35_GAIN_DEFAULT == 15 && amplifierVolume() == -16);
    present = true;
    const uint64_t cases[] = {0, 1, 16, 815, 816, 817, INT_MAX, 0x80000000ULL,
                              UINT32_MAX, 0x100000000ULL, UINT64_MAX};
    for (uint64_t a : cases) {
        argument = a;
        int expected = a > 816 ? -816 : -int(a);
        assert(amplifierVolume() == expected);
        for (unsigned g = 0; g <= 21; ++g) program(g, amplifierVolume(), expected);
        program(UINT_MAX, amplifierVolume(), expected);
    }
    program(15, INT_MIN, -816);
    program(15, INT_MAX, 0);
    update(cs35_power_up_program(steps), CS35_PWR_CTRL1, 1, 1);
    update(cs35_power_down_program(steps), CS35_PWR_CTRL1, 1, 0);
    assert(cs35_status_program(steps) == 4);
    assert(steps[0].op == Cs35Read && steps[0].reg == CS35_IRQ1_STATUS1);
    assert(steps[1].op == Cs35Read && steps[1].reg == CS35_IRQ1_STATUS3);
    const float muted[] = {NAN, INFINITY, -INFINITY, -1, -0.0f, 0};
    for (float v : muted) {
        assert(sheng_volume_scalar(v) == 0 && sheng_volume_gain(v) == 0);
        assert(sheng_volume_milli(v) == 0 && sheng_volume_to_db(v) == -72);
        assert(sheng_volume_to_scalar(sheng_volume_to_db(v)) == 0);
    }
    assert(sheng_volume_gain(1) == 1 && sheng_volume_gain(2) == 1);
    assert(sheng_volume_to_db(1.0f/16) == -40 && sheng_volume_to_db(0.5f) == -13);
}
"""

# Compile the production reader with only the kernel boot-argument API stubbed.
probe = (PACKAGE / "AudioProbe.cpp").read_text(encoding="utf-8")
start = probe.index("static int amplifierVolume() {")
reader = probe[start:probe.index("\n}", start) + 2]
if "gAudio.ampVolume = amplifierVolume();" not in probe or "cs35_slot(amp), gAudio.ampGain, gAudio.ampVolume)" not in probe:
    raise SystemExit("AudioProbe must pass the validated volume to cs35_init_program")
cc = os.environ.get("CC") or "gcc"
cxx = os.environ.get("CXX") or "g++"
if os.name == "nt":
    for compiler in (cc, cxx):
        os.environ["PATH"] = str(Path(shutil.which(compiler) or compiler).parent) + os.pathsep + os.environ["PATH"]
with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / "test.cpp"
    source.write_text(PRELUDE + reader + MAIN, encoding="utf-8")
    obj = Path(folder) / "amp.o"
    exe = Path(folder) / ("test.exe" if os.name == "nt" else "test")
    flags = ["-Wall", "-Wextra", "-Werror", "-I", PACKAGE, "-I", ROOT / "hal"]
    subprocess.run([cc, "-std=c11", *flags, "-c",
                    PACKAGE / "LiuqinCs35l41.c", "-o", obj], check=True)
    subprocess.run([cxx, "-std=c++17", *flags, source, obj, "-o", exe, "-lm"], check=True)
    subprocess.run([exe], check=True)
print("audio safety: PASS")
