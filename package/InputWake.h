// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

// One consumer per governor. Publish the input counter before calling notify.
// The first outstanding report wakes the thread. Later ones share its sample.
struct InputWake {
    uint32_t pending;
    uint64_t boostedUntil;
    bool enabled;

    void configure(unsigned wake, uint64_t duration) {
        __atomic_store_n(&enabled, wake && duration, __ATOMIC_RELEASE);
    }

    void notify() {
        if (!__atomic_load_n(&enabled, __ATOMIC_ACQUIRE) ||
            (&sheng_system_sleeping && __atomic_load_n(&sheng_system_sleeping, __ATOMIC_ACQUIRE)) ||
            (&native_backlight_stats && native_backlight_stats[0] >= 3 &&
             __atomic_load_n(&native_backlight_stats[2], __ATOMIC_ACQUIRE) == 0) ||
            mach_absolute_time() < __atomic_load_n(&boostedUntil, __ATOMIC_ACQUIRE)) return;
        if (!__atomic_fetch_add(&pending, 1u, __ATOMIC_RELEASE))
            thread_wakeup(event_t(&pending));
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
