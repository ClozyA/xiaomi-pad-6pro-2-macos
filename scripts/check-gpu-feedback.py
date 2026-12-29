#!/usr/bin/env python3
"""Exercise submission feedback, residency lookup and screen rotation without IOKit or Vulkan."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'drivers/LiuqinGpu/core'
cpu = (ROOT / 'package/CpuFreqProbe.cpp').read_text(encoding='utf-8')
residency = (CORE / 'GpuResidency.cpp').read_text(encoding='utf-8')
device = (CORE / 'GpuDevice.h').read_text(encoding='utf-8')
backend = ROOT / 'userland/metal/backend'
screen = (backend / 'screen.cc').read_text(encoding='utf-8')
frame_import = residency[residency.index('IOReturn GpuDevice::importFrame('):residency.index('IOReturn GpuDevice::importScreen(')]
assert frame_import.index('services.frame(sequence)') < frame_import.index('if(!memory)return') < frame_import.index('lookupLocked(nullptr,memory)')
assert 'if(gone || cold)forgetLocked(gone?gone:cold);' in residency
recovery = (CORE / 'GpuDevice.cpp').read_text(encoding='utf-8')
assert recovery.index('GpuDevice::rewind(') < recovery.index('recent_={};') < recovery.index('scheduler_.rewind(')
assert 'recent_={};' in recovery[recovery.index('void GpuDevice::lose()'):]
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
unsigned notes = 0, activity = 0;
void (*sheng_cpufreq_activity_wake)() = [] { assert(native_liuqin_gpu_submits == ++activity); };
uint32_t first_info_, first_work_, opens, draws;
void liuqin_cpu_launch() { ++opens; }
void liuqin_gpu_launch() { ++draws; }
void (*sheng_sched_note_gpu_client_thread)() = [] { ++notes; };
struct Connection { bool render_server; };
struct Page { uint64_t getAddress() { return 123; } };
struct Device {
    int result;
    void info(Connection *, GpuInfo *out) { *out = {}; }
    int submit(Connection *, const void *, unsigned, uint64_t *value) {
        *value = 42;
        return result;
    }
};
void connect(bool render_server_) {
    Device device{};
    Connection connection{render_server_};
    Page page;
    auto *gDevice = &device;
    auto *connection_ = &connection;
    auto *page_ = &page;
    auto reply = [](const GpuInfo &info) { assert(info.page == 123); };
    switch(GpuMethodInfo) {
""" + section(client, 'case GpuMethodInfo:', 'case GpuMethodBoCreate:') + r"""
    default: assert(false);
    }
}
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
// Compile the lookup and rotation path with stand-ins for IOKit and Vulkan.
struct IOMemoryDescriptor {};
enum class GpuSurfacePages { Wired, Leaving };
struct GpuSurface {
    void *surface;
    struct Memory {
        IOMemoryDescriptor *key;
        unsigned offset;
        auto descriptor() { return key; }
        unsigned first() { return offset; }
    } memory;
    unsigned into;
    GpuSurface *next;
    GpuSurfacePages pages = GpuSurfacePages::Wired;
};
struct GpuDevice {
    GpuSurface *surfaces_;
""" + section(device, '    struct SurfaceLookup', '    GpuSurface *asked_') + r"""
};
""" + section(residency, 'GpuSurface *GpuDevice::lookupLocked', 'IOReturn GpuDevice::importSurface') + r"""
void lookup() {
    GpuDevice d{};
    IOMemoryDescriptor keys[4];
    GpuSurface nodes[4]{};
    for (int i = 0; i < 4; ++i) {
        nodes[i] = {&nodes[i], {&keys[i], 0}, 0, d.surfaces_};
        d.surfaces_ = &nodes[i];
        assert(d.lookupLocked(&nodes[i], nullptr) == &nodes[i]);
        assert(d.lookupLocked(nullptr, &keys[i]) == &nodes[i]);
    }
    assert(d.recent_.frames[2] == &nodes[1]);
    assert(d.lookupLocked(nullptr, &keys[1]) == &nodes[1] && d.recent_.frames[0] == &nodes[1]);
    d.forgetLocked(&nodes[1]);
    nodes[1].pages = GpuSurfacePages::Leaving;
    assert(d.lookupLocked(nullptr, &keys[1]) == &nodes[1]);
    for (auto *s : d.recent_.frames) assert(s != &nodes[1]);
    for (auto *s : d.recent_.objects) assert(s != &nodes[1]);
    nodes[1].into = 4;
    assert(!d.lookupLocked(nullptr, &keys[1]));
    nodes[1].into = 0;
    nodes[1].memory.offset = 1;
    assert(!d.lookupLocked(nullptr, &keys[1]));
    nodes[2].next = &nodes[0];
    assert(!d.lookupLocked(&nodes[1], nullptr));
}

#include <span>
#include "screen_rows.h"
namespace adreno {
using VkCommandBuffer = int;
constexpr int VK_NULL_HANDLE = 0, VK_COMMAND_BUFFER_LEVEL_PRIMARY = 1, VK_SUCCESS = 0, KERN_SUCCESS = 0;
enum class Conversion { Turn };
struct Queue {};
struct Allocation { uint64_t address, bytes, memory; void *contents; };
struct SurfaceUse { uint64_t memory; bool written; };
unsigned recordings, releases, waits, imports, recycled;
bool pending, fault;
ScreenRows rows;
int begin(Device *, int, void *, bool reusable) { assert(reusable); return ++recordings; }
void convert(Device *, int, Conversion, uint64_t record, unsigned x, unsigned y) {
    assert(record == 42 && x == 450 && y == 720);
}
int vkEndCommandBuffer(int) { return VK_SUCCESS; }
void recycle(Device *, int) { assert(!pending); ++recycled; }
int importFrame(Device *, uint64_t seq, Allocation *p) {
    assert(!pending);
    ++imports;
    *p = {seq, 64000000, seq, nullptr};
    return seq ? 0 : -1;
}
uint64_t submit(Device *, Queue *, std::span<const int> cmds, std::span<const SurfaceUse> uses, int, int) {
    assert(!pending && cmds.size() == 1 && uses.size() == 1 && uses[0].memory == rows.frame);
    pending = true;
    return 1;
}
bool wait(Device *, Queue *, uint64_t, uint64_t deadline) {
    assert(pending && deadline == UINT64_MAX);
    pending = false;
    ++waits;
    return true;
}
uint64_t newestFault(Queue *) { return fault; }
void free(Device *, Allocation) { assert(!pending); ++releases; }
""" + section(screen, 'struct Screen {', 'bool makeScreen') + section(screen, 'bool fits(', '}  // namespace') + r"""
void present() {
    Screen s{};
    s.shape = {1800, 2880, 7200, 0};
    s.record = {42, sizeof(rows), 0, &rows};
    assert(show(s, {1, 2880, 1800, 11520, GpuFrameBgra}) && rows.frame == 1 && !rows.half);
    assert(!show(s, {0, 2880, 1800, 11520, GpuFrameBgra}));
    assert(show(s, {2, 2880, 1800, 23040, GpuFrameHalfLinear}) && rows.frame == 2 && rows.linear);
    assert(recordings == 1 && imports == 3 && waits == 2 && releases == 2 && !recycled);
    fault = true;
    assert(!show(s, {3, 2880, 1800, 11520, GpuFrameBgra}) && recycled == 1 && !s.turn);
    fault = false;
    assert(show(s, {4, 2880, 1800, 11520, GpuFrameBgra}) && recordings == 2);
    assert(waits == 4 && releases == 4);
}
}

int main() {
    lookup();
    adreno::present();
    connect(true);
    assert(!opens && !first_info_);
    connect(false);
    connect(false);
    assert(opens == 1);
    assert(send(1, true) == 0 && !draws && !first_work_);
    assert(send(0, false) == 0 && !draws && !first_work_);
    assert(send(1, false, 7) == 7 && !draws && !first_work_);
    assert(activity == 1);
    activity = 0;
    native_liuqin_gpu_submits = 0;
    assert(send(1, false) == 0 && native_liuqin_gpu_submits == 1 && notes == 1);
    assert(draws == 1);
    assert(send(1, true) == 0 && native_liuqin_gpu_submits == 2 && notes == 1);
    assert(send(0, false) == 0 && native_liuqin_gpu_submits == 2 && notes == 1);
    assert(send(1, false, 7) == 7 && native_liuqin_gpu_submits == 2 && notes == 1);
    assert(activity == 2);
    sheng_cpufreq_activity_wake = nullptr;
    sheng_sched_note_gpu_client_thread = nullptr;
    assert(send(1, false) == 0 && native_liuqin_gpu_submits == 3 && notes == 1);
    assert(draws == 1);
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
    subprocess.run([compiler, '-std=c++20', '-Wall', '-Wextra', '-Werror', '-I', str(CORE), '-I', str(backend),
                    '-x', 'c++', '-', '-o', str(program)], input=test, text=True, check=True, env=env)
    subprocess.run([program], check=True, env=env, timeout=30)
print('GPU feedback: declarations, submit filtering, frame floor, residency and rotation passed')
