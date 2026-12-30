#!/usr/bin/env python3
"""Run the driver's watchdog class and watch loop with a simulated board and clock."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

GPU = Path(__file__).resolve().parents[1] / "drivers/LiuqinGpu"


def check_sources():
    header = (GPU / "LiuqinGpuHang.h").read_text(encoding="utf-8")
    start = (GPU / "LiuqinGpuStart.cpp").read_text(encoding="utf-8")
    dog = header[header.index("class LiuqinGpuWatchdog"):header.index("\n};") + 3]
    watch = start[start.index("void watch("):start.index("\n}", start.index("void watch(")) + 2]
    code = "".join(re.sub(r"/\*.*?\*/|//[^\n]*", "", watch, flags=re.S).split())
    pos = 0
    for snippet in (
        'PE_parse_boot_argn("diag",&diag,sizeof diag);',
        "unsigned wait=LiuqinGpuWatchdog::LookMs;",
        "assert_wait_timeout(event_t(&g->hang),THREAD_UNINT,wait,NSEC_PER_MSEC);",
        "if(__atomic_load_n(&g->hang,__ATOMIC_ACQUIRE))thread_wakeup(event_t(&g->hang));",
        "thread_block(THREAD_CONTINUE_NULL);",
        "now=a830Now();", "a830AbsToNs(now-lastTick)", "g->device.tick();",
        "__atomic_exchange_n(&g->hang,0,__ATOMIC_ACQ_REL)",
        "&native_backlight_stats!=nullptr && native_backlight_stats[0]>=3 && "
        "__atomic_load_n(&native_backlight_stats[2],__ATOMIC_ACQUIRE)==0",
        "LiuqinGpuWatchdog::waitMs(idle,busy,screenOff)",
        "if(diag==1 && a830AbsToNs(now-lastDescribe)", "g->device.describe(text,sizeof text);",
    ):
        key = "".join(snippet.split())
        found = code.find(key, pos)
        if found < 0:
            raise ValueError(f"watch: missing or out of order: {snippet}")
        pos = found + len(key)
    return HOST.replace("// DOG", dog).replace("// WATCH", watch)


HOST = r"""
#include <cassert>
#include <cstdint>
#include <vector>
// DOG
using Dog = LiuqinGpuWatchdog;
using event_t = void *;
using wait_result_t = int;
enum { THREAD_UNINT, THREAD_CONTINUE_NULL, HangReported=1, HangRing=2 };
constexpr uint64_t NSEC_PER_MSEC=1000000, NSEC_PER_SEC=1000000000;
uint64_t ms;
uint64_t a830Now() { return ms*1000; } // microsecond ticks
uint64_t a830AbsToNs(uint64_t ticks) { return ticks*1000; }
int mode;
void PE_parse_boot_argn(const char *,int *diag,unsigned) { *diag=mode; }
int current_thread() { return 0; }
void thread_set_thread_name(int,const char *) {}
void log(const char *) {}
volatile int32_t panel[16];
auto *panelPtr=&panel;
#define native_backlight_stats (*panelPtr)
struct Step {
    unsigned wait;
    bool idle=true,busy=false,fault=false;
    int stage=3,brightness=0;
};
std::vector<Step> steps;
std::size_t indexStep;
Step step;
bool woke;
struct Ring { uint32_t lastSubmitted() { return step.idle?0:1; } } ring;
struct Board {
    Ring *ring=&::ring;
    uint32_t completed=0,*fence=&completed;
    bool fault(uint64_t *) { return step.fault; }
    uint64_t progress() { return 0; }
    bool busy() { return step.busy; }
};
struct Device {
    std::vector<uint64_t> ticks,descriptions;
    unsigned faults=0;
    void tick() { ticks.push_back(ms); }
    void describe(char *text,unsigned size) { assert(size==8192); *text=0; descriptions.push_back(ms); }
    void faulted(uint64_t) { ++faults; }
};
struct LiuqinGpu { Board board; Device device; uint32_t hang=0; unsigned recoveries=0; };
void recover(LiuqinGpu *g,const char *,bool) { ++g->recoveries; }
struct Done {};
void assert_wait_timeout(event_t,int,unsigned wait,uint64_t) {
    if(indexStep==steps.size()) throw Done{};
    step=steps[indexStep++];
    assert(wait==step.wait);
    panel[0]=step.stage;
    panel[2]=step.brightness;
    woke=false;
}
void thread_wakeup(event_t) { woke=true; }
void thread_block(int) { if(!woke) ms+=step.wait; }
// WATCH
LiuqinGpu run(int diag,unsigned hang=0) {
    mode=diag;
    ms=123456;
    indexStep=0;
    LiuqinGpu g;
    g.hang=hang;
    try { watch(&g,0); } catch(Done &) {}
    return g;
}
int main() {
    static_assert(Dog::waitMs(true,false,false)==1000 && Dog::waitMs(true,false,true)==2000);
    for(bool off:{false,true}) {
        assert(Dog::waitMs(false,false,off)==250 && Dog::waitMs(false,true,off)==250);
        assert(Dog::waitMs(true,true,off)==250);
    }
    Dog dog;
    assert(!dog.look(false,0,false));
    assert(!dog.look(true,0,false));
    assert(!dog.look(false,0,false));
    assert(dog.look(false,0,false));
    for(int i=1;i<40;++i) assert(!dog.look(false,0,true));
    assert(dog.look(false,0,true));

    steps={{250,true,false,false,2,0},{1000,true,false,false,3,1},{1000},
           {2000,true,true},{250,false},{250,false},{250,true,false,true},{250}};
    auto g=run(0);
    assert(g.recoveries==1 && g.device.faults==1);
    assert((g.device.ticks==std::vector<uint64_t>{124706,125706,127706,128706}));
    panelPtr=nullptr;
    steps={{250},{1000}};
    run(0);
    panelPtr=&panel;
    for(unsigned hang:{HangReported,HangRing}) {
        steps={{250},{250},{2000}};
        g=run(1,hang);
        assert(g.recoveries==1 && ms==123456+2250 && g.device.ticks.size()==1);
    }
    for(int diag:{0,1,2}) {
        for(unsigned period:{250,1000,2000}) {
            steps.assign(120000/period,{period,true,period==250,false,3,period==1000});
            steps[0].wait=250;
            if(period!=250) steps.push_back(steps.back());
            auto d=run(diag).device;
            assert(d.ticks.size()==(period==2000?60:120));
            const uint64_t offset=123456+(period==250?0:250);
            for(unsigned i=0;i<d.ticks.size();++i)
                assert(d.ticks[i]==offset+(i+1)*(period==2000?2000:1000));
            if(diag==1) assert((d.descriptions==std::vector<uint64_t>{offset+60000,offset+120000}));
            else assert(d.descriptions.empty());
        }
    }
}
"""


if __name__ == "__main__":
    compiler = os.getenv("CXX", "g++" if os.name == "nt" else "c++")
    env = os.environ.copy()
    if os.name == "nt" and (binary := shutil.which(compiler)):
        env["PATH"] = str(Path(binary).parent) + os.pathsep + env["PATH"]
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "watch.cpp"
        exe = Path(tmp) / ("watch.exe" if os.name == "nt" else "watch")
        source.write_text(check_sources(), encoding="utf-8", newline="\n")
        subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", str(source), "-o", str(exe)],
                       check=True, env=env)
        subprocess.run([str(exe)], check=True, env=env, timeout=15)
    print("GPU watchdog source checks and C++17 simulations passed.")
