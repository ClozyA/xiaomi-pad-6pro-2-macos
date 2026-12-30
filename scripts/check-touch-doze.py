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
struct nvt_contact {};
int native_touch_charger_diag[4], native_touch_contacts;
uint32_t native_touch_wake_diag[6], native_touch_doze[4];
std::vector<int> calls;
void PE_parse_boot_argn(const char *key,unsigned *out,size_t) {
    if(!strcmp(key,"touch-doze") && mode!=Off)*out=mode==ExplicitOff?0:1;
}
uint64_t touchTicks() {return now;}
uint64_t mach_absolute_time() {return now;}
void nanoseconds_to_absolutetime(uint64_t n,uint64_t *out) {*out=n/1000000;}
void absolutetime_to_nanoseconds(uint64_t n,uint64_t *out) {*out=n*1000000;}
void IOLog(const char *,...) {}
void IOSleep(unsigned ms) {now+=ms;}
void publish(int,const nvt_contact *) {}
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
    int fw=0, touchUs=0, recordPaths=0;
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
print("Touch doze deadlines, wake notifications, charger restore and latch passed")
