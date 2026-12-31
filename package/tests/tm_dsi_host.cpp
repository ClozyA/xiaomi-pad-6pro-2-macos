// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <cassert>
#include <map>
#include <string>
#include <vector>
#include "TmDsi.h"

using namespace liuqin;
using namespace liuqin::tm;
static unsigned confirmed;
extern "C" unsigned liuqin_tm_scan_hz() { return confirmed; }

static void arguments() {
    auto parse = [](const char *args) { return tmRequest(args, requestedRefresh(args)); };
    assert(parse(nullptr) == TmRequest::Off);
    assert(parse("dpu=2 touch-fw=1 vsync=120 vsync-fixed=1") == TmRequest::Off);
    assert(parse("xtm-dsi=120 tm-dsi-other=120") == TmRequest::Off);
    assert(parse("tm-dsi=probe touch-fw=1 dpu-scanout=0 vsync=60") == TmRequest::Probe);
    const char *fast = "vsync=120\tvsync-fixed=1 touch-fw=1 dpu-scanout=0 tm-dsi=120";
    assert(parse(fast) == TmRequest::Hz120);
    for (unsigned hz : {0u, 60u, 120u}) {
        confirmed = hz;
        assert(refresh(fast).hz == (hz == 120 ? 120u : 60u));
        assert(refresh(fast).fallback == (hz != 120));
        assert(refresh("vsync=144 vsync-fixed=1").hz == 144);
        assert(refresh("vsync=120 vsync-fixed=1").hz == 120);
        assert(refresh("vsync=60 tm-dsi=probe touch-fw=1 dpu-scanout=0").hz == 60);
    }
    for (auto bad : {"tm-dsi=120", "tm-dsi=120 touch-fw=0 dpu-scanout=0",
                     "tm-dsi=120 touch-fw=1 touch-fw=1 dpu-scanout=0",
                     "tm-dsi=120 touch-fw=1 dpu-scanout=1", "tm-dsi=120 touch-fw=1 dpu-scanout=0 dpu=1",
                     "tm-dsi=120 touch-fw=1 dpu-scanout=0 tm-dsi=probe",
                     "tm-dsi=120 touch-fw=1 dpu-scanout=0 vsync=120",
                     "tm-dsi=120x touch-fw=1 dpu-scanout=0", "tm-dsi", "tm-dsi=00",
                     "tm-dsi=144", "tm-dsi=probe touch-fw=1 dpu-scanout=0"}) {
        const auto text = std::string("vsync=120 vsync-fixed=1 ") + bad;
        assert(parse(text.c_str()) == TmRequest::Invalid);
        assert(refresh(text.c_str()).hz == 60 && refresh(text.c_str()).fallback);
    }
    assert(parse("tm-dsi=120 touch-fw=1 dpu-scanout=0 vsync=144 vsync-fixed=1") == TmRequest::Invalid);
    assert(parse("tm-dsi=120 touch-fw=1 dpu-scanout=0 vsync=120") == TmRequest::Invalid);
}

// Independent offset/value fixture. Reject reads outside this whitelist.
// Counter 1 starts close to wrap. Timing changes become visible at flush.
struct Bus {
    std::map<unsigned, unsigned> regs;
    std::vector<unsigned> writes;
    uint64_t now = 0, next[2] = {1000, 1000};
    unsigned period, commits = 0, reads = 0, jitterAt = 99, edges[2]{};
    bool ignoreCount = false, vsync = false, stallAfterCommit = false;
    unsigned clears = 0;
    bool needsFlush = false, stuckFlush = false, stalled = false, jump = false;
    uint64_t clearAt = 0;
    bool drift = false, partialCount = false, readLastFetch = false;
    bool freeze = false, badRate = false, dropHost = false, lostOwner = false, noRestore = false;
    explicit Bus(bool fast = false, bool fetch = true) : period(fast ? 8333 : 16667) {
        regs[0x14] = 0;
        regs[0] = 0x80050000;
        regs[0x150f4] = 6;
        regs[0x15018] = 0;
        for (unsigned i : {0u, 1u}) {
            auto a = 0x35000 + 0x1000 * i;
            regs[a] = 1;
            regs[a + 4] = fetch ? 0xe0000000 : 0x60000000;
            regs[a + 8] = 448 << 16 | 2;
            regs[a + 12] = (fast ? 3122 : 6244) * 448;
            regs[a + 0x14] = 896;
            regs[a + 0x1c] = 216 * 448;
            regs[a + 0x24] = 3096 * 448 - 1;
            regs[a + 0x3c] = 347 << 16 | 48;
            regs[a + 0xa8] = 3;
            regs[a + 0xac] = i ? 0xfffffffe : 23;
            regs[a + 0xb0] = 100;
            if (fetch) regs[a + 0x170] = regs[a + 12] - (8 + i) * 448 + 1;
            a = 0x93000 + 0x2000 * i;
            regs[a + 4] = 0xf7;
            regs[a + 0x24] = 348 << 16 | 48;
            regs[a + 0x28] = 3096 << 16 | 216;
            regs[a + 0x2c] = (fast ? 3121 : 6243) << 16 | 447;
            regs[a + 0x2a0] = 900 << 16 | 0xb01;
            regs[a + 0x1e8] = i;
        }
    }
    uint64_t nowUs() const { return now; }
    void pauseUs(unsigned us) {
        now += us;
        if (clearAt && now >= clearAt) {
            regs.at(0x15018) = 0;
            needsFlush = false;
            clearAt = 0;
        }
        for (unsigned i : {0u, 1u}) if (now >= next[i]) {
            if (vsync) regs.at(0x14) |= 1u << (27 + i * 2);
            if (!needsFlush && !stalled && !(i && freeze) && (regs.at(0x350a8 + i * 0x1000) & 3) == 3)
                regs[0x350ac + i * 0x1000] += jump ? 2 : 1;
            next[i] += period;
            // The average of four intervals is exact, but each is off.
            if (commits == jitterAt) {
                if (++edges[i] & 1) next[i] += 900;
                else next[i] -= 900;
            }
            if (i && drift) next[i] += 200;
        }
    }
    unsigned read(unsigned a) {
        ++reads;
        if (a == 0x36170) readLastFetch = true;
        assert(regs.count(a));
        return regs.at(a);
    }
    void write(unsigned a, unsigned v) {
        writes.push_back(a);
        switch (a) {
        case 0x18:
            assert(v && !(v & ~0x28000000u));
            assert(v == (clears ? (regs.at(0x14) & 0x28000000u) : 0x28000000u) ||
                   (commits && v == 0x28000000u));
            ++clears;
            regs.at(0x14) &= ~v;
            return;
        case 0x350a8: case 0x360a8:
            assert(!regs.count(0x36170) || readLastFetch);
            if (ignoreCount) return;
            if ((v & 3) == 3) {
                assert(v == (regs.at(a) | 3u));
                if (partialCount && a == 0x360a8) v &= ~2u;
            }
            break;
        case 0x931e8: case 0x951e8: assert(v < 2); break;
        case 0x9302c: case 0x9502c:
            assert(regs.at(a - 0x2c + 0x1e8) == 1);
            assert(v == total(kSlow) || v == total(kFast));
            if (dropHost && a == 0x9502c && !commits) return;
            break;
        case 0x931e4: case 0x951e4: assert(v == 1); return;
        case 0x3500c: case 0x3600c: assert(v == 3122 * 448 || v == 6244 * 448); break;
        case 0x35170: case 0x36170: assert(regs.count(a)); break;
        case 0x15110: assert(v == 6); return;
        case 0x15018:
            assert(v == 0x80000000 && writes[writes.size() - 2] == 0x15110);
            assert(regs.at(0x3500c) == regs.at(0x3600c));
            ++commits;
            if (stallAfterCommit) stalled = true;
            if (needsFlush) {
                assert(now >= 105000 && commits == 1 && writes.size() == 4);
                assert(regs.at(0x150f4) == 6 && !regs.at(a));
                regs.at(a) = v;
                if (!stuckFlush) clearAt = now + 1200;
                if (lostOwner) regs.at(0x150f4) = 1;
                return;
            }
            if (lostOwner) regs[0x150f4] = 1;
            period = regs.at(0x3500c) == 3122 * 448 ? (badRate ? 12000 : 8333) :
                     (noRestore ? 12000 : 16667);
            return;
        default: assert(false);
        }
        regs[a] = v;
    }
};

static void ablCounters() {
    Bus abl;
    abl.regs.at(0x350a8) = abl.regs.at(0x360a8) = 0;
    const auto probe = run(abl, TmRequest::Probe);
    assert(probe.state == State::Inactive && abl.writes.empty());
    for (unsigned i : {0u, 1u}) {
        assert(probe.enable[i] == 1 && probe.count[i] == 0);
        assert(probe.hsync[i] == (448u << 16 | 2) && probe.period[i] == 6244 * 448);
    }
    constexpr auto change = TmRequest::Hz120;
    Bus inactive = abl;
    inactive.regs.at(0x35000) = 0;
    inactive.regs.at(0x360a8) = 5;
    const auto off = run(inactive, change);
    assert(off.state == State::Inactive && inactive.writes.empty());
    assert(!off.enable[0] && off.enable[1] == 1 && off.count[1] == 5 && off.period[1] == 6244 * 448);

    Bus mismatch = abl;
    mismatch.regs.at(0x36170) = 0;
    assert(run(mismatch, change).state == State::Geometry && mismatch.writes.empty());
    for (auto expected : {State::Changed, State::DsiMismatch, State::Counter, State::Restored}) {
        Bus b = abl;
        if (expected == State::DsiMismatch) b.regs.at(0x95024) = 0;
        b.partialCount = expected == State::Counter;
        b.badRate = expected == State::Restored;
        const auto r = run(b, change);
        assert(r.state == expected && !r.count[0] && !r.count[1]);
        assert(b.writes.size() >= 4 && b.writes[0] == 0x350a8 && b.writes[1] == 0x360a8);
        assert(!b.regs.at(0x350a8) && !b.regs.at(0x360a8));
        if (b.partialCount) {
            assert(r.usedVsync && b.writes.size() == 5 && r.active == 6);
            assert(r.before.error == MeasureError::Timeout && r.countAfter[0] == 3 && r.countAfter[1] == 1);
        }
        if (expected == State::Changed) assert(r.hz == 120);
    }
    Bus fast(true);
    fast.regs.at(0x360a8) = 0x81;
    assert(run(fast, change).state == State::AlreadyFast);
    assert(fast.regs.at(0x360a8) == 0x81 && fast.writes.size() == 2);
}

static void counterLatch() {
    constexpr auto change = TmRequest::Hz120;
    for (bool fast : {true, false}) {
        Bus b(fast);
        b.regs.at(0x350a8) = b.regs.at(0x360a8) = 0;
        b.needsFlush = true;
        const auto r = run(b, change);
        assert(r.state == (fast ? State::AlreadyFast : State::Changed) && r.hz == 120);
        assert(r.counterFlush && !r.flush && r.before.error == MeasureError::None);
        assert(b.commits == (fast ? 1u : 2u) && !b.clearAt);
        assert(b.writes.size() == (fast ? 6u : 20u));
        for (unsigned i : {0u, 1u}) {
            assert(r.before.edges[i] == 5 && r.before.delta[i] == 5);
            assert(r.countAfter[i] == 3 && !b.regs.at(0x350a8 + i * 0x1000));
        }
    }
    Bus abl(true);
    abl.regs.at(0x350a8) = abl.regs.at(0x360a8) = 0;
    abl.needsFlush = true;
    for (bool busy : {false, true}) {
        Bus b = abl;
        b.regs.at(busy ? 0x15018 : 0x150f4) = 2;
        const auto r = run(b, change);
        assert(r.state == State::Counter && r.before.error == MeasureError::Timeout);
        assert(!r.counterFlush && !b.commits && b.writes.size() == 4);
        assert(busy ? r.flush == 2 : r.active == 2);
        assert(!b.regs.at(0x350a8) && !b.regs.at(0x360a8));
    }
    for (auto error : {MeasureError::FlushTimeout, MeasureError::OwnerChanged, MeasureError::Timeout}) {
        Bus b = abl;
        b.stuckFlush = error == MeasureError::FlushTimeout;
        b.lostOwner = error == MeasureError::OwnerChanged;
        b.stalled = true;
        const auto r = run(b, change);
        assert(r.state == State::Counter && r.before.error == error && !r.hz);
        assert(r.counterFlush && b.commits == 1 && b.writes.size() == 6 + b.clears && b.now < 342000);
        if (b.stuckFlush) assert(r.flush == 0x80000000 && b.now == 130100);
        assert(!b.regs.at(0x350a8) && !b.regs.at(0x360a8));
    }
    for (auto request : {TmRequest::Probe, change}) {
        Bus b(true);
        b.stalled = true;
        const auto r = run(b, request);
        assert(r.state == State::Counter && r.usedVsync == (request == change));
        assert(b.writes.size() == (request == change ? 1u : 0u));
    }
    for (auto error : {MeasureError::Jump, MeasureError::Interval, MeasureError::Skew, MeasureError::Timeout}) {
        Bus b = abl;
        b.needsFlush = false;
        b.jump = error == MeasureError::Jump;
        if (error == MeasureError::Interval) b.jitterAt = 0;
        if (error == MeasureError::Skew) b.next[1] += 900;
        if (error == MeasureError::Timeout) {
            b.freeze = true;
            b.next[0] = 100000;
        }
        const auto r = run(b, change);
        assert(r.state == State::Counter && r.before.error == error && !b.commits);
        assert(r.before.delta[0] == (b.jump ? 2u : r.before.edges[0]));
        assert(b.writes.size() == 4 + b.clears && !b.regs.at(0x350a8) && !b.regs.at(0x360a8));
    }
}

static void vsyncFallback() {
    constexpr auto change = TmRequest::Hz120;
    Bus fast(true);
    fast.ignoreCount = fast.vsync = true;
    fast.regs.at(0x350a8) = fast.regs.at(0x360a8) = 0;
    fast.regs.at(0x14) = 0x28000001; // stale events plus an unrelated pending IRQ
    assert(run(fast, TmRequest::Probe).state == State::Inactive && fast.writes.empty());
    for (unsigned offset : {0u, 200u}) {
        Bus b = fast;
        b.next[1] += offset;
        const auto r = run(b, change);
        assert(r.state == State::AlreadyFast && r.hz == 120 && r.usedVsync);
        assert(!r.countAfter[0] && !r.countAfter[1] && b.regs.at(0x14) == 1);
        assert(b.clears == (offset ? 11u : 6u));
        for (auto a : b.writes) assert(a == 0x350a8 || a == 0x360a8 || a == 0x18);
    }
    for (bool rollback : {false, true}) {
        Bus b;
        b.ignoreCount = b.vsync = true;
        b.regs.at(0x350a8) = b.regs.at(0x360a8) = 0;
        b.badRate = rollback;
        const auto r = run(b, change);
        assert(r.usedVsync && r.state == (rollback ? State::Restored : State::Changed));
        assert(r.hz == (rollback ? 60u : 120u) && b.commits == (rollback ? 2u : 1u));
        assert(b.regs.at(0x3500c) == (rollback ? 6244u : 3122u) * 448);
    }
    for (auto error : {MeasureError::Timeout, MeasureError::Skew, MeasureError::Interval}) {
        Bus b = fast;
        if (error == MeasureError::Timeout) { b.vsync = false; b.regs.at(0x14) = 0; }
        if (error == MeasureError::Skew) b.next[1] += 500;
        if (error == MeasureError::Interval) b.jitterAt = 0;
        const auto r = run(b, change);
        assert(r.state == State::Counter && !r.hz && r.usedVsync && !b.commits);
        assert(r.before.error == error);
        if (error == MeasureError::Timeout) assert(!r.intrStatus);
        if (error == MeasureError::Skew) assert(r.intrStatus == 0x20000001);
        if (error == MeasureError::Interval) assert(r.intrStatus == 0x28000001);
    }
    for (bool enabled : {false, true}) {
        Bus b(true);
        b.stalled = b.vsync = true;
        if (!enabled) b.regs.at(0x350a8) = b.regs.at(0x360a8) = 0;
        const auto r = run(b, change);
        assert(r.usedVsync && r.state == State::AlreadyFast && r.counterFlush == !enabled);
    }
    for (bool after : {false, true}) {
        Bus b;
        b.vsync = true;
        b.freeze = !after;
        b.stallAfterCommit = after;
        const auto r = run(b, change);
        assert(r.usedVsync && r.state == State::Changed && r.hz == 120);
    }
    for (unsigned i : {0u, 1u}) for (auto off : {4u, 0x24u, 0x28u, 0x2cu, 0x2a0u, 0x1e8u}) {
        Bus b(true);
        b.regs.at(0x93000 + i * 0x2000 + off) = 0x12345678;
        const auto r = run(b, change);
        assert(r.state == State::DsiMismatch && !r.hz && b.writes.empty());
        assert(r.dsiIdx == i && r.dsiOff == off && r.dsiVal == 0x12345678);
    }
}

int main() {
    vsyncFallback();
    counterLatch();
    arguments();
    ablCounters();
    constexpr auto change = TmRequest::Hz120;
    for (auto mode : {TmRequest::Off, TmRequest::Invalid}) {
        Bus b;
        run(b, mode);
        assert(!b.reads && b.writes.empty());
    }
    for (bool fast : {false, true}) {
        Bus b(fast);
        const auto r = run(b, TmRequest::Probe);
        assert(r.state == State::Probe && r.hz == (fast ? 120u : 60u));
        assert(b.writes.empty());
        if (fast) {
            assert(run(b, change).state == State::AlreadyFast && b.writes.empty());
        }
    }
    for (bool fetch : {false, true}) {
        Bus b(false, fetch);
        b.regs[0] = 0x80010001;
        const auto r = run(b, change);
        assert(r.state == State::Changed && r.hz == 120 && b.commits == 1);
        assert(b.writes.size() == (fetch ? 14u : 12u));
        for (unsigned i : {0u, 1u}) {
            assert(b.regs.at(0x931e8 + 0x2000 * i) == i);
            assert(b.regs.at(0x9302c + 0x2000 * i) == (3121 << 16 | 447));
            if (fetch) assert(b.regs.at(0x35170 + 0x1000 * i) == (3122 - 8 - i) * 448 + 1);
        }
    }
    for (bool fast : {false, true}) {
        Bus b(fast);
        b.jitterAt = 0;
        assert(run(b, change).state == State::Counter && b.writes.empty());
        Bus wrap(fast);
        wrap.next[1] += wrap.period - 200; // first sample straddles a counter edge
        assert(run(wrap, TmRequest::Probe).state == State::Probe && wrap.writes.empty());
    }
    {
        Bus b;
        b.drift = true; // each period is within tolerance, but the two halves walk apart
        assert(run(b, change).state == State::Counter && b.writes.empty());
        Bus after;
        after.jitterAt = 1;
        const auto r = run(after, change);
        assert(r.state == State::Restored && r.hz == 60 && after.commits == 2);
        assert(r.afterUs[0] > 9000 && r.afterUs[0] < 9500);
    }
    for (auto a : {0u, 0x35000u, 0x36008u, 0x3600cu, 0x3501cu, 0x35024u, 0x36170u,
                   0x93004u, 0x95024u, 0x93028u, 0x9502cu, 0x932a0u, 0x150f4u}) {
        Bus b;
        b.regs.at(a) = 0;
        assert(run(b, change).hz != 120 && b.writes.empty());
    }
    for (int fault = 0; fault < 7; ++fault) {
        Bus b;
        if (fault == 0) b.freeze = true;
        if (fault == 1) b.period = 8333; // VFP does not explain the clock
        if (fault == 2) b.next[1] += 900;
        if (fault == 3) b.regs[0x35170] = (6244 - 27) * 448 + 1;
        if (fault == 4) b.regs[0x15018] = 2;
        if (fault == 5) b.regs[0x360b0] = 6210;
        if (fault == 6) b.regs[0x931e8] = 3;
        const auto r = run(b, change);
        assert(r.hz != 120);
        if (b.freeze) assert(r.usedVsync && b.writes.size() == 1 && b.now < 211000);
        else assert(b.writes.empty() && b.now < 110000);
    }
    for (int fault = 0; fault < 4; ++fault) {
        Bus b;
        const auto original = b.regs;
        b.dropHost = fault == 0;
        b.badRate = fault != 0;
        b.lostOwner = fault == 2;
        b.noRestore = fault == 3;
        const auto r = run(b, change);
        assert(b.commits == (b.lostOwner ? 1u : 2u) && b.now < 320000);
        if (fault >= 2) assert(r.state == State::RestoreFailed && r.hz == 0);
        else {
            assert(r.state == State::Restored && r.hz == 60);
            for (auto [a, v] : original) if (a != 0x350ac && a != 0x360ac) assert(b.regs.at(a) == v);
        }
    }
}
