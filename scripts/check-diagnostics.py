"""Exercise diagnostic opt-ins and powered-off waits using production code fragments."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

if os.name == "nt" and (compiler := shutil.which(os.environ.get("CXX") or "g++")):
    os.environ["PATH"] = str(Path(compiler).parent) + os.pathsep + os.environ["PATH"]

package = Path(__file__).resolve().parents[1] / "package"


def fragment(name, start, end):
    text = (package / name).read_text(encoding="utf-8")
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


platform = "../drivers/LiuqinWifi/LiuqinWifiPlatform.cpp"
append = fragment(platform, "static IOSimpleLock *gWifiLogLock", "uint32_t rscRd")
assert "IOLog(" not in append and "snprintf(" not in append
assert "log(" not in fragment(platform, "void irq(void *)", "\n}")
start = fragment(platform, "void liuqin_wifi_start_optional(void)", "\n}")
assert start.index("IOSimpleLockAlloc()") < start.index("kernel_thread_start(")
bt = "BluetoothProbe.cpp"
wifi = fragment("WifiNet.cpp", "void trafficLog(", "\n}")
assert 'PE_parse_boot_argn("log-wifi", &diagnostics' in wifi
assert wifi.index("age_rx_spares();") < wifi.index("if (diagnostics")
assert wifi.count("log_traffic();") == 1 and wifi.count("check_input();") == 1
assert "check_input(); if (diagnostics && second % 10 == 0) log_traffic();" in wifi
thermal = fragment("ThermalProbe.cpp", 'extern "C" void sheng_thermal_probe(', "\n}")
assert "if (periodMs) {" in thermal and "kernel_thread_start(samplerThread," in thermal
model = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cerrno>
#include <mutex>
#include <thread>
#include <string>
using IOSimpleLock = std::mutex;
using IOInterruptState = int;
int IOSimpleLockLockDisableInterrupt(IOSimpleLock *lock) { lock->lock(); return 1; }
void IOSimpleLockUnlockEnableInterrupt(IOSimpleLock *lock, int state) { assert(state == 1); lock->unlock(); }
""" + fragment(platform, "char native_liuqin_wifi_log[", "\n") + append + r"""
void checkWifiLog() {
    static IOSimpleLock lock;
    wifiLogAppend("before startup");
    assert(!gWifiLogLen);
    gWifiLogLock = &lock;
    for (int i=0; i<20; ++i) wifiLogAppend(std::string(99, 'a').c_str());
    assert(gWifiLogLen == 2000);
    // Dropping half once leaves 900 bytes, still too many for this line.
    std::string longest(sizeof(native_liuqin_wifi_log)-3, 'b');
    wifiLogAppend(longest.c_str());
    wifiLogAppend((longest + "x").c_str());
    assert(gWifiLogLen == longest.size()+1 && native_liuqin_wifi_log == longest+"\n");
    std::thread writers[4];
    for (int i=0; i<4; ++i) writers[i] = std::thread([i] {
        const std::string line(31, char('A'+i));
        for (int n=0; n<2000; ++n) wifiLogAppend(line.c_str());
    });
    for (auto &writer : writers) writer.join();
    assert(gWifiLogLen && gWifiLogLen%32 == 0 && gWifiLogLen < sizeof(native_liuqin_wifi_log));
    assert(strlen(native_liuqin_wifi_log) == gWifiLogLen);
    for (size_t i=0; i<gWifiLogLen; i+=32) {
        const char *line = native_liuqin_wifi_log+i;
        assert(*line >= 'A' && *line <= 'D' && line[31] == '\n');
        for (int j=1; j<31; ++j) assert(line[j] == *line);
    }
}
unsigned period(unsigned diagnostic, int interval) {
    unsigned periodMs = 0;
    auto PE_parse_boot_argn = [&](const char *key, unsigned *out, unsigned) {
        if (!strcmp(key, "diag")) *out = diagnostic;
        else if (!strcmp(key, "thermal-ms") && interval >= 0) *out = interval;
        else return false;
        return true;
    };
""" + fragment("ThermalProbe.cpp", "    unsigned diag = 0;", "    if (!mode") + r"""
    return periodMs;
}
uint64_t now, native_bluetooth_stats[2];
int native_gpu_addon_stage;
uint64_t nowNs(void *) { return now; }
void waitUntil(void *, uint64_t when) { assert(when > now); now = when; }
void startup() {
""" + fragment(bt, "    const uint64_t gpuEnd=", "    struct qbt_platform ops=") + r"""
    native_bluetooth_stats[0] = 2;
}
struct { bool powered, gated; int core, geni; } bt{};
unsigned snapshots;
void publishHealth() { ++snapshots; }
uint64_t qbt_deadline(int) { assert(bt.powered); return UINT64_MAX; }
uint64_t qbt_geni_deadline(int *) { assert(bt.powered); return UINT64_MAX; }
int main() {
    checkWifiLog();
    assert(!period(0,-1) && period(1,-1)==100 && period(0,25)==25);
    assert(period(1,75)==75 && period(1,0)==0);
    native_gpu_addon_stage = -1;
    startup();
    assert(!now && native_bluetooth_stats[0]==3 && int64_t(native_bluetooth_stats[1])==-EIO);
    native_gpu_addon_stage = 0;
    startup();
    assert(now==30000000000ULL && int64_t(native_bluetooth_stats[1])==-ETIMEDOUT);
    native_gpu_addon_stage = 1;
    startup();
    assert(native_bluetooth_stats[0]==2);
""" + fragment(bt, "    uint64_t health=", "    for(;;)") + r"""
    auto tick = [&]() {
""" + fragment(bt, "        uint64_t t=nowNs(nullptr);\n        // Publish once", "        if(!deadline)") + r"""
        return deadline;
    };
    bt.powered = true;
    assert(tick()==now+1000000000ULL && snapshots==1);
    closeAt = now+500000000;
    assert(tick()==closeAt);
    bt.powered = false;
    assert(tick()==UINT64_MAX && !closeAt && snapshots==2);
    now += 60000000000ULL;
    assert(tick()==UINT64_MAX && snapshots==2);
    bt.powered = true;
    assert(tick()==now+1000000000ULL && snapshots==3);
    now += 1000000000ULL;
    assert(tick()==now+1000000000ULL && snapshots==4);
}
"""
with tempfile.TemporaryDirectory() as folder:
    binary = Path(folder) / ("diag.exe" if os.name == "nt" else "diag")
    src = Path(folder) / "model.cpp"
    src.write_text(model, encoding="utf-8")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-pthread", "-Wall", "-Wextra", "-Werror",
                    src, "-o", binary], check=True)
    subprocess.run([binary], check=True, timeout=10)
