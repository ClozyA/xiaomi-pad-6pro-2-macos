// SPDX-License-Identifier: BSD-2-Clause-Patent
// Copyright (c) 2026, UniXNU contributors. See LICENSE.
// One linear SST head on SM8475. All offsets relative to MDP @ 0xae01000.
// See docs/USB-DP.md and Linux dpu_8_1_sm8450.h. No DPU9 DMA4/5, UBWC,
// split mixers, SMMU writes, MDSS reset or internal display flush.
#pragma once
#include "LiuqinDpLink.h"

namespace liuqin_dp {
// The battery service starts before the display. An already plugged-in
// dock can deliver its only HPD edge while IOSurface is still starting.
// Wait without routing SBU or powering the PHY. No dependency for AUX/TPG.
template<class Bus>
bool waitForPanel(Bus &io, Mode mode) {
    if (mode != Mode::Mirror) return !io.cancelled();
    stage(Phase::Buffer);
    for (unsigned i = 0; i < 200 && !io.cancelled() && !io.panelReady(); ++i) io.pause(100);
    return !io.cancelled() && io.panelReady();
}

inline bool fits(unsigned long long pa, unsigned long long bytes) {
    return pa >= (1ull << 31) && pa < (1ull << 32) && !(pa & 63) &&
        bytes && bytes <= (1ull << 32) - pa;
}

// Inverse of native_legacy_blit_turned. Pixel centres, square pixels,
// symmetric black bars, no stretching. Walk each physical row in short
// runs so only the cached destination sees strided writes.
template<class Cancel>
bool mirror(const Timing &t, const volatile uint32_t *panel, unsigned pitch, uint32_t *out,
            unsigned words, Cancel cancelled) {
    if (!panel || !out || pitch < 1800 || pitch > 4096 ||
        !((t.width == 1280 && t.height == 720) || (t.width == 1920 && t.height == 1080)) ||
        words < t.width * t.height) return false;
    const unsigned width = 8 * t.height / 5, left = (t.width - width) / 2;
    for (unsigned y = 0; y < t.height; y += 16) {
        if (cancelled()) return false;
        const unsigned count = t.height - y < 16 ? t.height - y : 16;
        unsigned column[16];
        for (unsigned n = 0; n < count; ++n) {
            column[n] = 1799 - ((2 * (y + n) + 1) * 900 / t.height);
            auto *dst = out + (y + n) * t.width;
            for (unsigned x = 0; x < left; ++x) dst[x] = dst[t.width - 1 - x] = 0xff000000u;
        }
        for (unsigned x = 0; x < width; ++x) {
            const auto *src = panel + ((2 * x + 1) * 1440 / width) * pitch;
            auto *dst = out + y * t.width + left + x;
            for (unsigned n = 0; n < count; ++n) dst[n * t.width] = src[column[n]] | 0xff000000u;
        }
    }
    return !cancelled();
}

template<class Bus>
struct Scan {
    Bus &io;
    static constexpr unsigned ctl0 = 0x15000, ctl = 0x16000, dma = 0x28000;
    static constexpr unsigned lm = 0x46000, intf = 0x34000;
    static constexpr unsigned dmaFlush = 1u << 24, ctlFlush = 1u << 17, lmFlush = 1u << 8;
    static constexpr unsigned all = dmaFlush | ctlFlush | lmFlush | (3u << 30);
    bool owned = false;
    unsigned oldTop = 0, oldMux = 0;
    uint32_t r(unsigned off) {return io.read(Mdp, off);}
    void w(unsigned off, unsigned v) {io.write(Mdp, off, v);}

    bool available() {
        const unsigned rev = r(0) >> 16;
        if ((rev != 0x8001 && rev != 0x8005) || r(ctl0 + 0xf4) != 6 ||
            (r(ctl0 + 0xfc) & 4) || (r(ctl0 + 0xe4) & 2)) return false;
        // Only CTL0 driving the two internal DSI interfaces is supported.
        // A routed DMA2 rectangle is busy even without an active fetch bit.
        for (unsigned i = 0; i < 6; ++i) {
            const unsigned base = ctl0 + 0x1000 * i;
            if (i && (r(base + 0xf4) || r(base + 0xec) || r(base + 0xf0) ||
                      r(base + 0xfc) || r(base + 0xe4) || r(base + 0xe8))) return false;
            if (r(ctl0 + 0x70 + 4 * i) & 0x000f000f) return false;
        }
        if ((r(ctl0 + 8) & ~(1u << 24)) || r(ctl0 + 0x48) || r(ctl0 + 0x78) || r(ctl0 + 0xa8)) return false;
        if (r(ctl + 0x18) || r(ctl + 0x30) || r(ctl + 0x134) ||
            (r(intf) & 1) || (r(intf + 0x26c) & 1)) return false;
        for (unsigned i = 1; i <= 2; ++i) {
            const auto route = r(intf + 0x1000 * i + 0x25c) & 15;
            if (route >= 2) return false;
        }
        return !io.cancelled();
    }
    void plane(const Timing &t, unsigned address) {
        const unsigned size = t.height << 16 | t.width;
        w(dma, size);
        w(dma + 0x04, size);
        w(dma + 0x08, 0);
        w(dma + 0x0c, size);
        w(dma + 0x10, 0);
        w(dma + 0x14, address);
        w(dma + 0x18, 0);
        w(dma + 0x1c, 0);
        w(dma + 0x20, 0);
        w(dma + 0x24, t.width * 4);
        w(dma + 0x28, 0);
        w(dma + 0x30, 0x237ff); // single linear BGRA8888
        w(dma + 0x34, 0x03020001);
        w(dma + 0x3c, 0xff000000u);
        w(dma + 0x170, 0); // one rectangle
        for (unsigned off = 0x100; off <= 0x120; off += 16) {
            w(dma + off, 0);
            w(dma + off + 4, 0);
            w(dma + off + 8, size);
        }
        w(dma + 0x38, 1u << 31); // pixel extension override
        w(lm, 0);
        w(lm + 4, size);
        w(lm + 8, 0);
        w(lm + 0x10, 0);
        w(lm + 0x24, 0xff0000); // opaque stage 0
        w(lm + 0x20, 0x400);
    }
    void timing(const Timing &t) {
        // dpu_encoder_phys_vid: move both front porches into the back
        // porches before halving all horizontal values for wide bus.
        const unsigned ht = t.htotal / 2, start = ht - t.width / 2;
        const unsigned h = (ht - 1) << 16 | start;
        const unsigned v = (t.vtotal - t.height) * ht + start;
        w(intf + 0x25c, (oldMux & ~15u) | 2); // PP2
        w(intf + 0x08, ht << 16 | (t.hsync / 2));
        w(intf + 0x0c, t.vtotal * ht);
        w(intf + 0x14, t.vsync * ht);
        w(intf + 0x1c, v);
        w(intf + 0x24, t.vtotal * ht - 1);
        w(intf + 0x2c, v);
        w(intf + 0x34, v + t.height * ht - 1);
        w(intf + 0x3c, h);
        w(intf + 0x40, h);
        for (unsigned off = 0x44; off <= 0x50; off += 4) w(intf + off, 0);
        w(intf + 0xa8, 3);
        w(intf + 0x04, 3u << 29);
        w(intf + 0x90, 0x2100);
        w(intf + 0x60, 0x11);
        w(intf + 0x64, h);
        w(intf + 0x68, 0);
    }
    bool start(const Timing &t, unsigned address) {
        if (owned || !fits(address, t.width * t.height * 4) || !available()) return false;
        oldTop = r(ctl + 0x14);
        oldMux = r(intf + 0x25c);
        owned = true;
        plane(t, address);
        timing(t);
        w(ctl + 0x14, 15u << 28); // independent video CTL group
        w(ctl + 0xf4, 1);
        w(ctl + 0x134, 1);
        w(ctl + 0xfc, 4); // FETCH_PIPE_ACTIVE, DMA2
        w(ctl + 0x08, 1u << 24); // LM2 border
        w(ctl + 0x48, 0);
        w(ctl + 0x78, 2); // DMA2 rect 0 in CTL_LAYER_EXT2(LM2)
        w(ctl + 0xa8, 0);
        w(ctl + 0x110, 1); // INTF0
        w(ctl + 0x128, 1); // DP0
        w(ctl + 0x18, all);
        w(ctl + 0x1c, 1);
        w(intf, 1);
        return true;
    }
    bool latch(bool stopping = false) {
        const unsigned first = r(intf + 0xac);
        for (unsigned i = 0; i < 75; ++i) {
            if (!stopping && io.cancelled()) return false;
            const auto delta = r(intf + 0xac) - first;
            if (delta >= (stopping ? 2u : 1u) && delta <= 8 && !r(ctl + 0x18)) return true;
            io.delay(1000);
        }
        return false;
    }
    bool flip(const Timing &t, unsigned address) {
        if (!owned || io.cancelled() || !fits(address, t.width * t.height * 4) ||
            r(ctl + 0x18) || r(ctl + 0xf4) != 1 || r(ctl + 0xfc) != 4 || r(ctl0 + 0xf4) != 6) return false;
        w(dma + 0x14, address);
        w(ctl + 0x18, dmaFlush);
        return latch();
    }
    bool stop() {
        if (!owned) return true;
        if (r(ctl + 0xf4) != 1 || (r(intf + 0x25c) & 15) != 2) return false;
        // Drop the fetch and stage while INTF0 still supplies the trigger.
        // On timeout the caller retains both buffers and the parent clocks.
        w(dma + 0x38, (1u << 31) | (1u << 22)); // opaque black
        w(ctl + 0x78, 0);
        w(ctl + 0xfc, 0);
        w(ctl + 0x18, ctlFlush | lmFlush | dmaFlush);
        if (!latch(true) || r(ctl + 0xfc)) return false;
        w(intf, 0);
        for (unsigned i = 0; i < 60; ++i) {
            if (!(r(intf + 0x26c) & 1) && !(r(intf) & 1)) {
                w(dma + 0x14, 0);
                w(ctl + 8, 0);
                w(ctl + 0xf4, 0);
                w(ctl + 0x134, 0);
                w(ctl + 0x14, oldTop);
                w(intf + 0x25c, oldMux);
                owned = false;
                return true;
            }
            io.delay(1000);
        }
        return false;
    }
};

template<class Bus, class Desktop>
void run(Bus &io, Link<Bus> &link, Scan<Bus> &scan, Desktop &desktop, Mode selection, bool &sawHigh) {
    if (selection <= Mode::Detect || !link.begin()) return;
    // A dock with its display off must not hold the PHY on indefinitely.
    // If HPD rises after the budget, the worker starts a fresh session.
    for (unsigned i = 0; i < 20 && !io.cancelled() && !(sample(Event) & kHpd); ++i) io.pause(500);
    if (io.cancelled() || !(sample(Event) & kHpd)) return;
    sawHigh = true;
    if (!link.discover()) return;
    if (selection == Mode::Aux) {
        stage(Phase::Probed);
        return;
    }
    const bool copy = selection == Mode::Mirror;
    if (copy) {
        stage(Phase::Busy);
        if (!io.identity() || !scan.available()) return;
        stage(Phase::Buffer);
        if (!desktop.source()) return;
    }
    const Timing *chosen = nullptr;
    const Timing *choices[] = {&full, &hd};
    for (const Timing *t : choices) {
        if (!link.train(*t)) continue;
        if (copy && !desktop.reserve(*t)) {stage(Phase::Buffer); continue;}
        chosen = t;
        break;
    }
    if (!chosen || io.cancelled()) return;
    const auto &t = *chosen;
    if (copy) {
        stage(Phase::Buffer);
        if (!desktop.draw(io, t, 0)) return;
    }
    if (!link.configure(t, !copy)) return;
    if (copy) {
        stage(Phase::Scan);
        if (!io.identity() || !scan.start(t, desktop.buffers[0].pa)) return;
        desktop.front = 0;
    }
    stage(Phase::Timing);
    if (!link.video()) return;
    if (copy && !scan.latch()) {stage(Phase::Scan); return;}
    unsigned seen = io.irq(), idle = 0;
    if (!link.healthy()) {stage(Phase::Training); return;}
    publish(Width, t.width);
    publish(Height, t.height);
    publish(Frames, 1);
    stage(copy ? Phase::Mirror : Phase::Pattern);
    while (!io.cancelled()) {
        io.pause(copy ? (t.height == 720 ? 16 : 33) : 500);
        if (io.cancelled()) break;
        const unsigned irq = io.irq();
        if (seen != irq) {
            seen = irq;
            if (!link.settle()) {stage(Phase::Training); return;}
        }
        if (!copy) continue;
        // Retirement may run before the GPU updates GOP. Sample again on
        // the transfer callback, even if the client then goes idle. This
        // is a dirty hint, not proof of a successful copy or hardware latch.
        if (desktop.generation == io.copyCount() && ++idle < 15) continue;
        idle = 0;
        const unsigned next = desktop.front ^ 1;
        if (!desktop.draw(io, t, next)) {stage(Phase::Buffer); return;}
        if (!scan.flip(t, desktop.buffers[next].pa)) {stage(Phase::Scan); return;}
        desktop.front = next;
        publish(Frames, sample(Frames) + 1);
    }
}
} // namespace liuqin_dp
