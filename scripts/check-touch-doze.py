"""Exercise TouchProbe's actual wait, command and recovery paths with a fake controller."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PACKAGE = Path(__file__).resolve().parents[1] / "package"
probe = (PACKAGE / "TouchProbe.cpp").read_text(encoding="utf-8")
panel = (PACKAGE / "AppleARMBacklight.cpp").read_text(encoding="utf-8")
sleep = (PACKAGE / "LiuqinSleep.cpp").read_text(encoding="utf-8")
assert "liuqin_touch_wake();" in panel.split("void publishBrightness(")[1].split("\n}")[0]
for event in ("WillNotSleep", "HasPoweredOn"):
    assert "liuqin_touch_wake();" in sleep.split("case kIOMessageSystem" + event + ":")[1].split("break;")[0]


def section(start, stop):
    pos = probe.index(start)
    return probe[pos:probe.index(stop, pos)]


test = r"""
#include <cassert>
#include <cstring>
#include <vector>
#include "TouchDoze.h"
#include "TouchReload.h"
#include "TouchCharger.h"
using event_t = volatile uint32_t *;
void thread_wakeup(event_t) {}
""" + section("static volatile uint32_t gTouchIrqEvents;", "static volatile uint32_t *gTouchPin") + r"""
enum Scenario {Off, ExplicitOff, DefaultInfo, Panel, Resume, Gap, Timeout, BadInfo, BadCharger, BadPacket, BadEntry, BadReload};
Scenario mode;
unsigned step, downloads;
uint64_t now, deadline;
uint32_t asleep;
uint32_t *sleepWord=&asleep;
#define sheng_system_sleeping (*sleepWord)
bool gScriptedDown;
struct {bool armed=true;} gSpiWait;
struct nvt_fw_info {int fw_ver, pid, defaulted=0;};
struct nvt_contact {int slot,tracking_id,x,y,area,peak,weight;};
int native_touch_charger_diag[4], native_touch_contacts;
uint32_t native_touch_wake_diag[6], native_touch_doze[4];
std::vector<int> calls;
unsigned tlog, allocations, timestamps;
bool PE_parse_boot_argn(const char *key,unsigned *out,size_t) {
    if(!strcmp(key,"tlog")) *out=tlog;
    if(!strcmp(key,"touch-doze") && mode!=Off)*out=mode==ExplicitOff?0:1;
    return true;
}
uint64_t touchTicks() {return now;}
uint64_t mach_absolute_time() {++timestamps;return now;}
void nanoseconds_to_absolutetime(uint64_t n,uint64_t *out) {*out=n/1000000;}
void absolutetime_to_nanoseconds(uint64_t n,uint64_t *out) {*out=n*1000000;}
void IOLog(const char *,...) {}
void IOSleep(unsigned ms) {now+=ms;}
#include "TouchTrace.h"
static_assert(sizeof(touch_trace_row)==48);
struct IOLock {};
IOLock lock;
IOLock *IOLockAlloc() {++allocations;return &lock;}
void IOLockFree(IOLock *) {}
void IOLockLock(IOLock *) {}
void IOLockUnlock(IOLock *) {}
touch_trace_row ring[TouchTraceCapacity];
void *IOMalloc(size_t n) {assert(n==sizeof ring);++allocations;return ring;}
constexpr int NVT_SLOTS=10, TB_PANEL_X_MAX=18000, TB_PANEL_Y_MAX=28800;
int native_touch_seq,native_touch_count,native_touch_xs[10],native_touch_ys[10],native_touch_ids[10];
void trackStrokes(int,int *,int *,int *) {}
void (*gTouchSink)(void *);
void *gTouchSinkContext;
""" + section("static struct {\n    IOLock *lock;", "namespace {") + section(
    "static unsigned gFlipX", "bool snapshot(Session").replace('__asm__ volatile("dmb ish" ::: "memory");', '') + r"""
void traceTest() {
    uint32_t native_touch_diag[8]={};
    const unsigned absXMax=9000, absYMax=14400;
    bool is16Bit=true;
    gFlipY=1;
    auto packet = [&](unsigned x) {
        uint8_t pkt[60]={};
        if(x) {pkt[0]=(7<<3)|1;pkt[1]=x>>8;pkt[2]=x;pkt[4]=25;}
        lastTouchIrq=10;
        traceStart();
        now=12; traceRead(); now=13;
""" + section("            struct nvt_contact out[NVT_SLOTS];", "            if (const auto why = touch_reload_frame") + r"""
        publish(n,out,true);
    };
    initPathTrace();
    packet(10);
    assert(!allocations && !timestamps && !pathTrace.total);
    tlog=1;
    initPathTrace();
    packet(10);
    assert(native_touch_diag[5]==10 && ring[0].id==7 && (ring[0].flags&TouchBegin));
    assert(ring[0].irq_us==10000 && ring[0].read_us==12000 && ring[0].report_us==13000);
    assert(ring[0].raw_dx==10 && ring[0].raw_dy==25 && ring[0].out_dx==20 && ring[0].out_dy==28749);
    packet(20);
    assert(!(ring[1].flags&TouchBegin) && ring[1].out_dx==40 && ring[1].id==native_touch_ids[0]);
    packet(0);
    assert((ring[2].flags&TouchEnd) && ring[2].id==7 && ring[2].out_dx==40);
    assert((ring[3].flags&TouchEmpty) && ring[3].counter==ring[2].counter);
    packet(9001);
    assert((ring[4].flags&TouchDropped) && ring[4].miss_reason==TraceRange && ring[4].raw_dx==9001);
    for(unsigned i=0;i<TouchTraceCapacity;++i) packet(0);
    uint32_t total;
    assert(sheng_touch_trace_freeze(&total)==ring && total==TouchTraceCapacity+6);
    assert(ring[5].counter==TouchTraceCapacity+4 && (ring[0].flags&TouchEmpty));
    packet(22);
    assert(pathTrace.total==total);
}

struct Map {unsigned event_buf;};
struct Chip {Map *map; unsigned dl_attempt=0, dl_stage=0, dl_polls=0, dl_wait_value=0, dl_reset_state[5]={};};
unsigned identifies;
int nvt_identify(Chip *) {assert(!gSpiWait.armed);++identifies;return 0;}
int nvt_read(Chip *,unsigned,uint8_t *p,size_t len) {memset(p,mode==BadPacket?0x77:0,len);return 0;}
int nvt_set_doze_delay(Chip *,int value) {assert(value==120);return 0;}
int nvt_set_custom_cmd(Chip *,int cmd,int value) {
    calls.push_back(cmd*256+value);
    if(cmd==1 && value==2)return mode==BadEntry;
    if(mode==Timeout || mode==BadReload)now+=400;
    return 0;
}
int nvt_get_fw_info(Chip *,nvt_fw_info *out) {*out={7,8};return mode==BadInfo;}
int nvt_set_charger_mode(Chip *,int on) {
    calls.push_back(on?0x53:0x51);
    return mode==BadCharger && calls.size()>1 && !downloads;
}
int nvt_download_firmware(Chip *,int *) {
    assert(!gSpiWait.armed && !gDozeEnabled);
    calls.push_back(-1); ++downloads;
    assert(identifies==downloads);
    return mode==BadReload && downloads<=66;
}
enum {THREAD_UNINT,THREAD_AWAKENED,THREAD_CONTINUE_NULL};
int current_thread() {return 0;}
void clear_wait(int,int) {}
void assert_wait_deadline(event_t,int,uint64_t t) {deadline=t;}
void assert_wait(event_t,int) {deadline=0;}
void thread_block(int) {
    if(!deadline) {assert(!gDozeEnabled);throw 1;}
    if(mode==BadReload && downloads) {
        assert(deadline==now+(downloads==33?1000:2000));
        now=deadline;
        return;
    }
    assert(++step<=4);
    if(step==1) {assert(deadline==3000);now=deadline;return;}
    if(step==2) {
        assert(deadline==8000);
        if(mode==Gap) {now=90000;return;}
        if(mode==Resume) {asleep=1;now=deadline;return;}
    }
    if(step==3 && mode==Resume)asleep=0;
    else if(step>=3)throw 2;
    liuqin_touch_wake(); // no frame IRQ
}
void run() {
    const bool irqArmed=true;
    Map map{};
    struct Device {Chip chip;} device{{&map}}, *s=&device;
    int fw=0;
    nvt_fw_info info={7,8,mode==DefaultInfo};
""" + section("        unsigned chargerModeEnabled", "            seenFrame = curFrame;") + r"""
        (void)reload;
        assert(false);
    }
}
int main() {
    for(auto scenario : {Off,ExplicitOff,DefaultInfo,Panel,Resume,Gap,Timeout,BadInfo,BadCharger,BadEntry,BadReload}) {
        mode=scenario; step=downloads=identifies=now=0; calls.clear(); gDozeEnabled=false;
        gTouchChargerWanted=mode==Panel?0:1;
        try {run();assert(false);} catch(int stop) {
            if(mode<=DefaultInfo) {assert(stop==1 && calls==std::vector<int>{0x53});continue;}
            if(mode<=Gap) {
                int charger=mode==Panel?0x51:0x53;
                assert(stop==2 && calls==std::vector<int>({charger,0x102,0x100,0x1900,charger}));
            } else {
                assert(stop==1 && !gDozeEnabled && gSpiWait.armed);
                if(mode==BadReload)assert(downloads==67 && calls.back()==0x53);
                else assert(downloads==1 && calls.back()==0x53 && calls[calls.size()-2]==-1);
            }
        }
    }
    traceTest();
    touch_doze_state state={10,false,false};
    assert(touch_doze_wake(&state,10,3,true,false)==TouchDozeNone);
    assert(touch_doze_wake(&state,13,3,false,false)==TouchDozeAttempt);
    assert(touch_doze_result(&state,TouchDozeAttempt,14,14,3,5,true));
    assert(touch_doze_wake(&state,999,3,false,false)==TouchDozeNone);
}
"""
compiler = shutil.which(os.environ.get("CXX") or "g++")
if not compiler:
    raise SystemExit("Set CXX to a C++20 compiler")
if os.name == "nt":
    os.environ["PATH"] = str(Path(compiler).parent) + os.pathsep + os.environ["PATH"]
with tempfile.TemporaryDirectory() as directory:
    exe = Path(directory) / "doze.exe"
    subprocess.run([compiler, "-std=c++20", "-Wall", "-Wextra", "-Werror",
                    "-I", str(PACKAGE), "-x", "c++", "-", "-o", str(exe)], input=test, text=True, check=True)
    subprocess.run([exe], check=True, timeout=15)
print("TPR1 paths, wrap, freeze, disabled tracing, touch doze deadlines, wake notifications, charger restore and latch passed")
