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

    void notify() {
        if (!awake()) return;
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
        if (!__atomic_load_n(&enabled, __ATOMIC_ACQUIRE)) {
            IOSleep(ms);
            return;
        }
        __atomic_store_n(&boostedUntil, until, __ATOMIC_RELEASE);
        assert_wait_timeout(event_t(&pending), THREAD_UNINT, ms, NSEC_PER_MSEC);
        // Cover reports before registration, including while processing the last sample.
        if (__atomic_load_n(&pending, __ATOMIC_ACQUIRE)) thread_wakeup(event_t(&pending));
        thread_block(THREAD_CONTINUE_NULL);
    }

    void acknowledge() {
        // Clear before reading counters so a racing report is sampled or wakes the next wait.
        __atomic_exchange_n(&pending, 0u, __ATOMIC_ACQUIRE);
    }
};
