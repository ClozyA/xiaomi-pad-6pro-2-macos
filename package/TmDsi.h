// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

// liuqin m81_36_02_0a video handoff only. See docs/TM512.md for the
// DTBO timing, SM8475 register sources and limits of the measurement.
// All register offsets below are relative to MDP (0xae01000).
#include <stdint.h>
#include "RefreshPolicy.h"

namespace liuqin {
namespace tm {
constexpr uint32_t kMdp = 0x0ae01000, kCtl = 0x15000;
constexpr uint32_t intf(unsigned i) { return 0x35000 + i * 0x1000; }
constexpr uint32_t dsi(unsigned i) { return 0x93000 + i * 0x2000; }
constexpr uint32_t kCtlFlush = 0x18, kActive = 0xf4, kIntfFlush = 0x110;
constexpr uint32_t kEnable = 0, kConfig = 4, kHsync = 8, kPeriod = 0xc, kVpulse = 0x14,
                   kVstart = 0x1c, kVend = 0x24, kHctl = 0x3c, kCount = 0xa8,
                   kFrame = 0xac, kLine = 0xb0, kFetch = 0x170;
constexpr uint32_t kCtrl = 4, kHoriz = 0x24, kVert = 0x28, kTotal = 0x2c,
                   kLatch = 0x1e4, kDoubleBuffer = 0x1e8, kCompression = 0x2a0;
constexpr uint32_t kBoth = 6, kIntfBit = 1u << 31, kFetchBit = 1u << 31;
constexpr uint32_t kH = 2 + 46 + 900 / 3 + 100, kBegin = 2 + 214, kEnd = kBegin + 2880;
constexpr uint32_t kFast = kEnd + 26, kSlow = 2 * kFast;
static_assert(kH * kFast * 120 * 24 / 4 == 1007032320, "TM lane bit rate");
constexpr uint32_t pair(uint32_t hi, uint32_t lo) { return hi << 16 | lo; }
constexpr uint32_t total(uint32_t lines) { return pair(lines - 1, kH - 1); }

enum class State : unsigned {
    Off, Rejected, MapFailed, UnknownDpu, Inactive, Geometry, Counter, DsiMismatch,
    Probe, AlreadyFast, Busy, Changed, Restored, RestoreFailed
};
struct Result {
    State state;
    uint32_t version, hsync[2], period[2], beforeUs[2], afterUs[2], active, hz;
};

struct Timing {
    uint32_t lines, lead[2], db[2];
};

// Require two DSI video interfaces with the same DSC raster and counter
// enables. Do not read a DSI host unless the DPU is visibly advancing.
template<class Bus>
bool raster(Bus &b, Result &r, Timing &t) {
    r.state = State::Inactive;
    for (unsigned i = 0; i < 2; ++i) {
        const auto a = intf(i);
        if (b.read(a + kEnable) != 1 || (b.read(a + kCount) & 3) != 3) return false;
        r.hsync[i] = b.read(a + kHsync);
        r.period[i] = b.read(a + kPeriod);
    }
    r.state = State::Geometry;
    t.lines = r.period[0] / kH;
    if (t.lines != kFast && t.lines != kSlow) return false;
    for (unsigned i = 0; i < 2; ++i) {
        const auto a = intf(i);
        if (r.hsync[i] != pair(kH, 2) || r.period[i] != kH * t.lines ||
            b.read(a + kVpulse) != 2 * kH || b.read(a + kVstart) != kBegin * kH ||
            b.read(a + kVend) != kEnd * kH - 1 || b.read(a + kHctl) != pair(347, 48)) return false;
        // Programmable fetch is a count from frame start. Preserve its
        // distance to the NEXT frame and keep it in the new blanking area.
        if (b.read(a + kConfig) & kFetchBit) {
            const auto start = b.read(a + kFetch);
            if (start >= r.period[i] || start % kH != 1) return false;
            t.lead[i] = r.period[i] - start;
            if (t.lead[i] >= (kFast - kEnd) * kH) return false;
        }
    }
    return true;
}

template<class Bus>
bool hosts(Bus &b, Timing &t) {
    for (unsigned i = 0; i < 2; ++i) {
        const auto a = dsi(i);
        if ((b.read(a + kCtrl) & 0xf3) != 0xf3 || b.read(a + kHoriz) != pair(348, 48) ||
            b.read(a + kVert) != pair(kEnd, kBegin) || b.read(a + kTotal) != total(t.lines) ||
            b.read(a + kCompression) != pair(900, 0xb01)) return false;
        t.db[i] = b.read(a + kDoubleBuffer);
        if (t.db[i] > 1) return false;
    }
    return true;
}

// Time four complete intervals on each independent counter. Ignore the
// first transition (it may latch a pending change). Reject jumps, skew and
// stalls. Both the time and iteration bounds also cover a stuck clock.
template<class Bus>
bool measure(Bus &b, uint32_t lines, uint32_t (&us)[2]) {
    uint32_t frame[2] = {b.read(intf(0) + kFrame), b.read(intf(1) + kFrame)};
    unsigned edges[2] = {};
    uint64_t edge[2][5] = {};
    const auto begin = b.nowUs();
    const unsigned nominal = lines == kFast ? 8333 : 16667;
    for (unsigned n = 0; n < 1200; ++n) {
        b.pauseUs(100);
        const auto now = b.nowUs();
        if (now - begin > 105000) return false;
        for (unsigned i = 0; i < 2; ++i) {
            const auto current = b.read(intf(i) + kFrame);
            if (current == frame[i]) continue;
            if (current - frame[i] != 1 || edges[i] >= 5) return false;
            frame[i] = current;
            const auto j = edges[i]++;
            edge[i][j] = now;
            if (j) {
                // Validate each interval. Alternating long and short frames
                // can give a nominal four-frame mean on both interfaces.
                const auto interval = now - edge[i][j - 1];
                if (interval < nominal * 98 / 100 || interval > nominal * 102 / 100) {
                    us[i] = uint32_t(interval); // retain the rejected sample for the boot log
                    return false;
                }
            }
            if (j == 4) us[i] = uint32_t((now - edge[i][0] + 2) / 4);
            if (edges[1 - i] <= j) continue;
            // The first pair of reads may straddle a frame boundary. Keep
            // comparing phase on every edge to catch drifting halves.
            const auto skew = now - edge[1 - i][j];
            if (skew >= 500 && (skew <= nominal - 500 || skew >= nominal + 500)) return false;
        }
        if (edges[0] == 5 && edges[1] == 5) return true;
    }
    return false;
}

// No PLL, lane, DSC, pipe, framebuffer or panel-command writes. Update only
// the vertical total, then flush INTF_1 and INTF_2 together on their owner.
template<class Bus>
bool apply(Bus &b, const Timing &t, uint32_t lines, uint32_t (&us)[2]) {
    for (unsigned i = 0; i < 2; ++i) {
        b.write(dsi(i) + kDoubleBuffer, 1);
        b.write(dsi(i) + kTotal, total(lines));
        b.write(dsi(i) + kLatch, 1);
    }
    for (unsigned i = 0; i < 2; ++i) {
        b.write(intf(i) + kPeriod, lines * kH);
        if (t.lead[i]) b.write(intf(i) + kFetch, lines * kH - t.lead[i]);
    }
    b.write(kCtl + kIntfFlush, kBoth);
    b.write(kCtl + kCtlFlush, kIntfBit);
    const bool timed = measure(b, lines, us);
    for (unsigned i = 0; i < 2; ++i) b.write(dsi(i) + kDoubleBuffer, t.db[i]);
    if (!timed || b.read(kCtl + kCtlFlush) || b.read(kCtl + kActive) != kBoth) return false;
    for (unsigned i = 0; i < 2; ++i) {
        if (b.read(dsi(i) + kDoubleBuffer) != t.db[i] ||
            b.read(dsi(i) + kTotal) != total(lines) || b.read(intf(i) + kPeriod) != lines * kH ||
            (t.lead[i] && b.read(intf(i) + kFetch) != lines * kH - t.lead[i])) return false;
    }
    return true;
}

template<class Bus>
Result run(Bus &b, TmRequest request) {
    Result r{};
    if (request != TmRequest::Probe && request != TmRequest::Hz120) return r;
    r.state = State::UnknownDpu;
    r.version = b.read(0);
    const uint32_t rev = r.version >> 16;
    if (rev != 0x8001 && rev != 0x8005) return r;
    Timing t{};
    if (!raster(b, r, t)) return r;
    r.state = State::Counter;
    if (!measure(b, t.lines, r.beforeUs)) return r;
    r.state = State::DsiMismatch;
    if (!hosts(b, t)) return r;
    r.active = b.read(kCtl + kActive);
    r.hz = t.lines == kFast ? 120 : 60;
    if (request == TmRequest::Probe) { r.state = State::Probe; return r; }
    if (t.lines == kFast) { r.state = State::AlreadyFast; return r; }
    r.state = State::Busy;
    if (r.active != kBoth || b.read(kCtl + kCtlFlush)) return r;
    // Stage early in the long frame, never across the next latch boundary.
    for (unsigned i = 0; i < 2; ++i)
        if (b.read(intf(i) + kLine) >= kEnd || b.read(intf(i) + kPeriod) != kSlow * kH) return r;
    if (apply(b, t, kFast, r.afterUs)) {
        r.state = State::Changed;
        r.hz = 120;
    } else {
        // A busy/changed owner must not be flushed over on the error path.
        uint32_t recovered[2] = {};
        if (b.read(kCtl + kActive) == kBoth && !(b.read(kCtl + kCtlFlush) & ~kIntfBit) &&
            apply(b, t, kSlow, recovered)) r.state = State::Restored;
        else { r.state = State::RestoreFailed; r.hz = 0; }
    }
    return r;
}
} // namespace tm
} // namespace liuqin
