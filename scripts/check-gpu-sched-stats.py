"""Run the production scheduler with a fake ring, clock and completion lock."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "drivers/LiuqinGpu/core"


def source(name):
    return (CORE / name).read_text(encoding="utf-8")


wait = source("GpuDevice.cpp").split("IOReturn GpuDevice::wait(")[1]
account = wait[wait.index("    if(!status)GpuSchedStats::count"):wait.index("    if(slots!=few)")]
status = (ROOT / "package/LiuqinStatus.cpp").read_text(encoding="utf-8")
publish = status[status.index("        const auto &sched ="):status.index("        if (native_gpu_dcvs[6])")]

test = r"""
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include "gpu_abi.h"
using IOReturn = int;
enum {kIOReturnSuccess, kIOReturnBusy, kIOReturnNoResources, kIOReturnTimeout};
enum {GpuPacketIndirectBuffer, GpuPacketNop};
void AdrenoPM4Type7(int, int, uint32_t *) {}
void a830Wakeup(void *) {}
uint64_t a830Now() { static uint64_t t; return ++t; }
struct GpuSpin { bool held=false; bool init() {return true;} };
struct GpuHeld {
    GpuSpin &lock;
    GpuHeld(GpuSpin &l):lock(l) {assert(!lock.held);lock.held=true;}
    ~GpuHeld() {lock.held=false;}
};
struct NativeAdrenoRing {
    uint32_t next=UINT32_MAX;
    int error=0;
    void useContext(uint32_t) {}
    int submitFramed(uint32_t *,size_t,uint32_t *seq) {
        if(error)return error;
        *seq=next++;
        return 0;
    }
};
""" + source("GpuTimeline.h").replace('#include "GpuPlatform.h"', '') + source("GpuScheduler.h").replace(
    '#include "GpuTimeline.h"', '').replace('#include "NativeAdrenoRing.h"', '') + source(
    "GpuScheduler.cpp").split('#include "AdrenoPM4.h"')[1] + r"""
void accountWait(int status) {
""" + account + r"""
}
int main() {
    static_assert(GpuScheduler::RingDepth==2);
    assert(passed(0,UINT32_MAX));
    assert(!passed(UINT32_MAX,0));
    assert(!passed(0x80000000u,0));
    GpuScheduler sched;
    NativeAdrenoRing ring;
    uint32_t fence=UINT32_MAX-1;
    assert(sched.init(&ring,&fence));
    auto &s=liuqinGpuStats;
    GpuTimeline q,dep;
    struct {GpuJob job; GpuMoment wait;} a;
    a.job.queue=&q; a.job.value=1; a.job.waits=1; a.wait={&dep,1};
    GpuJob b,c;
    b.queue=c.queue=&q; b.value=2; c.value=3;
    sched.add(&a.job); sched.add(&b); sched.add(&c);
    bool placed=false;
    sched.halt(true);
    assert(!sched.place(&placed) && !placed && s.halted==1);
    sched.halt(false);
    assert(!sched.place(&placed) && !placed && s.fence==1 && s.order==2);
    dep.advance(1);
    ring.error=kIOReturnNoResources;
    assert(!sched.place(&placed) && !placed && s.full==1 && s.pending==3);
    ring.error=0;
    assert(!sched.place(&placed) && placed && s.depth && s.pending==1);
    assert(s.running==2 && s.runningPeak==2 && s.pendingPeak==3);
    fence=UINT32_MAX;
    assert(sched.complete() && !sched.complete() && s.completed==1 && s.running==1);
    assert(!sched.place(&placed) && placed && !s.pending);
    GpuScheduler::Replay replay;
    assert(sched.rewind(true,replay)==&b);
    assert(s.faults==1 && s.replayed==1 && s.completed==2 && s.pending==1 && !s.running);
    assert(!sched.place(&placed) && placed);
    fence=c.seq;
    assert(sched.complete() && s.completed==3 && s.submits==3 && !s.running && !s.pending);
    accountWait(kIOReturnSuccess);
    accountWait(kIOReturnTimeout);
    accountWait(kIOReturnBusy);
    assert(s.waits==1 && s.timeouts==1);
    unsigned exports=0;
    auto number=[&](const char *key,uint32_t value) {
        if(!strcmp(key,"gpu-running-peak"))assert(value==2);
        if(!strcmp(key,"gpu-completed"))assert(value==3);
        ++exports;
    };
    {
""" + publish + r"""
    }
    assert(exports==16);
    assert(sched.takeDone()==&a.job && a.job.next==&b && b.next==&c);
}
"""
compiler = shutil.which(os.environ.get("CXX") or "g++")
if not compiler:
    raise SystemExit("Set CXX to a C++20 compiler")
if os.name == "nt":
    os.environ["PATH"] = str(Path(compiler).parent) + os.pathsep + os.environ["PATH"]
with tempfile.TemporaryDirectory() as directory:
    exe = Path(directory) / "sched.exe"
    subprocess.run([compiler, "-std=c++20", "-Wall", "-Wextra", "-Werror",
                    "-I", str(CORE), "-x", "c++", "-", "-o", str(exe)], input=test, text=True, check=True)
    subprocess.run([exe], check=True, timeout=15)
print("GPU scheduler accounting, replay and wrapping fences passed")
