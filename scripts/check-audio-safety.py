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
AMP_STUBS = r"""
struct Control { unsigned state; } ctl;
struct {
    Cs35Protection amps;
    unsigned ampGain;
    int ampVolume;
    bool inhibited, monitoring, running;
    void *ampLock;
    Control *ctl;
} gAudio;
static unsigned native_audio_stats[16], native_audio_amps[4][4];
static unsigned initFail, upFail, statusFail, severe, downFail, up, down, scans, stops;
enum { AR_OP_GRAPH_STOP = 9, ShengAudioOutputRunning = 1 };
static void graphs(int op) { assert(op == AR_OP_GRAPH_STOP && !gAudio.running); ++stops; }
static void IOLockLock(void *) {}
static void IOLockUnlock(void *) {}
static void IOLog(const char *, ...) {}
using wait_result_t = int;
enum { THREAD_UNINT = 0 };
static int current_thread() { return 0; }
static void thread_set_thread_name(int, const char *) {}
// End one worker iteration at its sleep boundary.
static void IOLockSleep(void *, bool *, int) { throw 0; }
static void IOSleep(int ms) { throw ms; }
static bool runProgram(unsigned amp, const Cs35Step *program, unsigned n, Cs35Run &run) {
    cs35_run_start(&run, program, n);
    unsigned bit = 1u << amp;
    switch (program[0].reg) {
    case CS35_DEVID:
        run.reads[0] = CS35_CHIP_ID;
        return !(initFail & bit);
    case CS35_SP_ENABLES:
        up |= bit;
        return !(upFail & bit);
    case CS35_IRQ1_STATUS1:
        ++scans;
        if (statusFail & bit) return false;
        run.read_count = 2;
        run.reads[0] = severe & bit ? CS35_EINT1_ERRORS & 0x40u : 0;
        run.reads[1] = CS35_EINT2_PLL_LOCK;
        return true;
    case CS35_PWR_CTRL1:
        down |= bit;
        return !(downFail & bit);
    default: assert(false); return false;
    }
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

static void resetAmps() {
    gAudio = {};
    gAudio.ctl = &ctl;
    ctl.state = ShengAudioOutputRunning;
    initFail = upFail = statusFail = severe = downFail = up = down = scans = stops = 0;
}

static void monitorStep(int expectedDelay) {
    try { monitorAmps(nullptr, 0); assert(false); }
    catch (int delay) { assert(delay == expectedDelay); }
}

static void protection() {
    resetAmps();
    initFail = 2;
    assert(setupAmps() && gAudio.amps.presentMask == 13);
    assert(powerUpAmps() && up == 13 && gAudio.amps.poweredMask == 13);
    gAudio.running = gAudio.monitoring = true;
    monitorStep(250);
    assert(scans == 3 && !stopOnAmpFault() && !down);
    stopOutput();
    assert(down == 13 && !gAudio.monitoring && !gAudio.amps.poweredMask);
    monitorStep(0);
    assert(scans == 3);

    resetAmps();
    upFail = 4;
    assert(setupAmps() && !powerUpAmps());
    assert(up == 7 && down == 7 && !gAudio.amps.poweredMask);
    assert(gAudio.amps.unknownMask == 4 && !gAudio.amps.faultMask && !powerUpAmps());

    for (unsigned mode = 0; mode < 3; ++mode) {
        resetAmps();
        assert(setupAmps() && powerUpAmps());
        gAudio.running = gAudio.monitoring = true;
        monitorStep(250);
        assert(scans == 4 && !outputInhibited());
        if (!mode) statusFail = 8;
        else severe = 2;
        if (mode == 2) downFail = 4;
        monitorStep(250);
        assert(scans == 8 && outputInhibited() && !gAudio.monitoring);
        assert(gAudio.amps.faultMask == severe && gAudio.amps.faultCount == (mode != 0));
        assert(gAudio.amps.unknownMask == (statusFail | downFail));
        assert(down == 15 && gAudio.amps.poweredMask == downFail);
        assert(stopOnAmpFault() && !gAudio.running && !ctl.state && stops == 1);
        up = 0;
        assert(!powerUpAmps() && !up);
    }
}

int main() {
    protection();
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
    assert(!(steps[2].value & CS35_EINT1_ERRORS));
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

# Exercise the production boot reader, amp programs and stop path with host I/O stubs.
probe = (PACKAGE / "AudioProbe.cpp").read_text(encoding="utf-8")
start = probe.index("static int amplifierVolume() {")
reader = probe[start:probe.index("\n}", start) + 2]
if "gAudio.ampVolume = amplifierVolume();" not in probe or "cs35_slot(amp), gAudio.ampGain, gAudio.ampVolume)" not in probe:
    raise SystemExit("AudioProbe must pass the validated volume to cs35_init_program")
amps = probe[probe.index("bool setupAmps()"):probe.index("bool waitUp(")]
stop = probe[probe.index("void stopOutput()"):probe.index('extern "C" {extern volatile int32_t native_mic_capture')]
handle = probe[probe.index("void handle(const ArAnswer &a) {"):probe.index("void noteVolume()")]
assert "readAmpStatus(" not in handle and "pollAmps(" not in handle
assert "if (outputInhibited()) return false;" in probe[probe.index("bool submit("):probe.index("bool graphs(")]
assert "stopOnAmpFault()" in probe[probe.index("void serve("):probe.index("void playTone(")]
cc = os.environ.get("CC") or "gcc"
cxx = os.environ.get("CXX") or "g++"
if os.name == "nt":
    for compiler in (cc, cxx):
        os.environ["PATH"] = str(Path(shutil.which(compiler) or compiler).parent) + os.pathsep + os.environ["PATH"]
with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / "test.cpp"
    source.write_text(PRELUDE + reader + AMP_STUBS + amps + stop + MAIN, encoding="utf-8")
    obj = Path(folder) / "amp.o"
    exe = Path(folder) / ("test.exe" if os.name == "nt" else "test")
    flags = ["-Wall", "-Wextra", "-Werror", "-I", PACKAGE, "-I", ROOT / "hal"]
    subprocess.run([cc, "-std=c11", *flags, "-c",
                    PACKAGE / "LiuqinCs35l41.c", "-o", obj], check=True)
    subprocess.run([cxx, "-std=c++17", *flags, source, obj, "-o", exe, "-lm"], check=True)
    subprocess.run([exe], check=True)
print("audio safety: PASS")
