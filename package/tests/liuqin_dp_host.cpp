// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "LiuqinDpScan.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace liuqin_dp {uint32_t stats[Count];}
using namespace liuqin_dp;

static void policy() {
    const std::string args = "dpu-scanout=0 usb=1 usb-dp=";
    assert(mode(nullptr) == Mode::Off);
    assert(mode("usb=1 usb-dp=mirror") == Mode::Off);
    assert(mode("usb=4 usb-dp=mirror dpu-scanout=0") == Mode::Off);
    assert(mode("usb=1 dpu-scanout=1 usb-dp=mirror") == Mode::Off);
    assert(mode("usb=1 dpu-scanout=0") == Mode::Off);
    assert(mode((args + "detect").c_str()) == Mode::Detect);
    assert(mode((args + "aux").c_str()) == Mode::Aux);
    assert(mode((args + "pattern").c_str()) == Mode::Pattern);
    assert(mode((args + "mirror").c_str()) == Mode::Mirror);
    for (const auto *bad : {"s", "=1", " usb=4", " usb=1", " usb-host=1", " usb-back=1", " usb-dp=aux",
                            " dpu=2", " dpu-scanout=0", " dpu-scanout=1", " usb-dp", " usb-dp=mirror"})
        assert(mode((args + "mirror" + bad).c_str()) == Mode::Off);
    Pan p{};
    uint8_t out[24]{}, in[32]{};
    assert(p.send(out) == 24 && read32(out) == 32780 && read32(out + 8) == 0x15 && read32(out + 12) == 16);
    assert(!p.send(out));
    put32(in, kOwner);
    put32(in + 4, 2);
    put32(in + 8, 0xff010016u);
    in[13] = 1;
    in[20] = 4 | 0xc0;
    for (unsigned i = 0; i < 32; ++i) assert(!p.receive(in, i, out) && !p.notifications);
    in[12] = 2;
    assert(!p.receive(in, 32, out) && !p.notifications);
    in[12] = 0;
    assert(!p.receive(in, 32, out) && p.notifications == 1 && p.pending == 1);
    assert(p.event == (2 | 64 | kHpd | kIrq));
    uint8_t ack[16]{};
    put32(ack, kOwner);
    put32(ack + 4, 1);
    put32(ack + 8, 0x15);
    assert(p.receive(ack, 16, out) == 24 && read32(out + 12) == 17 && !read32(out + 16));
    assert(p.sent == kAck && !p.pending && !p.receive(ack, 12, out) && !p.sent);
    in[13] = 2;
    assert(p.receive(in, 32, out) == 24 && !p.event);
    assert(p.expire(out) == 24 && p.expire(out) == 24 && !p.expire(out) && !p.sent);
    in[13] = 0;
    put32(in + 8, kNotify);
    assert(p.receive(in, 32, out) == 24 && !p.event); // non-DP still gets PAN_ACK
    p = {};
    assert(p.send(out) && p.expire(out) && p.expire(out) && !p.expire(out) && !p.send(out));
    assert(!p.enabled && p.errors == 3);
    for (unsigned pin = 0; pin < 64; ++pin) {
        in[20] = uint8_t(64 | pin);
        assert(bool(signal(0xff010016, in + 12)) == (pin >= 3 && pin <= 6));
    }
    const unsigned plug = 0x41, up = plug | kHpd, pulse = up | kIrq;
    assert(change(0, plug).restart && change(up, 0).restart);
    assert(!change(plug, up).restart && change(plug, up).wake);
    assert(change(up, plug).restart && change(up, up + 1).restart);
    assert(change(up, pulse).irq && !change(up, pulse).restart);
    assert(change(pulse, pulse).irq && change(pulse, pulse).wake && !change(pulse, pulse).restart);
    assert(!change(up, up).wake && !change(plug, plug | kIrq).irq);
    uint8_t mux[6] = {0x91, 0, 0, 0, 0x98, 0x18};
    unsigned writes = 0, failAt = 0;
    auto get = [&](unsigned reg, uint8_t &value) {value = mux[reg]; return true;};
    auto set = [&](unsigned reg, uint8_t value) {
        if (++writes == failAt) return false;
        assert(reg == 4 || (reg == 5 && !(mux[4] & 0x60)));
        mux[reg] = value;
        return true;
    };
    auto pause = [](unsigned us) {assert(us == 15 || us == 35);};
    assert(switchAux(1, 4, get, set, pause) && mux[4] == 0xf8 && mux[5] == 0x18);
    assert(switchAux(2, 6, get, set, pause) && mux[4] == 0xf8 && mux[5] == 0x78);
    assert(switchAux(1, 3, get, set, pause) && mux[4] == 0xe0 && !mux[5]);
    assert(switchAux(2, 5, get, set, pause) && mux[4] == 0xe0 && mux[5] == 0x60);
    assert(switchAux(0, 0, get, set, pause) && mux[4] == 0x98 && mux[5] == 0x18);
    failAt = writes + 3;
    assert(!switchAux(2, 4, get, set, pause) && mux[4] == 0x98 && mux[5] == 0x18);
    const auto before = writes;
    mux[4] |= 1;
    assert(!switchAux(2, 4, get, set, pause) && writes == before);
}

static void address() {
    uint32_t reg[0x6000 / 4]{};
    auto read = [&](unsigned off) {assert(off < sizeof reg); return reg[off / 4];};
    assert(!identity(read));
    reg[8] = 4;
    reg[9] = 4;
    reg[0x800 / 4] = 0x84022800;
    reg[0xc00 / 4] = 3;
    reg[0x100c / 4] = 1 << 16;
    reg[0x5000 / 4] = 0xe0;
    assert(identity(read));
    reg[0x5000 / 4] |= 1;
    assert(!identity(read)); // translated
    reg[0x5000 / 4] = 0xe0;
    reg[0x5058 / 4] = 2;
    assert(!identity(read)); // fault
    reg[0xc00 / 4] = 1 << 16;
    assert(identity(read));  // bypass
    reg[0x804 / 4] = 0x80002802;
    assert(!identity(read)); // ambiguous
    reg[0x804 / 4] = 0;
    reg[0x800 / 4] = 0x80002800;
    assert(!identity(read)); // SID 0x2802 missing
    assert(fits(0xffffc000, 16384) && !fits(0xffffc000, 16385));
    assert(!fits(1ull << 32, 16) && !fits(0x80000001, 16));
}

static void seal(uint8_t *data) {
    unsigned sum = 0;
    for (unsigned i = 0; i < 127; ++i) sum += data[i];
    data[127] = uint8_t(-sum);
}
static void monitor(uint8_t *b) {
    std::memset(b, 0, 256);
    std::memset(b + 1, 255, 6);
    b[18] = 1;
    b[19] = 4;
    b[20] = 0x80;
    b[126] = 1;
    seal(b);
    uint8_t *cta = b + 128;
    cta[0] = 2;
    cta[1] = 3;
    cta[2] = 7;
    cta[4] = 0x42;
    cta[5] = 4;
    cta[6] = 0x90;
    seal(cta);
}

static void timings() {
    uint8_t b[256];
    monitor(b);
    auto *cta = b + 128;
    assert(advertised(b, cta) == 3 && !advertised(b, nullptr));
    ++cta[127];
    assert(!advertised(b, cta));
    for (unsigned e = 0; e < 256; ++e) {
        cta[2] = uint8_t(e);
        seal(cta);
        assert(advertised(b, cta) == (e >= 7 && e <= 127 ? 3u : 0u));
    }
    monitor(b);
    const uint8_t dtd[] = {0x02,0x3a,0x80,0x18,0x71,0x38,0x2d,0x40,0x58,0x2c,0x45,0,0,0,0,0,0,0x1e};
    std::memcpy(b + 54, dtd, sizeof dtd);
    seal(b);
    assert(advertised(b, nullptr) == 2);
    b[71] |= 128;
    seal(b);
    assert(!advertised(b, nullptr));
    b[0] = 1;
    seal(b);
    assert(!advertised(b, cta));
    for (const auto &t : {hd, full}) {
        assert(t.htotal * t.vtotal * 60 == t.pixel * 1000);
        assert(t.tu * t.pixel * 3 == t.valid * t.rate * 2 && t.tu <= 64 && t.tu >= 32);
        assert(t.mvid() == (t.vic == 4 ? 15019u : 18022u));
    }
}

// Model side effects, not a second copy of the driver's control flow. Decode
// the FIFO exactly as a sink does, including I2C MOT and training status.
struct Device {
    std::vector<unsigned> regs[4];
    uint8_t edid[256], dpcd[0x601]{}, request[20]{}, reply[16]{};
    unsigned sent = 0, cursor = 0, offset = 0, transfers = 0, pauses = 0, irqs = 0;
    unsigned mdpWrites = 0, traffic = 0, attempts = 0, frameUs = 0, since = 0;
    unsigned timeout = 0, defer = 0, unplugAt = 0, clockFault = 0;
    unsigned settleWaits = 0, badReads = 0, settleReads = 0;
    bool cancel = false, ids = true, badIndex = false, failHbr = false;
    bool frozen = false, lockFail = false, loseIrq = false, delayHpd = false;
    bool noMonitor = false, unplugOnPulse = false, finalCopy = false;
    unsigned panelWaits = 0, readyAt = 0, stopAt = 0;
    bool invalidWrite = false;
    Device() {
        for (unsigned i = 0; i < Count; ++i) stats[i] = 0;
        publish(Event, kHpd | 0x41);
        for (auto &v : regs) v.resize(0x47000 / 4);
        reg(Cc, 0x9000) = 1u << 31;
        reg(Cc, 0x80a4) = 1;
        for (unsigned gate = 0x8040; gate <= 0x8058; gate += 8) reg(Cc, gate) = 1u << 31;
        reg(Cc, 0x81f0) = 0x80;
        reg(Cc, 0x81a0) = 0x81;
        reg(Cc, 0x81c0) = 0x82;
        reg(Qmp, 0x21f8) = 1;
        reg(Qmp, 0x21d0) = 3;
        reg(Qmp, 0x2ae4) = 3;
        reg(Tx, 0) = 0x10400000;
        reg(Mdp, 0) = 0x80050000;
        reg(Mdp, 0x150f4) = 6;
        reg(Mdp, 0x150fc) = 0x30000;
        reg(Mdp, 0x3425c) = 15;
        reg(Mdp, 0x3625c) = 1;
        reg(Mdp, 0x340ac) = 0xfffffffeu;
        monitor(edid);
        dpcd[0] = 0x14;
        dpcd[1] = 20;
        dpcd[2] = 0x84;
    }
    unsigned &reg(Block b, unsigned off) {
        const unsigned bound[] = {0xa000, 0x3000, 0x1800, 0x47000};
        assert(unsigned(b) < 4 && !(off & 3) && off < bound[b]);
        return regs[b][off / 4];
    }
    unsigned read(Block b, unsigned off) {
        if (b == Tx && off == 0x234) {
            if (cursor++ == 0) return 0;
            const unsigned i = cursor - 2;
            assert(i < 16);
            return ((i + badIndex) << 16) | (unsigned(reply[i]) << 8);
        }
        if (b == Qmp && off == 0x21f8 && lockFail) return 0;
        return reg(b, off);
    }
    void go(unsigned v) {
        ++transfers;
        assert(!cancel && sent >= 4);
        assert(!delayHpd || (sample(Event) & kHpd));
        const unsigned n = request[3] + 1;
        const bool input = request[0] & 16;
        const unsigned addr = ((request[0] & 15) << 16) | request[1] << 8 | request[2];
        assert(n <= 16 && sent == (input ? 4 : 4 + n));
        auto &isr = reg(Tx, 0x20);
        assert(!isr);
        if (transfers == unplugAt) {cancel = true; return;}
        if (timeout) {--timeout; isr = 1 << 9; return;}
        if (defer) {--defer; isr = 1 << 12; return;}
        if (v & 0x100) {
            assert(addr == 0x50);
            if (input) {
                assert(n == 16 && offset + n <= 256 && !(v & 0x800));
                std::memcpy(reply, edid + offset, n);
            } else {
                assert(n == 1 && (v & 0x800));
                offset = request[4];
            }
        } else {
            assert(addr + n <= sizeof dpcd);
            if (input && addr == 0x202) {
                std::memset(reply, 0, 6);
                const unsigned pattern = dpcd[0x102] & 3;
                assert(n == 6 && dpcd[0x101] == 0x82 && dpcd[0x108] == 1);
                if (!pattern && irqs && ++settleReads <= badReads) {
                    isr = 1 << 9;
                    return;
                }
                if (pattern == 1 && dpcd[0x103] == 0) reply[4] = 0x11;
                else if (!(failHbr && dpcd[0x100] == 10) && !(loseIrq && irqs)) {
                    reply[0] = pattern == 1 ? 0x11 : 0x77;
                    reply[2] = 1;
                }
            } else if (input) std::memcpy(reply, dpcd + addr, n);
            else {
                if (addr == 0x100) ++attempts;
                std::memcpy(dpcd + addr, request + 4, n);
            }
        }
        isr = 8;
    }
    void write(Block b, unsigned off, unsigned v) {
        ++traffic;
        auto &word = reg(b, off);
        if (b == Mdp) {
            ++mdpWrites;
            if (!((off >= 0x16000 && off < 0x16204) || (off >= 0x28000 && off < 0x2832c) ||
                  (off >= 0x34000 && off < 0x34280) || (off >= 0x46000 && off < 0x46320)))
                invalidWrite = true;
            if (off == 0x34000) reg(b, 0x3426c) = v;
            if (off == 0x28014 && v) assert(v == 0xc1000000 || v == 0xc2000000);
        } else if (b == Cc) {
            assert(off != 0x9000 && off != 0x80a4);
            if (off >= 0x8040 && off <= 0x8058 && off != clockFault)
                v = v & 1 ? 1u : 0x80000000u;
            if ((off == 0x819c || off == 0x81bc || off == 0x81ec) && off != clockFault) v &= ~1u;
        } else if (b == Tx) {
            if (off == 0x20) {word &= ~(v >> 1); return;}
            if (off == 0x234) {
                if (v & 1) {cursor = 0; return;}
                if (v >> 31) sent = 0;
                assert(sent < sizeof request);
                request[sent++] = uint8_t(v >> 8);
            }
            if (off == 0x238 && (v & 0x200)) go(v);
            if (off == 0x404) reg(b, 0x440) = v == 0x80 ? 1 : v << 3;
        } else if (b == Qmp && off == 0x2a10 && !v) {
            assert(!(reg(Cc, 0x8040) & 1) && !(reg(Cc, 0x8050) & 1));
        }
        word = v;
    }
    bool identity() {return ids;}
    unsigned irq() const {return irqs;}
    unsigned copyCount() const {return finalCopy ? unsigned(pauses >= 3) : pauses + 1;}
    bool panelReady() const {return panelWaits >= readyAt;}
    bool cancelled() const {return cancel;}
    void delay(unsigned us) {
        since += us;
        if (us == 50000 && ++settleWaits == 1 && unplugOnPulse) cancel = true;
        if (!frozen && reg(Mdp, 0x34000)) {
            frameUs += us;
            if (frameUs >= 16667) {
                frameUs %= 16667;
                ++reg(Mdp, 0x340ac);
                reg(Mdp, 0x16018) = 0;
            }
        }
    }
    void pause(unsigned ms) {
        delay(ms * 1000);
        if (ms == 100) {
            assert(!traffic && !mdpWrites && panelWaits < 200);
            if (++panelWaits == stopAt) cancel = true;
            return;
        }
        if (noMonitor) {assert(ms == 500 && ++pauses <= 20); return;}
        if (delayHpd && !pauses) publish(Event, 0x41 | kHpd);
        if (++pauses == 2) ++irqs;
        if (pauses == 5) cancel = true;
        assert(pauses <= 5);
    }
};

struct Screen {
    struct Entry {unsigned pa;};
    Entry buffers[2] = {{0xc1000000}, {0xc2000000}};
    unsigned generation = 0, front = 0, draws = 0;
    bool refuseFull = false, noPanel = false;
    bool source() {return !noPanel;}
    bool reserve(const Timing &t) {return !refuseFull || t.height == 720;}
    bool draw(Device &io, const Timing &, unsigned index) {
        assert(!draws || index != front);
        generation = io.copyCount();
        ++draws;
        return !io.cancelled();
    }
};
struct Fixture {
    Device bus;
    Link<Device> link{bus, false};
    Scan<Device> scan{bus};
    Screen desk;
    bool sawHigh = false;
    void test(Mode m) {
        if (waitForPanel(bus, m)) run(bus, link, scan, desk, m, sawHigh);
    }
    void end() {
        assert(scan.stop());
        assert(link.end());
        assert(!bus.invalidWrite && bus.reg(Mdp, 0x150f4) == 6 && bus.reg(Mdp, 0x150fc) == 0x30000);
        assert(!bus.reg(Mdp, 0x160fc) && !bus.reg(Mdp, 0x34000) && bus.reg(Mdp, 0x3425c) == 15);
        for (unsigned gate = 0x8040; gate <= 0x8058; gate += 8) assert(bus.reg(Cc, gate) == 0x80000000u);
        assert(bus.reg(Cc, 0x81f0) == 0x80 && bus.reg(Cc, 0x81a0) == 0x81 && bus.reg(Cc, 0x81c0) == 0x82);
    }
};

static void cases() {
    for (unsigned ready : {0u, 42u, 200u}) {
        Fixture f;
        f.bus.readyAt = ready;
        f.bus.finalCopy = true; // the GPU finishes after two idle polls
        f.test(Mode::Mirror);
        assert(f.bus.panelWaits == ready && sample(Stage) == unsigned(Phase::Mirror));
        assert(sample(Frames) == 2 && f.desk.draws == 2 && f.desk.generation == 1);
        f.end();
    }
    for (unsigned stop : {0u, 1u, 200u}) {
        Fixture f;
        f.bus.readyAt = stop ? stop : 201; // unplug/sleep wins even on the last poll
        f.bus.stopAt = stop;
        f.test(Mode::Mirror);
        assert(f.bus.panelWaits == (stop ? stop : 200) && !f.bus.traffic && !f.bus.mdpWrites);
        assert(!f.desk.draws && sample(Stage) == unsigned(Phase::Buffer));
    }
    for (auto m : {Mode::Aux, Mode::Pattern}) {
        Fixture f;
        f.bus.readyAt = 201;
        f.test(m);
        assert(!f.bus.panelWaits && f.bus.transfers);
        f.end();
    }
    for (auto m : {Mode::Off, Mode::Detect}) {
        Fixture f;
        f.test(m);
        assert(!f.bus.traffic);
        f.end();
    }
    {
        Fixture f;
        f.bus.timeout = 1;
        f.bus.defer = 2;
        f.bus.delayHpd = true;
        publish(Event, 0x41);
        f.test(Mode::Aux);
        assert(f.sawHigh && sample(Stage) == unsigned(Phase::Probed) && sample(EdidModes) == 3);
        assert(!f.bus.mdpWrites && !f.bus.attempts && !f.bus.reg(Tx, 0x400));
        f.end();
    }
    {
        Fixture f;
        f.bus.noMonitor = true;
        publish(Event, 0x41);
        f.test(Mode::Mirror);
        assert(!f.sawHigh && f.bus.pauses == 20 && !f.bus.transfers && !f.bus.mdpWrites);
        f.end(); // AUX gates released. The same dock can signal HPD later.
        f.bus.noMonitor = false;
        f.bus.pauses = 0;
        publish(Event, 0x41 | kHpd);
        f.test(Mode::Mirror);
        assert(f.sawHigh && sample(Stage) == unsigned(Phase::Mirror));
        f.end();
    }
    {
        Fixture f;
        f.link.reverse = true;
        f.test(Mode::Pattern);
        assert(sample(Stage) == unsigned(Phase::Pattern) && !f.bus.mdpWrites && f.bus.attempts == 1);
        assert(f.bus.reg(Qmp, 0x10) == 3 && f.bus.reg(Qmp, 0x2a1c) == 0x4c);
        assert(f.bus.reg(Qmp, 0x2254) == 0x3f && f.bus.reg(Qmp, 0x2654) == 0x15);
        assert(f.bus.reg(Tx, 0x1000) == 1 && f.bus.reg(Tx, 0x1060) == 0x100);
        f.end();
    }
    for (unsigned fallback = 0; fallback < 4; ++fallback) {
        Fixture f;
        auto &b = f.bus;
        if (fallback == 1) b.failHbr = true;
        if (fallback == 2) f.desk.refuseFull = true;
        if (fallback == 3) b.dpcd[1] = 6;
        f.test(Mode::Mirror);
        const auto &t = fallback ? hd : full;
        assert(sample(Stage) == unsigned(Phase::Mirror) && sample(Frames) == 5 && f.desk.draws == 5);
        assert(sample(Width) == t.width && sample(Height) == t.height);
        assert(b.attempts == ((fallback == 1 || fallback == 2) ? 2u : 1u));
        assert(b.reg(Qmp, 0x2080) == (fallback ? 0x6fu : 0x0fu) && b.reg(Qmp, 0x2088) == 0x69);
        assert(b.reg(Qmp, 0x10) == 2 && b.reg(Qmp, 0x2a1c) == 0x5c);
        assert(b.reg(Tx, 0x410) == t.mvid() && b.reg(Tx, 0x44c) + 1 == t.tu);
        assert(b.reg(Tx, 0x430) == (t.delay << 16 | t.valid) && !b.reg(Tx, 0x1000));
        assert(b.reg(Mdp, 0x16078) == 2 && b.reg(Mdp, 0x160fc) == 4 && b.reg(Mdp, 0x3425c) == 2);
        assert(b.reg(Mdp, 0x3400c) == t.htotal / 2 * t.vtotal && b.reg(Mdp, 0x28024) == t.width * 4);
        const auto m = b.reg(Cc, 0x81c4), n = (~b.reg(Cc, 0x81cc)) & 0xffff;
        assert(m && n && m * t.rate * 10 == t.pixel * n);
        f.end();
    }
    for (unsigned i = 0; i < 14; ++i) {
        Fixture f;
        auto &b = f.bus;
        switch (i) {
            case 0: b.lockFail = true; break;
            case 1: b.unplugAt = 4; break;
            case 2: b.dpcd[2] = 1; break;
            case 3: b.timeout = 10; break;
            case 4: b.badIndex = true; break;
            case 5: b.ids = false; break;
            case 6: b.reg(Mdp, 0x150fc) |= 4; break;
            case 7: b.reg(Mdp, 0x160f4) = 1; break;
            case 8: b.reg(Mdp, 0x15070) = 2; break;
            case 9: b.reg(Mdp, 0) = 0x90000000; break;
            case 10: b.reg(Cc, 0x9000) = 0; break;
            case 11: b.failHbr = true; b.edid[133] = 16; seal(b.edid + 128); break;
            case 12: b.edid[255] ^= 1; break;
            case 13: f.desk.noPanel = true; break;
        }
        f.test(Mode::Mirror);
        assert(!b.mdpWrites && !sample(Frames) && !f.scan.owned);
        if (i == 1) assert(b.transfers == 4);
        if (i == 3 || i == 4) assert(b.transfers == 5);
        if (i == 6) b.reg(Mdp, 0x150fc) &= ~4u;
        if (i == 11) assert(b.attempts == 1);
        f.end();
    }
    {
        Fixture f;
        f.bus.loseIrq = true;
        f.test(Mode::Mirror);
        assert(sample(Stage) == unsigned(Phase::Training) && f.bus.attempts == 1);
        assert(f.bus.settleWaits == 30 && f.bus.settleReads == 31);
        f.end();
    }
    for (bool unplug : {false, true}) {
        Fixture f;
        f.bus.badReads = 3;
        f.bus.unplugOnPulse = unplug;
        f.test(Mode::Mirror);
        assert(f.bus.attempts == 1);
        if (unplug) assert(f.bus.settleWaits == 1 && f.bus.settleReads == 1);
        else assert(f.bus.settleWaits == 3 && f.bus.settleReads == 4 &&
                    sample(Stage) == unsigned(Phase::Mirror) && sample(Frames) == 5);
        f.end();
    }
    {
        Fixture f;
        f.bus.frozen = true;
        f.test(Mode::Mirror);
        assert(f.scan.owned && !f.scan.stop() && sample(Stage) == unsigned(Phase::Scan));
        assert(f.bus.reg(Cc, 0x8050) == 1 && f.bus.reg(Mdp, 0x28014)); // keep pinned
        f.bus.frozen = false;
        f.end();
    }
}

static void pixels() {
    const unsigned pitch = 1824;
    std::vector<uint32_t> src(pitch * 2880);
    for (unsigned i = 0; i < src.size(); ++i) src[i] = i;
    auto ok = [] {return false;};
    for (const auto &t : {hd, full}) {
        const unsigned n = t.width * t.height;
        std::vector<uint32_t> out(n + 1, 42);
        assert(!mirror(t, src.data(), 1799, out.data(), n, ok));
        assert(!mirror(t, src.data(), pitch, out.data(), n - 1, ok));
        assert(!mirror(t, src.data(), pitch, out.data(), n, [] {return true;}));
        assert(mirror(t, src.data(), pitch, out.data(), n, ok) && out[n] == 42);
        const unsigned edge = t.height == 720 ? 64 : 96;
        for (unsigned y = 0; y < t.height; ++y) {
            auto row = out.data() + t.width * y;
            assert(row[edge - 1] == 0xff000000u && row[t.width - edge] == 0xff000000u);
            for (unsigned x = edge; x < t.width - edge; ++x) {
                const unsigned col = 1799 - unsigned((y + 0.5) * 1800 / t.height);
                const unsigned line = unsigned((x - edge + 0.5) * 1800 / t.height);
                assert(row[x] == (0xff000000u | (line * pitch + col)));
            }
        }
    }
}
int main() {
    policy();
    address();
    timings();
    cases();
    pixels();
    std::puts("PASS: liuqin PAN, SBU mux, DPCD/EDID, RBR/HBR, mirror, cancel, faults, scanout and pixel orientation");
}
