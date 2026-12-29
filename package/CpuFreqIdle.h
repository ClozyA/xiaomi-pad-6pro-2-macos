// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <stdint.h>
#include "RefreshPolicy.h"

namespace liuqin {
struct CpuFreqIdle {
    bool enabled;
    uint64_t quietNs = 0;
    bool active = false;

    // elapsedNs is the measured Mach interval, including early wakeups.
    // Keep the normal cadence until CPU and L3 downshift decisions settle.
    void sample(uint64_t elapsedNs, bool activity, bool recentGpu, bool boost,
                bool framing, bool busy, bool settling) {
        active = recentGpu || boost || (enabled && framing);
        if (activity || active || busy || settling) quietNs = 0;
        else if (quietNs < 10000000000ull) quietNs += elapsedNs;
    }

    unsigned pollMs(Refresh refresh, bool off, bool sleeping) {
        if (sleeping || off) {
            quietNs = 0;
            active = false;
            return sleeping ? 250 : 128;
        }
        if (!enabled || active) return refresh.pollMs(active);
        return quietNs >= 10000000000ull ? 64 : quietNs >= 3000000000ull ? 32 : 16;
    }
};
} // namespace liuqin
