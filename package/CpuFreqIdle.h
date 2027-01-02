// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <stdint.h>
#include "RefreshPolicy.h"

namespace liuqin {
struct CpuFreqIdle {
    bool enabled;
    uint64_t quietNs = 0;
    bool active = false;

    // Only the running, dark system can back off. A panel edge interrupts
    // this wait. Never carry quiet time across a wake or a PM transition.
    uint64_t darkNs = 0;
    void sampleDark(uint64_t ns, bool dark, bool idle) {
        if (!dark || !idle || ns > 1000000000ull) darkNs = 0;
        else if (darkNs < 10000000000ull) darkNs += ns;
    }

    // elapsedNs is the measured Mach interval, including early wakeups.
    // Keep the normal cadence until CPU and L3 downshift decisions settle.
    void sample(uint64_t elapsedNs, bool activity, bool recentGpu, bool boost,
                bool framing, bool busy, bool settling) {
        active = recentGpu || boost || (enabled && framing);
        if (activity || active || busy || settling) quietNs = 0;
        else if (quietNs < 10000000000ull) quietNs += elapsedNs;
    }

    unsigned pollMs(Refresh refresh, bool off, bool sleeping) {
        if (sleeping || !off) darkNs = 0;
        if (sleeping || off) {
            quietNs = 0;
            active = false;
            return sleeping ? 250 : (darkNs >= 10000000000ull ? 256 : 128);
        }
        if (!enabled || active) return refresh.pollMs(active);
        return quietNs >= 10000000000ull ? 64 : quietNs >= 3000000000ull ? 32 : 16;
    }
};
} // namespace liuqin
