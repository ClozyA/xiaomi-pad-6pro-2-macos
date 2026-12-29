// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

// One consumer per governor. Publish the input counter before calling notify.
// The first outstanding report wakes the thread. Later ones share its sample.
struct InputWake {
    uint32_t pending;
    uint64_t boostedUntil;
    bool enabled;

    // Set once, before enabling notifications. One real report can authorize
    // at most one brief extension for a new Metal client, even if several
    // clients start together. Neither an open nor a submit rearms the window.
    uint64_t horizon, pulse, eligibleUntil, launchUntil;
    uint32_t extensions;

    void configure(unsigned wake, uint64_t duration, uint64_t window = 0, uint64_t length = 0) {
        horizon = window;
        pulse = length < duration ? length : duration;
        __atomic_store_n(&enabled, wake && duration, __ATOMIC_RELEASE);
    }

    bool awake() const {
        return __atomic_load_n(&enabled, __ATOMIC_ACQUIRE) &&
               !(&sheng_system_sleeping && __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE)) &&
               !(&native_backlight_stats && native_backlight_stats[0] >= 3 &&
                 __atomic_load_n(&native_backlight_stats[2], __ATOMIC_ACQUIRE) == 0);
    }

    void signal() {
        if (!__atomic_exchange_n(&pending, 1u, __ATOMIC_RELEASE))
            thread_wakeup(event_t(&pending));
    }

    // Separate from input eligibility. A single atomic word orders reporting
    // against arming the long wait, even on weakly ordered CPUs.
    enum : uint32_t { Disabled, Monitoring, Armed, Reported };
    uint32_t activity;

    void enableActivity() {
        __atomic_store_n(&activity, Monitoring, __ATOMIC_RELEASE);
    }

    void notifyActivity() {
        if (__atomic_load_n(&activity, __ATOMIC_ACQUIRE) == Disabled) return;
        if (__atomic_exchange_n(&activity, Reported, __ATOMIC_ACQ_REL) == Armed)
            thread_wakeup(event_t(&pending));
    }

    bool takeActivity() {
        uint32_t expected = Reported;
        return __atomic_compare_exchange_n(&activity, &expected, Monitoring, false,
                                           __ATOMIC_ACQUIRE, __ATOMIC_RELAXED);
    }

    void notify() {
        if (!awake()) {
            notifyActivity();
            return;
        }
        const uint64_t now = mach_absolute_time();
        if (horizon) __atomic_store_n(&eligibleUntil, now + horizon, __ATOMIC_RELEASE);
        if (now >= __atomic_load_n(&boostedUntil, __ATOMIC_ACQUIRE)) signal();
    }

    void launch() {
        if (!awake() || !pulse || !horizon) return;
        const uint64_t deadline = __atomic_exchange_n(&eligibleUntil, 0ull, __ATOMIC_ACQ_REL);
        const uint64_t now = mach_absolute_time();
        if (now >= deadline) return;
        const uint64_t until = now + pulse;
        const uint64_t boosted = __atomic_load_n(&boostedUntil, __ATOMIC_ACQUIRE);
        if (until <= boosted) return;
        uint64_t previous = __atomic_load_n(&launchUntil, __ATOMIC_RELAXED);
        while (previous < until) {
            if (__atomic_compare_exchange_n(&launchUntil, &previous, until, false, __ATOMIC_RELEASE, __ATOMIC_RELAXED)) {
                // An active input floor already guarantees another sample.
                if (now >= boosted) signal();
                return;
            }
        }
    }

    // Only the governor consumes this. Count an extension only if the
    // ordinary input floor would have expired sooner.
    void extend(uint64_t now, bool allowed, uint64_t &until) {
        if (!horizon) return;
        if (!allowed) {
            until = 0;
            __atomic_store_n(&eligibleUntil, 0ull, __ATOMIC_RELEASE);
            __atomic_store_n(&launchUntil, 0ull, __ATOMIC_RELEASE);
            return;
        }
        if (!__atomic_load_n(&launchUntil, __ATOMIC_ACQUIRE)) return;
        const uint64_t next = __atomic_exchange_n(&launchUntil, 0ull, __ATOMIC_ACQUIRE);
        if (next > now && next > until) {
            until = next;
            __atomic_fetch_add(&extensions, 1u, __ATOMIC_RELAXED);
        }
    }

    void wait(uint64_t until, unsigned ms = 16) {
        const bool longWait = ms > 16 && __atomic_load_n(&activity, __ATOMIC_ACQUIRE) != Disabled;
        if (!longWait && !__atomic_load_n(&enabled, __ATOMIC_ACQUIRE)) {
            IOSleep(ms);
            return;
        }
        __atomic_store_n(&boostedUntil, until, __ATOMIC_RELEASE);
        assert_wait_timeout(event_t(&pending), THREAD_UNINT, ms, NSEC_PER_MSEC);
        // Cover reports before registration, including while processing the last sample.
        // Register first. Earlier reports abort the wait here, later reports
        // see Armed and wake this event directly. Only the first one wakes.
        uint32_t expected = Monitoring;
        if ((longWait && !__atomic_compare_exchange_n(&activity, &expected, Armed, false,
                                                      __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) ||
            __atomic_load_n(&pending, __ATOMIC_ACQUIRE))
            thread_wakeup(event_t(&pending));
        thread_block(THREAD_CONTINUE_NULL);
        if (longWait) {
            expected = Armed;
            __atomic_compare_exchange_n(&activity, &expected, Monitoring, false,
                                        __ATOMIC_RELAXED, __ATOMIC_RELAXED);
        }
    }

    void acknowledge() {
        // Clear before reading counters so a racing report is sampled or wakes the next wait.
        __atomic_exchange_n(&pending, 0u, __ATOMIC_ACQUIRE);
    }
};
