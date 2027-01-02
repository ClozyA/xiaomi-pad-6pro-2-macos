#!/usr/bin/env python3
"""Check HAL latency and safety offset on both scopes before and after control page setup."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = r"""
#include "ShengAudioPlugIn.c"
#include <assert.h>
#include <stdio.h>
static UInt32 property(AudioObjectPropertySelector selector, AudioObjectPropertyScope scope) {
    const AudioObjectPropertyAddress a = {selector, scope, kAudioObjectPropertyElementMain};
    UInt32 v = 0xdeadbeef, size = 0;
    assert(!GetPropertyData(NULL, kDevice, 0, &a, 0, NULL, sizeof v, &size, &v) && size == sizeof v);
    return v;
}
static void checkTiming(UInt32 safety) {
    const AudioObjectPropertyScope scopes[] = {kAudioObjectPropertyScopeInput, kAudioObjectPropertyScopeOutput};
    for (unsigned i = 0; i < 2; ++i) {
        assert(property(kAudioDevicePropertyLatency, scopes[i]) == 0);
        assert(property(kAudioDevicePropertySafetyOffset, scopes[i]) == safety);
    }
}
int main(void) {
    ShengAudioControl control = {0};
    assert(kRate == 48000 && SHENG_AUDIO_PERIOD_FRAMES == 480);
    checkTiming(4 * SHENG_AUDIO_PERIOD_FRAMES);
    control.lead_frames = 14400;
    gControl = &control;
    checkTiming(15360);
    control.lead_frames = 0;
    checkTiming(2 * SHENG_AUDIO_PERIOD_FRAMES);
    gControl = NULL;
    checkTiming(4 * SHENG_AUDIO_PERIOD_FRAMES);
    puts("audio latency: PASS (input and output, latency 0, safety offset lead + 2 periods)");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as folder:
    source, binary = Path(folder, 'main.c'), Path(folder, 't')
    source.write_text(MAIN)
    subprocess.run(['xcrun', 'clang', '-Wall', '-Wextra', '-Werror', '-Wno-newline-eof', '-I', str(ROOT / 'hal'), '-I', str(ROOT / 'package'),
                    '-framework', 'CoreFoundation', '-framework', 'IOKit', '-framework', 'CoreAudio', str(source), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
