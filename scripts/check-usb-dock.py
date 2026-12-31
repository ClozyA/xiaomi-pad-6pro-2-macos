"""Compile the production USB role policy and UCSI state machine against a mock PPM."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

if os.name == "nt" and (compiler := shutil.which(os.environ.get("CXX") or "g++")):
    os.environ["PATH"] = str(Path(compiler).parent) + os.pathsep + os.environ["PATH"]

driver = Path(__file__).resolve().parents[1] / "drivers/QcomDwc3"
with tempfile.TemporaryDirectory() as folder:
    binary = Path(folder) / ("ucsi.exe" if os.name == "nt" else "ucsi")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", driver, driver / "tests/ucsi_host.cpp", "-o", binary], check=True)
    subprocess.run([binary], check=True)

# Drive the real worker through entry, a spurious wake, a quiet timeout and
# a timeout racing a detach. Only entry and the quiet timeout may enumerate.
source = (driver / "QcomDwc3.cpp").read_text(encoding="utf-8")
worker = source[source.index("void roleThread("):source.index('extern "C" void qcom_dwc3_vbus(int online) {')]
model = r"""
#include "UsbRole.h"
#include <cassert>
using wait_result_t = int;
int current_thread() { return 0; }
void thread_set_thread_name(int, const char *) {}
constexpr int THREAD_UNINT = 0, THREAD_TIMED_OUT = 1, kSecondScale = 1000, kMillisecondScale = 1;
UsbRole gRoles{};
int gRoleLock, gCoreRole;
bool held, gDeviceStackAllowed;
unsigned scans, waits, native_usb_stats[56], gHostGone;
struct { bool paused; } gOwnPort;
unsigned shortWaits;
void IOLockLock(int) { assert(!held); held = true; }
void IOLockUnlock(int) { assert(held); held = false; }
void clock_interval_to_deadline(unsigned n, unsigned scale, uint64_t *d) { *d = n * scale; }
int IOLockSleepDeadline(int, UsbRole *, uint64_t deadline, int) {
    if (deadline == 1000) {
        assert(held && !scans && ++shortWaits <= 3);
        if (shortWaits == 1) { gRoles.request(kRoleHost, true); return 0; }
        if (shortWaits == 3) gHostGone = 1;
        return THREAD_TIMED_OUT;
    }
    assert(shortWaits == 3);
    assert(held && deadline == 15000);
    if (++waits == 1) { assert(scans == 1); return 0; }
    if (waits == 2) assert(scans == 1);
    if (waits == 3) { assert(scans == 2); gRoles.request(kRoleDevice); }
    assert(waits <= 3);
    return THREAD_TIMED_OUT;
}
void IOLockSleep(int, UsbRole *, int) {
    assert(held && gRoles.applied == kRoleDevice && scans == 2 && waits == 3);
    throw 1;
}
void hostStats() { assert(!held && gRoles.applied == kRoleHost); ++scans; }
void leaveRole(int) { assert(!held && shortWaits >= 2); }
bool enterRole(int role) { gCoreRole = role; return true; }
void IOLog(const char *, ...) { assert(false); }
struct QcomDwc3Nub { static void route(void *) { assert(false); } };
""" + worker + r"""
int main() {
    gRoles.request(kRoleHost);
    try { roleThread(nullptr, 0); } catch (int) { return 0; }
    return 1;
}
"""
with tempfile.TemporaryDirectory() as folder:
    binary = Path(folder) / ("roles.exe" if os.name == "nt" else "roles")
    src = Path(folder) / "model.cpp"
    src.write_text(model, encoding="utf-8")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", driver, src, "-o", binary], check=True)
    subprocess.run([binary], check=True, timeout=10)
