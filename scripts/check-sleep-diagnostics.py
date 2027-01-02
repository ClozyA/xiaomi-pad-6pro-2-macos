#!/usr/bin/env python3
"""Fault injection against the actual DDR and radio sleep paths. No MMIO or hardware."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "package"
memory = (PACKAGE / "MemorySpeed.cpp").read_text(encoding="utf8")
wifi = (PACKAGE / "WifiNet.cpp").read_text(encoding="utf8")
sleep = (PACKAGE / "LiuqinSleep.cpp").read_text(encoding="utf8")
audit = (PACKAGE / "DisplayTimingProbe.cpp").read_text(encoding="utf8").split(
    "void liuqin_display_sleep_audit(void) {")[1].split("\n}")[0]
assert "bus.write" not in audit and "run(" not in audit and "bus.close()" in audit
assert audit.index("liuqin_tm_scan_hz() != 120") < audit.index("enabled != 1") < audit.index("bus.open()")
assert audit.count("bus.read(") == 6
# XNU's libkern/zconf.h exports a global intf typedef. Compile the actual
# WillSleep body in that scope so unqualified calls fail here, before packaging.
audit_check = r"""
typedef int intf;
#include "TmDsi.h"
namespace {
using namespace liuqin;
using namespace liuqin::tm;
struct Mmio {
    bool open() { return true; }
    uint32_t read(uint32_t) const { return 0; }
    void close() {}
};
}
bool PE_parse_boot_argn(const char *, void *, unsigned);
void IOLog(const char *, ...);
extern "C" void liuqin_display_sleep_audit(void) {
""" + audit + "\n}\n"
code = r"""
#include <cassert>
#include "MemoryVote.h"
#include "QcomRpmh.h"
void IOSleep(unsigned ms);
unsigned retries;
bool recover;
void IODelay(unsigned) {}
void IOLog(...) {}
void PE_parse_boot_argn(const char *, uint32_t *value, unsigned) {*value = 1;}
int32_t liuqin_memory_stats[6];
namespace {
constexpr unsigned kStartMs = 30000, kRscTcs = 0xd00, kTcs = 2;
QcomRscLayout gLayout = qcom_rsc_layout(0);
memory_bcm gBcm[3] = {{0,1000,16,0}, {0,1000,4,1}, {0,1000,0,2}};
memory_want gWant;
unsigned gRsc, starts, writes;
bool busy, timeout, held;
struct AppsSmmuLock {
    AppsSmmuLock(){assert(!held); held=true;}
    ~AppsSmmuLock(){held=false;}
    bool ready(){return held;}
};
int prepare(){return 0;}
uint32_t rd32(unsigned, unsigned off) {
    assert(held && off == kRscTcs + gLayout.tcs_stride*kTcs + gLayout.status);
    return !busy;
}
void wr32(unsigned, unsigned off, uint32_t value) {
    assert(held && !busy);
    ++writes;
    if (off == kRscTcs + gLayout.tcs_stride*kTcs + gLayout.control && value & (1u<<24)) {
        ++starts;
        busy = timeout;
    }
}
""" + memory[memory.index("bool request(uint32_t rate)"):]+ r"""
void IOSleep(unsigned ms) {
    if (ms == 2) {
        assert(!held);
        ++retries;
        if (recover) busy = timeout = false;
    }
}
bool gPower=true, gSleepRadioOff, gUserJoin, gLinkSuppressed, gJoinPending, pending;
int gAssocResult, kAssocFailed, powerOn, m3Calls;
constexpr int NW_M3_BUSY=2, NW_M3_SUSPENDED=1, NW_M3_AWAKE=0;
bool wifiM3Available(){return true;}
void nw_wifi_power(bool on){powerOn+=on;}
void (*sheng_wifi_awdl_radio_power)(int) = nullptr;
void sheng_wifi_wake(){}
bool nw_wifi_teardown_pending(){return pending;}
int nw_wifi_m3_request(int){++m3Calls; return -95;}
int nw_wifi_m3_state(){return NW_M3_AWAKE;}
void post_link_down(bool,int){}
void log(int,const char*,...){}
""" + wifi[wifi.index('extern "C" {\nvolatile uint32_t sheng_wifi_sleep_off_enabled'):
          wifi.index('#if !SHENG_WIFI_ETHERNET',wifi.index('extern "C" void sheng_wifi_sleep_radio(int sleeping) {'))] + r"""
// Replay the PM notifier and gauge callbacks, including interrupted sampling.
#include "LiuqinSleep.h"
#include "ShengSleep.h"
#include <cstring>
struct IOLock {bool locked;};
void IOLockLock(IOLock *l){assert(!l->locked); l->locked=true;}
void IOLockUnlock(IOLock *l){assert(l->locked); l->locked=false;}
using vm_size_t=unsigned long;
using IOReturn=int;
using UInt32=uint32_t;
struct IOPMrootDomain {
    static IOPMrootDomain *getPMRootDomain(){return nullptr;}
    void requestUserActive(...){}
    void claimSystemWakeEvent(...){}
};
using IOService=IOPMrootDomain;
enum {kIOReturnSuccess,kIOMessageSystemWillSleep,kIOMessageSystemWillNotSleep,
      kIOMessageSystemWillPowerOn,kIOMessageSystemHasPoweredOn,kWakeEventSource};
void (*liuqin_touch_wake)(),(*sheng_dp_sleep_quiesce)(),(*sheng_dp_sleep_wake)();
void (*sheng_cpufreq_sleep_quiesce)(),(*sheng_gpu_sleep_quiesce)();
void sheng_battery_sleep(int){}
void sheng_wifi_awdl_sleep_quiesce(){}
void count(int){}
void logSleepWait(){}
void logPreparation(){}
bool lidClosed(){return false;}
uint64_t clockMs;
uint64_t ticksNow(){return clockMs;}
uint64_t counterMs(uint64_t t){return t;}
int32_t native_battery_raw[10],native_battery_stats[16];
uint32_t sheng_system_sleeping, gEntries;
int gSource;
struct armcpu_sleep_stats {unsigned entries,last_reason; uint64_t asleep_ticks;} armcpu_sleep_stats;
""" + sleep[sleep.index("struct Charge {"):sleep.index("const uint32_t kWakeSpis")] + \
    sleep[sleep.index('extern "C" bool liuqin_last_sleep'):sleep.index('void logPreparation()')] + \
    sleep[sleep.index("IOReturn sleepWake("):sleep.index("// ArmCpu takes")] + r"""
void reportTest(){
    auto event=[](unsigned msg){sleepWake(nullptr,nullptr,msg,nullptr,nullptr,0);};
    IOLock l{};
    gReportLock=&l;
    lq_sleep_report r{};
    assert(!liuqin_last_sleep(&r));
    native_battery_raw[1]=native_battery_raw[3]=2500000;
    liuqin_sleep_battery_updated(0);
    event(kIOMessageSystemWillSleep);
    event(kIOMessageSystemWillNotSleep);
    assert(!liuqin_last_sleep(&r) && !gReadAfter);
    event(kIOMessageSystemWillSleep);
    event(kIOMessageSystemHasPoweredOn);
    assert(!liuqin_last_sleep(&r) && !gReadAfter);
    auto wake=[&]{
        ++armcpu_sleep_stats.entries;
        clockMs+=3600000;
        armcpu_sleep_stats.asleep_ticks=3600000;
        gSource=ShengWakePower;
        event(kIOMessageSystemHasPoweredOn);
        assert(liuqin_last_sleep(&r) && !strcmp(r.source,"power") && r.state==LqPending);
    };
    event(kIOMessageSystemWillSleep);
    wake();
    liuqin_sleep_battery_updated(0);
    assert(liuqin_last_sleep(&r) && r.state==LqPending);
    native_battery_raw[1]-=550000;
    liuqin_sleep_battery_updated(0);
    assert(liuqin_last_sleep(&r) && r.state==LqValid && r.ma==550 && r.used_uah==550000);
    assert(!r.low_reserve);
    native_battery_raw[1]-=100000;
    liuqin_sleep_battery_updated(0);
    assert(liuqin_last_sleep(&r) && r.low_reserve);
    liuqin_sleep_battery_updated(1);
    assert(liuqin_last_sleep(&r) && !r.low_reserve);
    for (int failure=0;failure<4;++failure) {
        liuqin_sleep_battery_updated(0);
        event(kIOMessageSystemWillSleep);
        if (failure==0) ++armcpu_sleep_stats.entries;
        wake();
        liuqin_sleep_battery_updated(failure==1 ? -1 : 0);
        if (failure==2) native_battery_raw[3]=0;
        if (failure==3) clockMs+=210001;
        liuqin_sleep_battery_updated(0);
        assert(liuqin_last_sleep(&r) && r.state==LqMissing && !r.ma && !r.used_uah && !r.low_reserve);
        native_battery_raw[3]=2500000;
    }
    event(kIOMessageSystemWillSleep);
    liuqin_sleep_battery_updated(1);
    wake();
    liuqin_sleep_battery_updated(0);
    liuqin_sleep_battery_updated(0);
    assert(liuqin_last_sleep(&r) && r.state==LqExternal);
    clockMs+=60001;
    event(kIOMessageSystemWillSleep);
    wake();
    liuqin_sleep_battery_updated(0);
    liuqin_sleep_battery_updated(0);
    assert(liuqin_last_sleep(&r) && r.state==LqMissing);
    event(kIOMessageSystemWillSleep);
    wake();
    liuqin_sleep_battery_updated(0);
    event(kIOMessageSystemWillSleep);
    event(kIOMessageSystemWillNotSleep);
    liuqin_sleep_battery_updated(0);
    assert(liuqin_last_sleep(&r) && r.state==LqMissing && !l.locked);
    gReportLock=nullptr;
}
int main(){
    auto tick=[](bool off, uint64_t ms){liuqin_memory_speed(3000,0,off,ms*1000000);};
    tick(false,31000);
    assert(starts==1 && liuqin_memory_stats[1]==1);
    timeout=true;
    tick(true,0);
    assert(starts==2 && liuqin_memory_stats[1]==-1 && liuqin_memory_stats[3]==1);
    unsigned before=writes;
    for (int i=0;i<100;++i) tick(true,128);
    assert(writes==before && !held);
    busy=timeout=false;
    for (int i=0;i<100;++i) tick(true,128);
    assert(starts==3 && liuqin_memory_stats[1]==0);
    timeout=true;
    tick(false,16);
    assert(busy && liuqin_memory_stats[1]==-1);
    busy=timeout=false;
    tick(true,0);
    assert(starts==5 && liuqin_memory_stats[1]==0);
    timeout=true;
    tick(false,16);
    busy=timeout=false;
    tick(false,16);
    assert(starts==6);
    tick(false,16);
    assert(starts==7 && liuqin_memory_stats[1]==1);

    assert(retries==1);  // permanently busy after the first sleep timeout
    recover=true;
    busy=true;
    tick(true,0);
    assert(retries==2 && starts==8 && liuqin_memory_stats[1]==0 && !held);
    tick(true,0);
    assert(retries==2 && starts==8);  // already low
    tick(false,16);
    timeout=true;
    tick(true,0);
    assert(retries==3 && starts==11 && liuqin_memory_stats[1]==0 && !held);
    sheng_wifi_sleep_off_enabled=2;
    pending=true;
    sheng_wifi_sleep_radio(1);
    assert(!m3Calls && !sheng_wifi_sleep_stats[0] && !sheng_wifi_sleep_stats[3] && liuqin_wifi_sleep_timeouts==1);
    sheng_wifi_sleep_radio(0);
    assert(powerOn==1);
    pending=false;
    sheng_wifi_sleep_radio(1);
    assert(sheng_wifi_sleep_stats[0]==1 && sheng_wifi_sleep_stats[3] && m3Calls==1);
    assert(!gSleepM3 && (int32_t)sheng_wifi_sleep_stats[5]==-95);
    sheng_wifi_sleep_radio(0);
    sheng_wifi_sleep_radio(0);
    assert(!sheng_wifi_sleep_stats[3] && powerOn==2);
    reportTest();
}
"""
with tempfile.TemporaryDirectory() as work:
    probe = Path(work) / "audit.cpp"
    probe.write_text(audit_check, encoding="utf8")
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Werror", "-fsyntax-only",
                    "-I", PACKAGE, probe], check=True)
    src = Path(work) / "sleep.cpp"
    src.write_text(code, encoding="utf8")
    obj = Path(work) / "rpmh.o"
    exe = Path(work) / "sleep.exe"
    subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-c", PACKAGE / "QcomRpmh.c", "-o", obj], check=True)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", PACKAGE, src, obj, "-o", exe], check=True)
    subprocess.run([exe], timeout=10, check=True)
print("PASS: bounded WillSleep retry, busy TCS, timeout, reversal, Wi-Fi teardown, M3, display audit, sleep samples and reserve")
