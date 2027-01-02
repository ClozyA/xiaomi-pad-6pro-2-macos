// SPDX-License-Identifier: BSD-2-Clause-Patent
// The tablet's own readings for a status display (MiPadTools in the menu bar, status/profile.json5), which macOS has no interface
// for on this board: an IOService without hardware of its own. Nothing here runs on a timer: a read of a property brings all of them
// up to date first, at most twice a second, so that it costs nothing while nobody looks.
//
// Properties:
//   cpu<i>-mhz, cpu<i>-max-mhz       the vote of cluster i (0 the four small cores, 1 the three middle ones, 2 the big one): the mean
//                                    since the read before, and the highest the governor uses (CpuFreqProbe.cpp)
//   cpu<i>-actual-mhz                mean domain state, using the vote for windows without a state reading
//   heat-cpu<i>, power-mode          effective ceiling in per mille and macOS power mode (1 = Low Power Mode)
//   cpu-temp-mc, gpu-temp-mc         the hottest sensor of the processor and of the GPU, in thousandths of a degree (ThermalProbe.cpp)
//   cpu-limit-pct                    lowest effective CPU ceiling in percent
//   gpu-mhz, gpu-max-mhz             two-second mean GPU clock (current if unavailable) and maximum clock in MHz
//   gpu-busy-pct                     GPU busy share over the last two seconds while DCVS is active
//   launch-cpu, launch-gpu           input floor extensions accepted since boot (not an app or frame count)
//   refresh-hz                       software refresh target (60 Hz fallback)
//   boot-scan-hz, tm-dsi-state       nominal boot DPU scan from both counters (0 unknown), TmDsi.h state
//   pending-next                     "fastboot", "update" or "update-pre" until cancelled or restarted
// Settable by root and by the user at the screen:
//   request-next = "fastboot"        the next restart goes to fastboot: the reboot reason in the power chip (BootReset.c), the same cell
//                                    the USB log's command writes. Nothing restarts by it.
//   request-next = "update"          the next restart goes to the installer behind the start page, which looks for a new version: a mark in
//                                    the same memory (NextStart.h), which the start page takes away when it follows it
//   request-next = "update-pre"      the same installer, with previews included in this check
//   request-next = "none"            cancels a pending request
#include <IOKit/IOLib.h>
#include <IOKit/IOLocks.h>
#include <IOKit/IOPlatformExpert.h>
#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
#include <libkern/OSKextLib.h>
#include <libkern/c++/OSDictionary.h>
#include <libkern/c++/OSString.h>
#include <mach/kmod.h>
#include <mach/mach_time.h>
#include <pexpert/pexpert.h>
#include "LiuqinStatus.h"
#include "LiuqinSleep.h"
#include <libkern/c++/OSNumber.h>
extern "C" bool liuqin_last_sleep(lq_sleep_report *out) __attribute__((weak_import));
#include "GpuSchedStats.h"
// Zero readings in builds without the Turnip scheduler.
__attribute__((weak, visibility("hidden"))) GpuSchedStats liuqinGpuStats{};
#include "RefreshPolicy.h"
#include "ThermalProbe.h"
#include "ShengPowerPolicy.h"
#include "HeatLimit.h"

extern "C" volatile uint32_t native_usb_stats[56] __attribute__((weak_import));
extern "C" unsigned liuqin_tm_scan_state(void);
extern kmod_info_t g_kernel_kmod_info;
extern "C" {
// CpuFreqProbe.cpp: per cluster the sum of MHz x ns since the governor started, the ns it covers, and the highest level in MHz
extern volatile uint32_t native_cpufreq_seq;
extern volatile uint64_t native_cpufreq_sum[3], native_cpufreq_sum_ns;
extern volatile uint64_t native_cpufreq_state_sum[3];
extern volatile uint32_t native_cpufreq_max[3];
uint32_t liuqin_cpu_launch_count(void);
uint32_t liuqin_gpu_launch_count(void);
// ThermalProbe.cpp: the hottest sensor of each group at the last sample; [0] is 2 once there was one
bool sheng_thermal_status(int32_t out[THERMAL_GROUPS]);
extern volatile uint32_t native_thermal_info[9];
extern volatile uint32_t native_heat_limit_pm[4];
// PongAdrenoPlatform.cpp: native_liuqin_gpu_stats[4] is the current GPU clock in MHz.
// native_gpu_dcvs: [0] active, [4] two-second busy share (%), [5] two-second mean MHz, [6] maximum MHz.
extern volatile uint32_t native_liuqin_gpu_stats[8], native_gpu_dcvs[15];
void sheng_battery_watch(void);   // ShengBattery.cpp: someone looks at the power figures
int boot_refresh_request(int hz);
int boot_reset_next(int where, char *text, unsigned cap);   // BootReset.c
void liuqin_status_static_init(void) __asm__("__GLOBAL__sub_I_LiuqinStatus.cpp");
void liuqin_status_probe(void);
}

static uint64_t cpuSnapshot(uint64_t votes[3], uint64_t states[3]) {
    for (unsigned attempt = 0; attempt < 64; ++attempt) {
        const uint32_t seq = __atomic_load_n(&native_cpufreq_seq, __ATOMIC_ACQUIRE);
        if (seq & 1) continue;
        const uint64_t ns = __atomic_load_n(&native_cpufreq_sum_ns, __ATOMIC_RELAXED);
        for (unsigned d = 0; d < 3; ++d) {
            votes[d] = __atomic_load_n(&native_cpufreq_sum[d], __ATOMIC_RELAXED);
            states[d] = __atomic_load_n(&native_cpufreq_state_sum[d], __ATOMIC_RELAXED);
        }
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        if (seq == __atomic_load_n(&native_cpufreq_seq, __ATOMIC_RELAXED)) return ns;
    }
    return 0;
}

class LiuqinStatus : public IOService {
    OSDeclareDefaultStructors(LiuqinStatus)
    bool menuRefresh = false, refreshChosen = false, restartPending = false;
    IOLock *lock = nullptr;
    uint64_t last = 0, interval = 0, sums[3] = {}, stateSums[3] = {}, sumNs = 0;

    void number(const char *key, int64_t value) {setProperty(key, static_cast<unsigned long long>(value), 32);}
    lq_sleep_report publishedSleep{};
    void updateSleep() {
        lq_sleep_report r{};
        if (!liuqin_last_sleep || !liuqin_last_sleep(&r)) return;
        if (r.source == publishedSleep.source && r.wait_ms == publishedSleep.wait_ms &&
            r.state == publishedSleep.state && r.ma == publishedSleep.ma && r.sample_ms == publishedSleep.sample_ms &&
            r.used_uah == publishedSleep.used_uah && r.low_reserve == publishedSleep.low_reserve) return;
        OSDictionary *row = OSDictionary::withCapacity(7);
        if (!row) return;
        auto put = [&](const char *key, uint64_t value) {
            OSNumber *n = OSNumber::withNumber((unsigned long long)value, 64);
            if (n) {row->setObject(key, n); n->release();}
        };
        OSString *source = OSString::withCString(r.source);
        if (source) {row->setObject("wake", source); source->release();}
        put("wait-ms", r.wait_ms);
        put("sample-ms", r.sample_ms);
        put("state", r.state);
        put("ma", r.ma);
        put("used-uah", r.used_uah);
        put("low-reserve", r.low_reserve);
        if (row->getCount() == 7 && setProperty("sleep-report", row)) publishedSleep = r;
        row->release();
    }
    void update() {
        if (!lock) return;   // read while it is being attached, before begin()
        IOLockLock(lock);
        const uint64_t now = mach_absolute_time();
        if (last && now - last < interval) {IOLockUnlock(lock); return;}
        last = now;
        updateSleep();
        if (&native_usb_stats) {
            const uint32_t dp = native_usb_stats[54], us = native_usb_stats[41];
            const uint32_t role = native_usb_stats[44];
            number("usb-role", role & 255);
            number("usb-requested-role", (role >> 8) & 255);
            number("usb-role-failures", role >> 24);
            number("usb-host-inferred", (dp >> 20) & 1);
            number("usb-devices", (role & 255) == 2 ? native_usb_stats[52] : 0);
            number("usb-vid-pid", (role & 255) == 2 ? native_usb_stats[53] : 0);
            number("usb-orientation", native_usb_stats[34]);
            number("usb-connected", (us >> 19) & 1);
            number("usb-partner", us >> 29);
            number("usb-source", (us >> 20) & 1);
            number("usb-power-mode", (us >> 16) & 7);
            number("dp-capability", dp & 3);
            number("dp-active", (dp >> 2) & 3);
            number("dp-pins", (dp >> 4) & 31);
            number("dp-pin", (dp >> 9) & 31);
            number("dp-lanes", (dp >> 14) & 7);
            number("dp-hpd", (dp >> 17) & 3);
            number("dp-irq", (dp >> 19) & 1);
        }
        uint32_t limit = HEAT_FULL;
        uint64_t votes[3], states[3];
        const uint64_t ns = cpuSnapshot(votes, states);
        for (unsigned d = 0; d < 3; ++d) {
            char key[24];
            const uint32_t heat = native_heat_limit_pm[d];
            if (heat < limit) limit = heat;
            snprintf(key, sizeof key, "heat-cpu%u", d);
            number(key, heat);
            if (native_cpufreq_max[d]) {snprintf(key, sizeof key, "cpu%u-max-mhz", d); number(key, native_cpufreq_max[d]);}
            if (!ns) continue;
            const uint64_t sum = votes[d];
            const uint32_t mhz = lq_mean_mhz(sums[d], sum, sumNs, ns);
            const uint64_t state = states[d];
            const uint32_t actual = lq_mean_mhz(stateSums[d], state, sumNs, ns);
            sums[d] = sum;
            stateSums[d] = state;
            if (actual) {snprintf(key, sizeof key, "cpu%u-actual-mhz", d); number(key, actual);}
            if (mhz) {snprintf(key, sizeof key, "cpu%u-mhz", d); number(key, mhz);}
        }
        if (ns) sumNs = ns;
        number("power-mode", sheng_power_read_mode());
        number("launch-cpu", liuqin_cpu_launch_count());
        number("launch-gpu", liuqin_gpu_launch_count());
        number("cpu-limit-pct", limit / 10);
        int32_t groups[THERMAL_GROUPS];
        if (native_thermal_info[0] == 2 && sheng_thermal_status(groups)) {
            int32_t cpu = THERMAL_NONE;
            for (unsigned g = THERMAL_GROUP_CPU_D0; g <= THERMAL_GROUP_CPUSS; ++g) {
                const int32_t mc = groups[g];
                if (mc != THERMAL_NONE && (cpu == THERMAL_NONE || mc > cpu)) cpu = mc;
            }
            const int32_t gpu = groups[THERMAL_GROUP_GPU];
            if (cpu != THERMAL_NONE) number("cpu-temp-mc", cpu);
            if (gpu != THERMAL_NONE) number("gpu-temp-mc", gpu);
        }
        const uint32_t gpu = native_gpu_dcvs[5] ? native_gpu_dcvs[5] : native_liuqin_gpu_stats[4];
        if (gpu) number("gpu-mhz", gpu);
        const auto &sched = liuqinGpuStats;
        number("gpu-pending", GpuSchedStats::read(sched.pending));
        number("gpu-pending-peak", GpuSchedStats::read(sched.pendingPeak));
        number("gpu-running", GpuSchedStats::read(sched.running));
        number("gpu-running-peak", GpuSchedStats::read(sched.runningPeak));
        number("gpu-block-prepare", GpuSchedStats::read(sched.prepare));
        number("gpu-block-order", GpuSchedStats::read(sched.order));
        number("gpu-block-fence", GpuSchedStats::read(sched.fence));
        number("gpu-block-depth", GpuSchedStats::read(sched.depth));
        number("gpu-ring-full", GpuSchedStats::read(sched.full));
        number("gpu-halted", GpuSchedStats::read(sched.halted));
        number("gpu-faults", GpuSchedStats::read(sched.faults));
        number("gpu-submits", GpuSchedStats::read(sched.submits));
        number("gpu-completed", GpuSchedStats::read(sched.completed));
        number("gpu-replayed", GpuSchedStats::read(sched.replayed));
        number("gpu-waits", GpuSchedStats::read(sched.waits));
        number("gpu-timeouts", GpuSchedStats::read(sched.timeouts));
        if (native_gpu_dcvs[6]) number("gpu-max-mhz", native_gpu_dcvs[6]);
        if (native_gpu_dcvs[0]) number("gpu-busy-pct", native_gpu_dcvs[4]);
        IOLockUnlock(lock);
        sheng_battery_watch();
    }

public:
    using IOService::copyProperty;
    bool begin() {
        lock = IOLockAlloc();
        if (!lock) return false;
        nanoseconds_to_absolutetime(500 * 1000 * 1000ull, &interval);
        number("refresh-hz", liuqin::refresh(PE_boot_args()).hz);
        const char *args = PE_boot_args();
        menuRefresh = liuqin::tmRequest(args, liuqin::requestedRefresh(args), true) == liuqin::TmRequest::Hz120;
        if (menuRefresh) number("next-refresh-hz", 60);
        number("boot-scan-hz", liuqin_tm_scan_hz());
        number("tm-dsi-state", liuqin_tm_scan_state());
        update();
        return true;
    }
    // The two ways a process reads: one property by its name, or all of them.
    OSObject *copyProperty(const char *key) const override {
        const_cast<LiuqinStatus *>(this)->update();
        return IOService::copyProperty(key);
    }
    bool serializeProperties(OSSerialize *s) const override {
        const_cast<LiuqinStatus *>(this)->update();
        return IOService::serializeProperties(s);
    }
    // Called in the calling process's thread.
    IOReturn setProperties(OSObject *properties) override {
        OSDictionary *dict = OSDynamicCast(OSDictionary, properties);
        OSString *name = dict && dict->getCount() == 1 ? OSDynamicCast(OSString, dict->getObject("request-next")) : nullptr;
        const int target = name ? lq_restart_target(name->getCStringNoCopy()) : -1;
        const bool keep = name && name->isEqualTo("refresh-keep");
        const int hz = name && name->isEqualTo("refresh-60") ? 60 :
                       (keep || (name && name->isEqualTo("refresh-120"))) ? 120 : 0;
        if (target < 0 && !(hz && menuRefresh)) return kIOReturnBadArgument;
        if (IOUserClient::clientHasPrivilege(current_task(), kIOClientPrivilegeAdministrator) != kIOReturnSuccess &&
            IOUserClient::clientHasPrivilege(current_task(), "console") != kIOReturnSuccess) return kIOReturnNotPrivileged;
        char text[96];
        IOLockLock(lock);
        if (hz) {
            if (restartPending || (keep && (refreshChosen || liuqin_tm_scan_hz() != 120))) {
                IOLockUnlock(lock);
                return kIOReturnNotReady;
            }
            const int rc = boot_refresh_request(hz);
            if (rc) IOLog("liuqin status: %s failed rc=%d\n", name->getCStringNoCopy(), rc);
            if (!rc) {
                refreshChosen = true;
                number("next-refresh-hz", hz);
            }
            IOLockUnlock(lock);
            return rc ? kIOReturnIOError : kIOReturnSuccess;
        }
        const int refused = boot_reset_next(target, text, sizeof text);
        if (!refused) {
            restartPending = target != 0;
            refreshChosen = true;
            if (menuRefresh) number("next-refresh-hz", 60);
            if (target) setProperty("pending-next", name);
            else removeProperty("pending-next");
        }
        IOLockUnlock(lock);
        IOLog("liuqin status: next restart: %s, %s, refused=%d\n", name->getCStringNoCopy(), text, refused);
        return refused ? kIOReturnIOError : kIOReturnSuccess;
    }
};
OSDefineMetaClassAndStructors(LiuqinStatus, IOService)

extern "C" void liuqin_status_probe(void) {
    static bool started;
    if (started) return;
    started = true;
    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) return;
    liuqin_status_static_init();   // this file's class: the build takes the initializer out of __mod_init_func
    if (OSMetaClass::postModLoad(handle)) return;
    LiuqinStatus *service = OSTypeAlloc(LiuqinStatus);
    if (!service || !service->init() || !service->attach(IOService::getPlatform())) {OSSafeReleaseNULL(service); return;}
    if (service->begin()) service->registerService();
}
