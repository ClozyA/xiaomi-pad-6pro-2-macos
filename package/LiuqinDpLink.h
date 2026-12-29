// SPDX-License-Identifier: BSD-2-Clause-Patent
// Copyright (c) 2026, UniXNU contributors. See LICENSE.
// Polled SST protocol adapted from UniXNU-sheng ShengDp.cpp & ShengDpCore.h.
// The SM8475 clocks, 4 nm PLL, lane routing and DPU are board-specific.
// See docs/USB-DP.md for sources. Bus is shared with the host simulator.
#pragma once
#include "LiuqinDp.h"
#include "LiuqinQmpDpTables.h"

namespace liuqin_dp {
enum Block { Cc, Qmp, Tx, Mdp };
inline void stage(Phase phase) { publish(Stage, unsigned(phase)); }

struct Timing {
    unsigned vic, width, height, htotal, vtotal, hfront, hsync, vfront, vsync;
    unsigned pixel, rate, tu, valid, delay;
    unsigned hstart() const {return htotal - width - hfront;}
    unsigned vstart() const {return vtotal - height - vfront;}
    unsigned mvid() const {return unsigned((32768ull * pixel + rate / 2) / rate);}
};
// CTA 60 Hz RGB, positive sync, 8 bpc. These two exact TU ratios need
// no boundary modulation. Delay and TU checked with sheng_dp_calc_tu.
constexpr Timing hd   = {4,  1280, 720,  1650, 750,  110, 40, 5, 5, 74250,  162000, 32, 22, 19};
constexpr Timing full = {16, 1920, 1080, 2200, 1125, 88,  44, 4, 5, 148500, 270000, 40, 33, 15};

inline bool checksum(const uint8_t *block) {
    unsigned sum = 0;
    for (unsigned i = 0; i < 128; ++i) sum += block[i];
    return !(sum & 255);
}
inline bool detailed(const uint8_t *p, const Timing &t) {
    auto join = [](unsigned lo, unsigned hi) {return lo + ((hi & 15) << 8);};
    return (p[17] & 0x9e) == 0x1e && (p[0] + p[1] * 256u) * 10 == t.pixel &&
        join(p[2], p[4] >> 4) == t.width && join(p[3], p[4]) == t.htotal - t.width &&
        join(p[5], p[7] >> 4) == t.height && join(p[6], p[7]) == t.vtotal - t.height &&
        !p[11] && p[8] == t.hfront && p[9] == t.hsync &&
        p[10] == ((t.vfront << 4) | t.vsync);
}
// A checksum alone isn't enough. Accept a named VIC or an exact detailed
// timing, never only a matching active area, range descriptor or 4:2:0 mode.
inline unsigned advertised(const uint8_t *base, const uint8_t *extension) {
    const uint8_t header[] = {0, 255, 255, 255, 255, 255, 255, 0};
    if (__builtin_memcmp(base, header, 8) || !checksum(base) || base[18] != 1 || !(base[20] & 128)) return 0;
    unsigned found = 0;
    auto descriptors = [&](const uint8_t *block, unsigned start) {
        for (unsigned i = start; i + 18 <= 127; i += 18) {
            if (detailed(block + i, hd)) found |= 1;
            if (detailed(block + i, full)) found |= 2;
        }
    };
    descriptors(base, 54);
    if (!base[126] || !extension || !checksum(extension) || extension[0] != 2) return found;
    const unsigned end = extension[2];
    if (end < 4 || end > 127) return found;
    unsigned video = 0;
    for (unsigned i = 4; i < end;) {
        const unsigned tag = extension[i++], len = tag & 31;
        if (i + len > end) return found;
        if ((tag >> 5) == 2) for (unsigned j = i; j < i + len; ++j) {
            const unsigned vic = extension[j] & 127;
            if (vic == hd.vic) video |= 1;
            if (vic == full.vic) video |= 2;
        }
        i += len;
    }
    descriptors(extension, end);
    return found | video;
}

template<class Bus>
struct Link {
    Bus &io;
    bool reverse;
    uint8_t caps[16] = {};
    unsigned modes = 0, currentRate = 0;
    // dispcc-sm8450.c, DPTX0 only. The internal panel owns GDSC and AHB.
    static constexpr unsigned auxRcg = 0x81ec, linkRcg = 0x819c, pixelRcg = 0x81bc;
    static constexpr unsigned auxGate = 0x8058, linkGate = 0x8040, intfGate = 0x8048, pixelGate = 0x8050;
    static constexpr unsigned phy = 0x2a00, pll = 0x2000;
    unsigned saved[6] = {};
    bool claimed = false, powered = false, linked = false, streaming = false;

    uint32_t r(Block b, unsigned off) {return io.read(b, off);}
    void w(Block b, unsigned off, uint32_t v) {io.write(b, off, v);}
    void update(Block b, unsigned off, unsigned clear, unsigned set) {w(b, off, (r(b, off) & ~clear) | set);}
    void dp(unsigned off, unsigned v) {w(Tx, off, v);}
    void q(unsigned off, unsigned v) {w(Qmp, off, v);}
    bool wait(Block b, unsigned off, unsigned mask, unsigned value, unsigned count, bool stopping = false) {
        for (unsigned i = 0; i < count; ++i) {
            if (!stopping && io.cancelled()) return false;
            const auto word = r(b, off);
            if (word != ~0u && (word & mask) == value) return true;
            io.delay(50);
        }
        return false;
    }
    bool gate(unsigned off, bool on) {
        update(Cc, off, 1, unsigned(on));
        return wait(Cc, off, 0x80000001u, on ? 1 : 0x80000000u, 40, !on);
    }
    bool source(unsigned off, unsigned cfg, bool stopping = false) {
        w(Cc, off + 4, cfg);
        update(Cc, off, 0, 1);
        return wait(Cc, off, 1, 0, 40, stopping);
    }
    bool available() {
        const unsigned power = r(Cc, 0x9000);
        if (power == ~0u || !(power >> 31) || (r(Cc, 0x80a4) >> 31)) return false;
        for (unsigned off = linkGate; off <= auxGate; off += 8)
            if ((r(Cc, off) & 0x80000001u) != 0x80000000u) return false;
        return true;
    }
    bool begin() {
        stage(Phase::Clock);
        if (!available() || io.cancelled()) return false;
        saved[0] = r(Cc, auxRcg + 4);
        saved[1] = r(Cc, linkRcg + 4);
        for (unsigned i = 0; i < 4; ++i) saved[2 + i] = r(Cc, pixelRcg + 4 + 4 * i);
        claimed = true;
        if (!source(auxRcg, 0) || !gate(auxGate, true)) return false;
        // Only the DPTX0 AHB software/PHY resets, never an MDSS reset.
        const auto version = r(Tx, 0);
        if (!version || version == ~0u) return false;
        update(Tx, 0x10, 0, 1);
        io.delay(1000);
        update(Tx, 0x10, 1, 0);
        update(Tx, 0x14, 0, 5);
        io.delay(1000);
        update(Tx, 0x14, 5, 0);
        stage(Phase::Phy);
        powered = true;
        update(Qmp, 0x08, 0, 1);
        update(Qmp, 0x1c, 0, 15);
        q(0x10, reverse ? 3 : 2);
        q(0x00, 3);
        update(Qmp, 0x1c, 15, 2);
        update(Qmp, 0x0c, 3, 0);
        update(Qmp, 0x04, 1, 0);
        update(Qmp, 0x1c40, 0, 1);
        q(phy + 0x18, 0x67);
        q(pll + 0xdc, 0x17);
        const uint8_t aux[] = {0, 0x13, 0xa4, 0, 0x0a, 0x26, 0x0a, 3, 0xb7, 3};
        for (unsigned i = 0; i < sizeof aux; ++i) q(phy + 0x20 + i * 4, aux[i]);
        q(phy + 0x54, 0x1f);
        // This dock can wait for the PHY before asserting HPD.
        if (!power(hd.rate)) return false;
        stage(Phase::Aux);
        dp(0x20, 0);
        dp(0x24, 0);
        dp(0x20c, 0);
        dp(0x218, 0x10013);
        dp(0x21c, 0x03e800fa);
        dp(0x220, 0x01f407d0);
        dp(0x200, 1);
        dp(0x23c, 0xffff);
        dp(0x240, 0xffff);
        resetAux();
        return true;
    }

    bool swing(unsigned v, unsigned p) {
        if (v > 3 || p > 3 || v + p > 3) return false;
        for (unsigned tx = 0x2200; tx <= 0x2600; tx += 0x400) {
            q(tx + 0x14, kLiuqinDpSwingHbrRbr[v][p] | 0x20);
            q(tx + 0x0c, kLiuqinDpPreHbrRbr[v][p] | 0x20);
        }
        return true;
    }
    bool power(unsigned rate) {
        if (io.cancelled() || (rate != hd.rate && rate != full.rate)) return false;
        stage(Phase::Phy);
        q(phy + 0x10, 0);
        q(phy + 0x18, 0x67);
        io.delay(200);
        for (const auto &a : kLiuqinQmpV6DpSerdes) q(pll + a.off, a.val);
        for (const auto &a : rate == hd.rate ? kLiuqinQmpV6DpSerdesRbr : kLiuqinQmpV6DpSerdesHbr)
            q(pll + a.off, a.val);
        for (const auto &a : kLiuqinQmpV6DpTx) {
            q(0x2200 + a.off, a.val);
            q(0x2600 + a.off, a.val);
        }
        q(phy + 0x14, 15);
        q(phy + 0x18, reverse ? 0x6d : 0x75);
        q(phy + 0x1c, reverse ? 0x4c : 0x5c);
        q(phy + 0x78, 5);
        q(phy + 0x9c, 5);
        q(phy + 0x70, 1);
        q(phy + 0x10, 1);
        q(phy + 0x10, 5);
        q(phy + 0x10, 1);
        q(phy + 0x10, 9);
        q(pll + 0x118, 0x20);
        if (!wait(Qmp, pll + 0x1f8, 1, 1, 220) || !wait(Qmp, pll + 0x1d0, 3, 3, 220)) return false;
        q(phy + 0x10, 0x19);
        if (!wait(Qmp, phy + 0xe4, 3, 3, 220)) return false;
        stage(Phase::Clock);
        if (!source(linkRcg, 1u << 8) || !gate(linkGate, true) || !gate(intfGate, true)) return false;
        linked = true;
        stage(Phase::Phy);
        for (unsigned tx = 0x2200; tx <= 0x2600; tx += 0x400) {
            q(tx + 0x58, 0x10);
            q(tx + 0x54, (tx == 0x2200) == reverse ? 0x3f : 0x15);
        }
        q(phy + 0x10, 0x18);
        io.delay(2000);
        q(phy + 0x10, 0x19);
        if (!wait(Qmp, phy + 0xe4, 2, 2, 220)) return false;
        q(0x225c, 0x0a);
        q(0x265c, 0x0a);
        currentRate = rate;
        return swing(0, 0);
    }

    void resetAux() {
        dp(0x230, 2);
        io.delay(1000);
        dp(0x230, 1);
    }
    enum Result { Ok, Defer, Fault };
    Result transaction(unsigned address, bool read, uint8_t *buf, unsigned n, bool i2c) {
        if (!buf || !n || n > 16 || address >= (1u << 20) || io.cancelled()) return Fault;
        // Interrupt enable bits remain clear. Status bits are spaced by 3,
        // acknowledgments are adjacent. Do not acknowledge unrelated events.
        constexpr unsigned done = 1u << 3, defer = (1u << 12) | (1u << 21);
        constexpr unsigned fatal = (1u << 6) | (1u << 9) | (1u << 15) | (1u << 18) | (1u << 27);
        constexpr unsigned mask = done | defer | fatal;
        if (auto stale = r(Tx, 0x20) & mask) dp(0x20, stale << 1);
        dp(0x234, 0x80000000u | ((address >> 16 | (read ? 16 : 0)) << 8));
        dp(0x234, address & 0xff00);
        dp(0x234, (address & 255) << 8);
        dp(0x234, (n - 1) << 8);
        if (!read) for (unsigned i = 0; i < n; ++i) dp(0x234, unsigned(buf[i]) << 8);
        dp(0x238, 0);
        (void)r(Qmp, phy + 0xe0);
        q(phy + 0x58, 0x1f);
        q(phy + 0x58, 0x9f);
        q(phy + 0x58, 0);
        // The EDID offset write uses MOT. Its 16-byte read sends STOP.
        dp(0x238, 0x200 | (i2c ? (read ? 0x100 : 0x900) : 0));
        unsigned status = 0;
        for (unsigned i = 0; i < 500 && !io.cancelled(); ++i) {
            status = r(Tx, 0x20) & mask;
            if (status) break;
            io.delay(20);
        }
        publish(AuxStatus, status);
        if (status) dp(0x20, status << 1);
        dp(0x238, 0);
        if (!status || (status & fatal)) {resetAux(); return Fault;}
        if (status & defer) return Defer;
        if (read) {
            dp(0x234, 0x80000001u);
            (void)r(Tx, 0x234); // reply header
            for (unsigned i = 0; i < n; ++i) {
                const auto value = r(Tx, 0x234);
                if (((value >> 16) & 255) != i) return Fault;
                buf[i] = uint8_t(value >> 8);
            }
        }
        return Ok;
    }
    bool transfer(unsigned address, bool read, uint8_t *buf, unsigned n, bool i2c = false) {
        for (unsigned i = 0; i < 7 && !io.cancelled(); ++i) {
            const Result e = transaction(address, read, buf, n, i2c);
            if (e != Defer) return e == Ok;
            io.delay(1000);
        }
        return false;
    }
    bool put(unsigned addr, uint8_t v) {return transfer(addr, false, &v, 1);}
    bool edid(unsigned block, uint8_t *data) {
        for (unsigned pos = 0; pos < 128; pos += 16) {
            uint8_t offset = uint8_t(block * 128 + pos);
            bool got = false;
            for (unsigned attempt = 0; attempt < 3 && !io.cancelled(); ++attempt) {
                if (transfer(0x50, false, &offset, 1, true) &&
                    transfer(0x50, true, data + pos, 16, true)) {got = true; break;}
                io.delay(2000);
            }
            if (!got) return false;
        }
        return checksum(data);
    }
    bool discover() {
        stage(Phase::Dpcd);
        const unsigned cal[] = {0x13, 0x13, 0x23, 0x1d, 0x20};
        bool got = false;
        for (unsigned i = 0; i < 5 && !io.cancelled(); ++i) {
            if (i) io.delay(100000);
            if (io.cancelled()) return false;
            q(phy + 0x24, cal[i]);
            if (transfer(0, true, caps, sizeof caps)) {got = true; break;}
        }
        if (!got || caps[0] < 0x10 || caps[0] > 0x20) return false;
        if (caps[0] >= 0x11) {
            if (!put(0x600, 1)) return false; // D0
            io.delay(2000);
        }
        stage(Phase::Edid);
        uint8_t base[128], ext[128];
        if (!edid(0, base)) return false;
        modes = advertised(base, base[126] && edid(1, ext) ? ext : nullptr);
        publish(EdidModes, modes);
        const unsigned lanes = caps[2] & 31;
        if ((lanes != 2 && lanes != 4) || (caps[1] != 6 && caps[1] != 10 &&
            caps[1] != 20 && caps[1] != 30) || (caps[14] & 127) > 4) modes = 0;
        if (caps[1] < 10) modes &= 1;
        if (!modes) {stage(Phase::Unsupported); return false;}
        return true;
    }
    bool status(uint8_t *s) {
        if (!transfer(0x202, true, s, 6)) return false;
        publish(LinkStatus, read32(s));
        return true;
    }
    static bool equalized(const uint8_t *s) {return (s[0] & 0x77) == 0x77 && (s[2] & 1);}
    bool healthy() {
        uint8_t s[6];
        if (!status(s) || !equalized(s) || s[0] == 0xff) return false;
        const unsigned ready = r(Tx, 0x440);
        return ready != ~0u && (ready & 1);
    }
    // A bridge may pulse HPD while changing downstream modes. Allow a
    // bounded recovery on the existing link, without a second PLL reset.
    bool settle() {
        for (unsigned i = 0; i <= 30 && !io.cancelled(); ++i) {
            if (healthy()) return true;
            if (i != 30 && !io.cancelled()) io.delay(50000);
        }
        return false;
    }
    bool trainPattern(unsigned pattern, unsigned &v, unsigned &p) {
        dp(0x404, 0);
        dp(0x404, 1u << (pattern - 1));
        const unsigned ready = 1u << (pattern + 2);
        if (!wait(Tx, 0x440, ready, ready, 200) || !put(0x102, uint8_t(pattern | 0x20))) return false;
        const unsigned interval = caps[14] & 127;
        const bool cr = pattern == 1;
        for (unsigned tries = 0, same = 0; tries < (cr ? 10u : 5u) && !io.cancelled(); ++tries) {
            if (!swing(v, p)) return false;
            const auto level = uint8_t(v | p << 3 | (v == 3 ? 4 : 0) | (p == 3 ? 32 : 0));
            uint8_t levels[] = {level, level}, s[6];
            if (!transfer(0x103, false, levels, 2)) return false;
            io.delay(interval ? interval * 4000 : 1000);
            if (!status(s)) return false;
            const bool recovered = (s[0] & 0x11) == 0x11;
            if (cr ? recovered : equalized(s)) return true;
            if ((cr && v == 3) || (!cr && !recovered)) return false;
            const unsigned a = s[4] & 15, b = s[4] >> 4;
            auto max2 = [](unsigned x, unsigned y) {return x > y ? x : y;};
            const unsigned next = max2(a & 3, b & 3);
            same = (next == v) ? same + 1 : 0;
            if (same == 5) return false;
            v = next;
            p = max2(a >> 2, b >> 2);
            if (p > 3 - v) p = 3 - v;
        }
        return false;
    }
    bool train(const Timing &t) {
        if (io.cancelled() || !(modes & (t.vic == hd.vic ? 1 : 2))) return false;
        if (t.rate != currentRate || !linked) {
            stage(Phase::Clock);
            if (!unclock() || !power(t.rate)) return false;
        }
        stage(Phase::Training);
        publish(LinkRate, t.rate);
        publish(Lanes, 2);
        dp(0x438, 0xe4); // one-to-one, orientation via QMP
        dp(0x454, 0x2000);
        dp(0x580, 0);
        dp(0x408, 0x4117 | (caps[2] & 128 ? 0x40 : 0));
        dp(0x42c, 0x21);
        update(Tx, 0x444, ~0xfe0u, 8);
        const unsigned control = 1u << 25;
        dp(0x400, control);
        dp(0x400, control | 2);
        dp(0x400, control);
        dp(0x400, control | 1);
        uint8_t cfg[] = {uint8_t(t.rate / 27000), uint8_t(2 | (caps[2] & 128))};
        if (!transfer(0x100, false, cfg, 2) || !put(0x107, 0) || !put(0x108, 1)) return false;
        unsigned v = 0, p = 0;
        const bool ok = trainPattern(1, v, p) && trainPattern(2, v, p);
        dp(0x404, 0);
        return put(0x102, 0) && ok;
    }

    bool configure(const Timing &t, bool pattern) {
        stage(Phase::Timing);
        if (!linked || io.cancelled()) return false;
        // Pixel0 RCG uses DP0 VCO_DIV (link bit rate / 2) and pclk/2.
        // Both exact ratios fit in the low 16 bits. HID = 0, dual edge.
        unsigned m = t.pixel / 2, n = t.rate * 5, a = m, b = n;
        while (b) {const auto tmp = a % b; a = b; b = tmp;}
        m /= a;
        n /= a;
        w(Cc, pixelRcg + 8, m);
        w(Cc, pixelRcg + 12, ~(n - m) & 0xffff);
        w(Cc, pixelRcg + 16, ~n & 0xffff);
        if (!source(pixelRcg, 0x2200) || !gate(pixelGate, true)) return false;
        streaming = true;
        dp(0x107c, 0); // DSC off
        dp(0x410, t.mvid());
        dp(0x418, 32768);
        dp(0x41c, t.vtotal << 16 | t.htotal);
        dp(0x420, t.vstart() << 16 | t.hstart());
        dp(0x424, t.vsync << 16 | t.hsync);
        dp(0x428, t.height << 16 | t.width);
        dp(0x430, t.delay << 16 | t.valid);
        dp(0x44c, t.tu - 1);
        dp(0x434, 0);
        dp(0x1088, 0); // SST
        update(Tx, 0x1014, 0, 1u << 4);
        if (pattern) {
            // P0's internal generator halves only hactive, unlike DPU INTF0.
            const auto ht = t.htotal - t.width / 2;
            dp(0x1018, ht << 16 | t.hsync);
            dp(0x101c, ht * t.vtotal);
            dp(0x1020, 0);
            dp(0x1024, t.vsync * ht);
            dp(0x1028, 0);
            dp(0x102c, t.vstart() * ht + t.hstart());
            dp(0x1030, 0);
            dp(0x1034, (t.vtotal - t.vfront) * ht - 1 - t.hfront);
            for (unsigned off = 0x1038; off <= 0x1048; off += 4) dp(off, 0);
            dp(0x104c, (ht - t.hfront - 1) << 16 | t.hstart());
            dp(0x1050, 0);
            dp(0x1058, 0);
            dp(0x1064, 5); // RGB, 8 bpc
        }
        dp(0x1060, pattern ? 0x100 : 0);
        dp(0x1000, unsigned(pattern));
        dp(0x1010, 0x100 | unsigned(pattern));
        return true;
    }
    bool video() {
        if (!streaming || io.cancelled()) return false;
        dp(0x404, 0);
        io.delay(200);
        dp(0x404, 0x80);
        return wait(Tx, 0x440, 1, 1, 1000);
    }
    // Always park consumers before resetting or dropping their parent PLL.
    bool unclock() {
        if (linked) {
            dp(0x404, 0x100);
            io.delay(2000);
            update(Tx, 0x400, 1, 0);
            dp(0x404, 0);
        }
        if (streaming) {
            dp(0x1010, 0);
            dp(0x1000, 0);
            dp(0x1060, 0);
            streaming = false;
        }
        if (!gate(pixelGate, false) || !gate(intfGate, false) || !gate(linkGate, false)) return false;
        linked = false;
        currentRate = 0;
        return source(pixelRcg, 0, true) && source(linkRcg, 0, true);
    }
    bool end() {
        if (!claimed) return true;
        if (powered) {
            if (!unclock()) return false;
            dp(0x238, 0);
            dp(0x230, 0);
            dp(0x200, 0);
            q(phy + 0x10, 0);
            io.delay(100);
            q(phy + 0x18, 2);
            update(Qmp, 0x1c40, 1, 0);
            update(Qmp, 0x08, 1, 0);
            powered = false;
        }
        if (!gate(auxGate, false)) return false;
        for (unsigned i = 1; i < 4; ++i) w(Cc, pixelRcg + 4 + 4 * i, saved[2 + i]);
        if (!source(auxRcg, saved[0], true) || !source(linkRcg, saved[1], true) ||
            !source(pixelRcg, saved[2], true)) return false;
        claimed = false;
        return true;
    }
};
} // namespace liuqin_dp
