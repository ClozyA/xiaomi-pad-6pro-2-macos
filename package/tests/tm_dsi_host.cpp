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
    bool drift = false;
    bool freeze = false, badRate = false, dropHost = false, lostOwner = false, noRestore = false;
    explicit Bus(bool fast = false, bool fetch = true) : period(fast ? 8333 : 16667) {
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
        for (unsigned i : {0u, 1u}) if (now >= next[i]) {
            if (!(i && freeze)) ++regs[0x350ac + i * 0x1000];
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
        assert(regs.count(a));
        return regs.at(a);
    }
    void write(unsigned a, unsigned v) {
        writes.push_back(a);
        switch (a) {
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
            if (lostOwner) regs[0x150f4] = 1;
            period = regs.at(0x3500c) == 3122 * 448 ? (badRate ? 12000 : 8333) :
                     (noRestore ? 12000 : 16667);
            return;
        default: assert(false);
        }
        regs[a] = v;
    }
};

int main() {
    arguments();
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
    for (auto a : {0u, 0x35000u, 0x36008u, 0x3600cu, 0x3501cu, 0x35024u, 0x350a8u, 0x36170u,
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
        assert(run(b, change).hz != 120 && b.writes.empty() && b.now < 110000);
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
