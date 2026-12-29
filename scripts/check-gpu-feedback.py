#!/usr/bin/env python3
"""Compile the Liuqin submit case and CPUFreq sampling code without IOKit."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'drivers/LiuqinGpu/core'
cpu = (ROOT / 'package/CpuFreqProbe.cpp').read_text(encoding='utf-8')
client = (CORE / 'GpuUserClient.cpp').read_text(encoding='utf-8')

for path in ('package/CpuFreqProbe.cpp', 'package/BootDiagExport.c', 'package/BootLog.c',
             'scripts/build-liuqin-gop-display-27.py'):
    source = (ROOT / path).read_text(encoding='utf-8')
    shapes = re.findall(r'uint32_t\s+native_adreno_method_stats\s*([^;=]*?)\s*(?:__attribute__|;|=)', source)
    if not shapes or any(re.sub(r'\s', '', shape) != '[22][4]' for shape in shapes):
        raise SystemExit(f'{path}: expected native_adreno_method_stats[22][4], found {shapes}')

display27 = (ROOT / 'scripts/build-liuqin-gop-display-27.py').read_text(encoding='utf-8')
if 'weak, visibility("hidden"))) volatile uint32_t native_liuqin_gpu_submits = 0;' not in display27:
    raise SystemExit('build-liuqin-gop-display-27.py: missing weak default for native_liuqin_gpu_submits')


def section(source, start, end):
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


# Pointer-backed lvalues simulate absent weak imports on MinGW as well.
test = r"""
#include "gpu_abi.h"
#include <cassert>
#include <cstring>
using IOReturn = int;
constexpr int kIOReturnSuccess = 0;
""" + section(client, 'volatile uint32_t native_liuqin_gpu_submits =', '\n') + r"""
unsigned notes = 0;
void (*sheng_sched_note_gpu_client_thread)() = [] { ++notes; };
struct Connection { bool render_server; };
struct Device {
    int result;
    int submit(Connection *, const void *, unsigned, uint64_t *value) {
        *value = 42;
        return result;
    }
};
int send(uint16_t ibs, bool compositor, int result = 0) {
    Device device{result};
    auto *gDevice = &device;
    Connection connection{compositor};
    auto *connection_ = &connection;
    GpuSubmit headerIn{1, ibs, 0, 0, 0};
    unsigned char bytes[1 + sizeof(GpuSubmit) + sizeof(GpuIb)]{};
    void *in = bytes + 1;  // No alignment guarantee for structureInput.
    memcpy(in, &headerIn, sizeof headerIn);
    unsigned in_bytes = sizeof headerIn + ibs * sizeof(GpuIb);
    GpuSubmitted output{};
    void *out = &output;
""" + section(client, 'const auto request=[in]', 'switch(method)') + """
    switch(GpuMethodSubmit) {
""" + section(client, 'case GpuMethodSubmit:', 'case GpuMethodWait:') + r"""
    default: return -1;
    }
}

volatile uint32_t stats[22][4]{};
auto *m2v = &stats;
auto *turnip = &native_liuqin_gpu_submits;
#define native_adreno_method_stats (*m2v)
#define native_liuqin_gpu_submits (*turnip)
""" + section(cpu, 'uint32_t gpuSubmits()', 'void governorThread') + r"""
void windows(volatile uint32_t &counter) {
    uint32_t native_cpufreq_frame[2]{};
    const bool screenOff = false, sleeping = false;
    uint64_t frameAbs = 10, frameEnd = 0;
""" + section(cpu, 'uint32_t submits =', '\n') + """
    auto sample = [&](uint64_t t) {
""" + section(cpu, 'if (!screenOff && !sleeping && frameAbs', 'if (framing)') + r"""
        return framing;
    };
    assert(!sample(1));
    counter = counter + 2;
    assert(!sample(2)); // multiple submits in one window count once
    assert(!sample(3) && !sample(4));
    counter = counter + 1;
    assert(sample(5) && frameEnd == 15);
    assert(!sample(15));
}
#undef native_liuqin_gpu_submits
int main() {
    assert(send(1, false) == 0 && native_liuqin_gpu_submits == 1 && notes == 1);
    assert(send(1, true) == 0 && native_liuqin_gpu_submits == 2 && notes == 1);
    assert(send(0, false) == 0 && native_liuqin_gpu_submits == 2 && notes == 1);
    assert(send(1, false, 7) == 7 && native_liuqin_gpu_submits == 2 && notes == 1);
    sheng_sched_note_gpu_client_thread = nullptr;
    assert(send(1, false) == 0 && native_liuqin_gpu_submits == 3 && notes == 1);
    m2v = nullptr;
    windows(native_liuqin_gpu_submits);
    turnip = nullptr;
    assert(gpuSubmits() == 0);
    m2v = &stats;
    windows(stats[5][0]);
    windows(stats[19][0]);
    windows(stats[21][0]);
    turnip = &native_liuqin_gpu_submits;
    assert(gpuSubmits() == native_liuqin_gpu_submits + stats[5][0] + stats[19][0] + stats[21][0]);
}
"""

compiler = shutil.which(os.environ.get('CXX', 'g++' if os.name == 'nt' else 'c++'))
if not compiler:
    raise SystemExit('Set CXX to a C++20 compiler')
env = os.environ.copy()
if os.name == 'nt':
    env['PATH'] = str(Path(compiler).parent) + os.pathsep + env['PATH']
with tempfile.TemporaryDirectory(prefix='liuqin-feedback-') as directory:
    program = Path(directory) / 'feedback.exe'
    subprocess.run([compiler, '-std=c++20', '-Wall', '-Wextra', '-Werror', '-I', str(CORE),
                    '-x', 'c++', '-', '-o', str(program)], input=test, text=True, check=True, env=env)
    subprocess.run([program], check=True, env=env, timeout=30)
print('GPU feedback: declarations, submit filtering and frame floor passed')
