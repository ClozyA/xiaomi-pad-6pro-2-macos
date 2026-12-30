// Host test of QcomUcsi.h aligned 1:1 with SharkyWoA/QcomAudio qcom_battmgr_mipps.c.
// Build: clang++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined -I.. ucsi_host.cpp && ./a.out
#include "QcomUcsi.h"
#include <assert.h>
#include <stdio.h>
#include <vector>

struct Ppm {
    uint32_t buffer = 48;
    uint32_t version = 0x0110;
    uint16_t features = 0;
    uint8_t num_connectors = 1;
    uint32_t cci = 0;
    uint32_t status = 0;
    uint32_t conn_cap = 0x00000007u;
    uint64_t last = 0;
    uint64_t ntfy_enabled = 0;
    std::vector<uint64_t> log;
    bool enabled = false;
    bool rejectRole = false;
    bool busyOnce = false;
    int busyRole = 0;           // how many reads say BUSY before the swap is done; -1 for good
    uint16_t error = 0;
    bool strictAckViolation = false;
    bool ccPending = false;
    uint32_t pending = 0;
    uint8_t pin = 8, cam = 3, orientation = 1;
    bool rejectDp = false, wrongLocal = false;
    unsigned shortStatus = 0, busyStatus = 0, badStatus = 0;
    uint8_t msg_in[16] = {};

    void write(uint64_t c) {
        last = c;
        log.push_back(c);
        const uint8_t cmd = (uint8_t)(c & 0xffu);
        if (cmd == 0x04) {
            // Strict UCSI 6.5.4: ACK_CC (bit 17) and ACK_CI (bit 16) MUST NOT both be set.
            if ((c & (1ull << 16)) && (c & (1ull << 17))) strictAckViolation = true;
            cci = kUcsiCciAckComplete;
            if (c & (1ull << 17)) ccPending = false;
            if (c & (1ull << 16)) { pending = 0; status &= ~(1u << 14); }
            cci |= pending;
            return;
        }
        if (cmd == 0x01) {
            cci = kUcsiCciResetComplete;
            pending = 0;
            ccPending = false;
            memset(msg_in, 0, sizeof msg_in);
            return;
        }
        if (cmd == 0x02) {
            cci = kUcsiCciCancelComplete;
            ccPending = true;
            busyOnce = false;
            return;
        }
        if (busyOnce && cmd != 0x05) {
            busyOnce = false;
            cci = kUcsiCciBusy;
            return;
        }
        memset(msg_in, 0, sizeof msg_in);
        if (cmd == 0x05) {
            cci = kUcsiCciCommandComplete;
            ntfy_enabled = c & ~0xffffull;
            enabled = (c != kUcsiClearReset);
            ccPending = (c != kUcsiClearReset);
        } else if (cmd == 0x06) {
            cci = kUcsiCciCommandComplete;
            msg_in[4] = num_connectors;
            msg_in[5] = (uint8_t)(features & 0xffu);
            msg_in[6] = (uint8_t)((features >> 8) & 0xffu);
            ccPending = true;
        } else if (cmd == 0x07) {
            cci = kUcsiCciCommandComplete;
            ucsi_put32(msg_in, conn_cap);
            ccPending = true;
        } else if (cmd == 0x12) {
            if (busyStatus) {--busyStatus; cci = kUcsiCciBusy; return;}
            if (badStatus) {--badStatus; cci = kUcsiCciError | pending; return;}
            cci = kUcsiCciCommandComplete;
            ucsi_put32(msg_in, status);
            if (shortStatus) {--shortStatus; cci |= 3u << 8;}
            else cci |= 11u << 8;
            msg_in[10] = orientation << 6;
        } else if (cmd == 0x0c) {
            const unsigned offset = (c >> 32) & 255;
            const bool partner = c & (1ull << 16);
            assert(c == (0x0100000cull | (partner ? 0x10000ull : 0) | ((uint64_t)offset << 32)));
            assert(partner ? offset <= 1 : offset == cam);
            cci = rejectDp ? kUcsiCciNotSupported : kUcsiCciCommandComplete | (6u << 8);
            msg_in[0] = (partner ? offset == 1 : !wrongLocal) ? 1 : 2;
            msg_in[1] = 0xff;
            ucsi_put32(msg_in + 2, 0x1c0041);
        } else if (cmd == 0x0e) {
            assert(c == 0x1000e);
            cci = kUcsiCciCommandComplete | (1u << 8);
            msg_in[0] = cam;
        } else if (cmd == 0x18) {
            assert(c == (0x10018ull | ((uint64_t)cam << 24)));
            cci = kUcsiCciCommandComplete | (10u << 8);
            msg_in[0] = cam;
            msg_in[5] = 1;
            msg_in[6] = 2;
            msg_in[7] = pin;
        } else if (cmd == 0x16) {
            assert(c == 0x10016);
            cci = kUcsiCciCommandComplete | (11u << 8);
            msg_in[0] = cam;
            msg_in[2] = 1;
            ucsi_put32(msg_in + 3, 0xff018106);
            ucsi_put32(msg_in + 7, 0x180);
            ccPending = true;
        } else if (cmd == 0x13) {
            cci = kUcsiCciCommandComplete;
            msg_in[0] = (uint8_t)error; msg_in[1] = (uint8_t)(error >> 8);
            ccPending = true;
        } else if (c == kUcsiDataHost) {
            if (busyRole) {cci = kUcsiCciBusy; return;}
            finishRole();
        }
        cci |= pending;
    }

    void finishRole() {
        cci = rejectRole ? kUcsiCciCommandComplete | kUcsiCciError : kUcsiCciCommandComplete;
        if (rejectRole) error = 1u << 9;
        else status = (status & ~(7u << 29)) | ((uint32_t)kUcsiPartnerUfp << 29);
        ccPending = true;
    }

    uint32_t readAnswer(uint8_t *m) {
        if ((cci & kUcsiCciBusy) && last == kUcsiDataHost && busyRole > 0 && !--busyRole) finishRole();
        memset(m, 0, 16 + buffer);
        ucsi_put32(m, QCOM_UCSI_OWNER);
        ucsi_put32(m + 4, 1);
        ucsi_put32(m + 8, kUcsiOpRead);
        ucsi_put32(m + 12 + kUcsiOffVersion, version);
        ucsi_put32(m + 12 + kUcsiOffCci, cci | pending);
        memcpy(m + 12 + kUcsiOffMessageIn, msg_in, sizeof msg_in);
        return 16 + buffer;
    }
};

static void run(QcomUcsi &u, Ppm &p, uint32_t n, uint8_t *out) {
    uint8_t in[QCOM_UCSI_MAX_MESSAGE];
    for (unsigned guard = 0; (n || (n = ucsi_tick(&u, out))) && guard < 2000; ++guard) {
        if (ucsi_get32(out + 8) == kUcsiOpWrite) {
            uint64_t c = ucsi_get32(out + 12 + kUcsiOffControl) |
                         ((uint64_t)ucsi_get32(out + 12 + kUcsiOffControl + 4) << 32);
            assert(n == 16 + p.buffer);
            p.write(c);
            uint8_t ack[16] = {};
            ucsi_put32(ack, QCOM_UCSI_OWNER);
            ucsi_put32(ack + 4, 1);
            ucsi_put32(ack + 8, kUcsiOpWrite);
            n = ucsi_receive(&u, ack, 16, out);
        } else {
            uint32_t m = p.readAnswer(in);
            n = ucsi_receive(&u, in, m, out);
        }
    }
    assert(!n && !p.strictAckViolation);
}

static void roleTests() {
    UsbRole r = {};
    assert(r.request(kRoleHost));
    for (unsigned ms : {0u, 100u, 200u, 400u}) {
        assert(r.pending() && r.delayMs() == ms);
        auto start = r.begin();
        assert(r.finish(start, false) == kRoleHost && !r.applied);
        assert(!r.request(kRoleHost)); // duplicate status cannot reopen the retry budget
    }
    assert(!r.pending() && r.request(kRoleHost, true));
    auto start = r.begin();
    r.request(kRoleNone);
    assert(r.finish(start, true) == kRoleHost && !r.applied);
    assert(!r.finish(r.begin(), true) && !r.pending());
    r.request(kRoleHost);
    start = r.begin();
    r.request(kRoleDevice);
    r.request(kRoleHost);
    assert(r.finish(start, true) == kRoleHost && !r.applied && r.pending());
    assert(!r.finish(r.begin(), true) && r.applied == kRoleHost);
    r.request(kRoleDevice);
    start = r.begin();
    r.request(kRoleNone);
    assert(r.finish(start, false) == kRoleDevice && !r.failures);
}

static void dockTests() {
    for (int scenario = 0; scenario < 8; ++scenario) {
        Ppm p;
        p.buffer = QCOM_UCSI_V2_BUFFER;
        p.version = 0x0200;
        p.features = kUcsiCapAltModeDetails | kUcsiCapGetAttentionVdo;
        p.status = (4u << 29) | (3u << 16) | (1u << 19) | (3u << 21);
        p.pin = scenario == 0 ? 4 : scenario == 1 ? 8 : scenario == 2 ? 16 : 12;
        p.rejectDp = scenario == 4;
        p.wrongLocal = scenario == 5;
        if (scenario == 6) p.cam = 255;
        if (scenario == 7) p.features = 0;
        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE], ind[12] = {};
        ucsi_put32(ind, QCOM_UCSI_OWNER);
        ucsi_put32(ind + 8, kUcsiOpNotify);
        run(u, p, ucsi_start(&u, out), out);
        assert(u.state == kUcsiReady && ucsi_usb_role(&u) == kRoleHost && !u.power_dir);
        assert(ucsi_data_host(&u) == 1 && u.orientation == 2);
        if (scenario < 4) {
            assert(u.dp.capability == 2 && u.dp.active == 2 && u.dp.pins == 28 && u.dp.hpd == 1);
            assert(u.dp.lanes == (scenario == 3 ? 0 : scenario == 1 ? 2 : 4));
        } else {
            assert(!u.dp.hpd && !u.dp.lanes);
            if (scenario == 6) assert(u.dp.active == 1);
        }
        p.orientation = 0;
        p.status |= 8 | (1u << 20);
        p.pending = 2;
        run(u, p, ucsi_receive(&u, ind, sizeof ind, out), out);
        assert(u.orientation == 1 && u.power_dir && ucsi_usb_role(&u) == kRoleHost);
        if (scenario < 4) assert(u.dp.hpd == 2 && u.dp.irq);
        const auto gen = u.connection_generation;
        p.status = 0;
        p.pending = 2;
        run(u, p, ucsi_receive(&u, ind, sizeof ind, out), out);
        assert(u.connection_generation != gen && !u.dp.capability && !u.orientation && !u.dp.hpd);
        assert(ucsi_usb_role(&u) == kRoleNone);
    }
    QcomUcsi u = {};
    u.version = 0x0200;
    u.buffer_bytes = 48;
    uint8_t msg[16] = {1, 255};
    ucsi_put32(msg + 2, 0x0801);
    u.dp.step = dpPartner;
    ucsi_dp_reply(&u, msg, 6, false);
    assert(u.dp.pins == 8); // captive plug
    u.dp = {};
    u.dp.step = dpPartner;
    ucsi_dp_reply(&u, msg, 5, false);
    assert(!u.dp.capability);
    u.dp.step = dpAttention;
    ucsi_dp_reply(&u, msg, 11, false);
    assert(!u.dp.hpd);
    ucsi_put32(msg, 1u << 19);
    ucsi_apply_conn_status(&u, msg, 10);
    assert(!u.orientation);
    u.version = 0x0110;
    ucsi_apply_conn_status(&u, msg, 11);
    assert(!u.orientation);
}
static void liuqinDockTests() {
    constexpr uint32_t connected = 1u << 19, usb = 1u << 21, alt = 1u << 22, source = 1u << 20;
    constexpr uint32_t pd = 3u << 16, dfp = 1u << 29, ufp = 2u << 29, cableUfp = 4u << 29;
    constexpr uint32_t changed = 1u << 14;
    uint8_t out[QCOM_UCSI_MAX_MESSAGE], ind[12] = {};
    ucsi_put32(ind, QCOM_UCSI_OWNER);
    ucsi_put32(ind + 4, 2);
    ucsi_put32(ind + 8, kUcsiOpNotify);
    for (uint32_t buffer : {48u, (uint32_t)QCOM_UCSI_V2_BUFFER}) {
        Ppm p;
        p.buffer = buffer;
        p.version = buffer == 48 ? 0x0110 : 0x0200;
        p.status = connected | source | ufp; // cold-plug hub, missing USB bit
        p.shortStatus = 1; // do not use the trailing bytes of a short status
        QcomUcsi u{};
        run(u, p, ucsi_start(&u, out), out);
        assert(u.state == kUcsiReady && u.errors == 1 && ucsi_usb_role(&u) == kRoleHost);
        auto send = [&](uint32_t status, unsigned port = 1) {
            p.status = status;
            p.pending = port << 1;
            run(u, p, ucsi_receive(&u, ind, sizeof ind, out), out);
            assert(u.state == kUcsiReady && !u.status_retries && !p.pending);
        };
        UsbRole roles{};
        roles.request(ucsi_usb_role(&u));
        assert(!roles.finish(roles.begin(), true));
        auto gen = u.connection_generation;
        // Negotiating PD clears both data fields. Do not reset a working
        // xHCI or its retry budget when only the power role changed.
        for (auto v : {connected | pd, connected | pd | cableUfp, connected | pd | alt,
                       connected | pd | ufp | usb, connected | source | usb}) {
            send(v);
            assert(!roles.request(ucsi_usb_role(&u), gen != u.connection_generation));
            assert(roles.applied == kRoleHost);
        }
        send(0, 2);
        assert(u.connection_generation == gen && ucsi_usb_role(&u) == kRoleHost);
        send(connected | pd | changed);
        assert(u.connection_generation != gen && ucsi_usb_role(&u) == kRoleNone);
        send(connected | pd | cableUfp | alt);
        assert(ucsi_usb_role(&u) == kRoleHost);
        send(connected | dfp | usb);
        assert(ucsi_usb_role(&u) == kRoleDevice && !u.dock_host);
        for (auto v : {0u, pd, connected | pd, connected | source, connected | usb,
                       connected | pd | dfp, connected | ufp, connected | pd | alt,
                       connected | (3u << 29) | source | usb, connected | (5u << 29) | source,
                       connected | (6u << 29) | source | usb})
            {send(v); assert(ucsi_usb_role(&u) == kRoleNone);}
        p.features = u.features = kUcsiCapAltModeDetails;
        send(connected | pd | alt);
        assert(u.dp.active == 2 && ucsi_usb_role(&u) == kRoleHost);
        assert(!ucsi_data_host(&u)); // no invented SET_UOR success for MiPPS
        assert(!ucsi_request_data_host(&u, out) && u.state == kUcsiReady && !u.role_asked);
        for (auto protectedPort : {alt, source, usb}) {
            send(connected | changed | pd | dfp | protectedPort);
            ucsi_data_host_again(&u);
            assert(!ucsi_request_data_host(&u, out) && !u.role_asked && ucsi_data_host(&u) == -95);
            if (protectedPort == usb) assert(ucsi_usb_role(&u) == kRoleDevice);
        }
        send(0);
        assert(!u.dock_host && !u.dp.active && ucsi_usb_role(&u) == kRoleNone);
        for (auto *fails : {&p.shortStatus, &p.busyStatus, &p.badStatus}) {
            send(connected | ufp | usb);
            gen = u.connection_generation;
            *fails = 2;
            send(connected | pd | alt | ufp);
            assert(ucsi_usb_role(&u) == kRoleHost && gen == u.connection_generation);
            *fails = 3;
            send(connected | ufp | usb);
            assert(!u.connected && !u.dock_host && gen != u.connection_generation);
            assert(p.log.back() == kUcsiAckChange && ucsi_usb_role(&u) == kRoleNone);
        }
        send(connected | ufp | usb);
        // A busy indication must keep polling, not lose a disconnect.
        p.cci = kUcsiCciBusy;
        // Inspect the first BUSY before run() advances simulated timer ticks.
        uint8_t busy[QCOM_UCSI_MAX_MESSAGE];
        assert(ucsi_receive(&u, ind, sizeof ind, out) == 12);
        assert(!ucsi_receive(&u, busy, p.readAnswer(busy), out));
        assert(u.state == kUcsiIndRead && u.polling);
        p.cci = 0; p.pending = 2; p.status = 0;
        run(u, p, ucsi_tick(&u, out), out);
        assert(!u.connected && u.state == kUcsiReady);
        send(connected | source | usb);
        // A failed GLINK read carries stale status bytes. Never apply those.
        assert(ucsi_receive(&u, ind, sizeof ind, out) == 12);
        uint8_t bad[QCOM_UCSI_MAX_MESSAGE];
        const unsigned n = p.readAnswer(bad);
        ucsi_put32(bad + n - 4, 1);
        assert(!ucsi_receive(&u, bad, n, out) && u.state == kUcsiIndRead);
        for (unsigned tick = 0; tick <= kUcsiPollsPerCommand; ++tick) ucsi_tick(&u, out);
        assert(u.state == kUcsiFailed && ucsi_usb_role(&u) == kRoleNone && !u.connected);
        // A fresh indication recovers, even with stale command completion.
        p.status = connected | dfp | usb;
        p.cci = kUcsiCciCommandComplete;
        run(u, p, ucsi_receive(&u, ind, sizeof ind, out), out);
        assert(u.state == kUcsiReady && ucsi_usb_role(&u) == kRoleDevice && !u.resync);
        for (auto command : p.log) assert(command != kUcsiDataHost);
    }
    puts("PASS liuqin dock roles, PD transitions, malformed/BUSY status, timeout and replug");
}

int main() {
    roleTests();
    dockTests();
    liuqinDockTests();
    // 1. Full SharkyWoA init sequence for v1.1 (48B, features=0) and v2.0 (528B, features!=0).
    for (uint32_t buffer : {48u, (uint32_t)QCOM_UCSI_V2_BUFFER})
    for (uint32_t latched : {0u, (uint32_t)kUcsiCciResetComplete}) {
        Ppm p;
        p.buffer = buffer;
        p.version = (buffer == 48u) ? 0x0110u : 0x0200u;
        p.features = (buffer == 48u) ? 0u : (kUcsiCapAltModeDetails | kUcsiCapPdoDetails | kUcsiCapExtSupplyNtfy | kUcsiCapPdReset | kUcsiCapGetAttentionVdo);
        p.num_connectors = (buffer == 48u) ? 1 : 2;
        p.cci = latched;
        p.status = (1u << 19) | (1u << 21) | (3u << 16) | ((uint32_t)kUcsiPartnerDfp << 29);

        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE];
        run(u, p, ucsi_start(&u, out), out);

        assert(u.state == kUcsiReady && u.ready);
        assert(u.status_valid && u.connected && u.usb && u.partner == kUcsiPartnerDfp);
        assert(u.power_op_mode == kUcsiPwrOpModePd && u.power_dir == 0);
        assert(u.version == p.version && p.enabled);
        assert(u.num_connectors == p.num_connectors);
        assert(u.last_conn_cap == 0x00000007u);

        // Exact SharkyWoA init command ordering.
        size_t i = 0;
        if (latched) assert(p.log[i++] == kUcsiClearReset);
        assert(p.log[i++] == kUcsiReset);
        assert(p.log[i++] == kUcsiCmdEnableMin);
        assert(p.log[i++] == kUcsiAckCommand);
        assert(p.log[i++] == kUcsiGetCapability);
        assert(p.log[i++] == kUcsiAckCommand);
        for (uint8_t c = 1; c <= p.num_connectors; ++c) {
            assert(p.log[i++] == (kUcsiCmdGetConnCap | ((uint64_t)c << 16)));
            assert(p.log[i++] == kUcsiAckCommand);
            assert(p.log[i++] == (0x12ull | ((uint64_t)c << 16)));
            assert(p.log[i++] == kUcsiAckCommand);
        }
        const uint64_t expect_ntfy = (buffer == 48u)
            ? 0xdbe70000ull
            : (0xdbe70000ull | (1ull << 32) | (1ull << 19));
        assert(p.ntfy_enabled == expect_ntfy);
        assert(p.log[i++] == (0x05ull | expect_ntfy));
        assert(p.log[i++] == kUcsiAckCommand);
        assert(i == p.log.size());

        // Idle async IND with nothing changed writes nothing.
        uint8_t ind[12];
        ucsi_put32(ind, QCOM_UCSI_OWNER);
        ucsi_put32(ind + 4, 2);
        ucsi_put32(ind + 8, kUcsiOpNotify);
        const size_t cmds = p.log.size();
        run(u, p, ucsi_receive(&u, ind, 12, out), out);
        assert(u.state == kUcsiReady && p.log.size() == cmds && u.changes == 0);

        // Async IND with stale COMMAND_COMPLETE must ACK_CC cleanly.
        p.cci = kUcsiCciCommandComplete;
        run(u, p, ucsi_receive(&u, ind, 12, out), out);
        assert(u.state == kUcsiReady && p.log.back() == kUcsiAckCommand);
        p.cci = 0;

        // Connector change (disconnect): GET_CONNECTOR_STATUS -> ACK_CC -> ACK_CI.
        p.status = 0;
        p.pending = 1u << 1;
        run(u, p, ucsi_receive(&u, ind, 12, out), out);
        assert(u.state == kUcsiReady && !u.connected && u.changes == 1 && p.pending == 0);
        assert(p.log[p.log.size() - 2] == kUcsiAckCommand);
        assert(p.log[p.log.size() - 1] == kUcsiAckChange);
    }

    // 2. BUSY during GET_CAPABILITY triggers UCSI 6.5.2 CANCEL -> ACK_CC -> failure cleanly.
    {
        Ppm p;
        p.buffer = 48;
        p.busyOnce = true;
        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE];
        run(u, p, ucsi_start(&u, out), out);
        assert(u.state == kUcsiFailed && u.errors >= 1);
        bool sawCancel = false;
        for (uint64_t c : p.log) if (c == kUcsiCancel) sawCancel = true;
        assert(sawCancel);
    }

    // 3. version == 0 fails cleanly without issuing PPM_RESET.
    {
        Ppm p;
        p.buffer = 48;
        p.version = 0;
        QcomUcsi u;
        uint8_t in[QCOM_UCSI_MAX_MESSAGE], out[QCOM_UCSI_MAX_MESSAGE];
        ucsi_start(&u, out);
        uint32_t n = ucsi_receive(&u, in, p.readAnswer(in), out);
        assert(n == 0 && u.state == kUcsiFailed && p.log.empty());
    }

    // 4. Polling timeout transitions cleanly to kUcsiFailed.
    {
        Ppm p;
        p.buffer = 48;
        p.cci = 0;
        QcomUcsi u;
        uint8_t in[QCOM_UCSI_MAX_MESSAGE], out[QCOM_UCSI_MAX_MESSAGE];
        ucsi_start(&u, out);
        uint32_t n = ucsi_receive(&u, in, p.readAnswer(in), out);
        assert(n && u.state == kUcsiResetting);
        ucsi_receive(&u, in, p.readAnswer(in), out);
        assert(u.polling);
        for (unsigned i = 0; i < kUcsiPollsPerCommand + 2 && u.state != kUcsiFailed; ++i) {
            u.polling = 1;
            ucsi_tick(&u, out);
        }
        assert(u.state == kUcsiFailed && !u.polling);
    }

    // 5. SET_UOR(DFP) success and rejection paths.
    for (int reject : {0, 1}) {
        Ppm p;
        p.buffer = 48;
        p.rejectRole = (reject != 0);
        p.status = (1u << 19) | (3u << 16) | ((uint32_t)kUcsiPartnerDfp << 29);
        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE];
        run(u, p, ucsi_start(&u, out), out);
        assert(u.state == kUcsiReady && ucsi_data_host(&u) == 0);
        uint32_t n = ucsi_request_data_host(&u, out);
        assert(n > 0);
        run(u, p, n, out);
        assert(u.state == kUcsiReady);
        assert(ucsi_data_host(&u) == (reject ? -95 : 1));
        assert(ucsi_request_data_host(&u, out) == 0);
        assert(u.role_why == (reject ? 1u << 9 : 0u) && u.role_asked == 1);
        if (!reject) continue;
        p.rejectRole = false;       // another try: the refusal is forgotten and the swap asked for anew
        ucsi_data_host_again(&u);
        assert(ucsi_data_host(&u) == 0 && (n = ucsi_request_data_host(&u, out)) > 0);
        run(u, p, n, out);
        assert(ucsi_data_host(&u) == 1 && u.role_asked == 2 && u.role_why == 0);
    }

    // 5b. BUSY during SET_UOR is waited out: a swap is an exchange with the other side. One that never ends is cancelled, the port goes on.
    for (int busy : {2, 40, -1}) {
        Ppm p;
        p.busyRole = busy;
        p.status = (1u << 19) | (3u << 16) | ((uint32_t)kUcsiPartnerDfp << 29);
        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE];
        run(u, p, ucsi_start(&u, out), out);
        run(u, p, ucsi_request_data_host(&u, out), out);
        bool cancelled = false;
        for (uint64_t c : p.log) if (c == kUcsiCancel) cancelled = true;
        assert(u.state == kUcsiReady && cancelled == (busy < 0) && u.role_busy >= 1);
        assert(ucsi_data_host(&u) == (busy < 0 ? -95 : 1) && u.role_why == (busy < 0 ? 1u << 31 : 0u));
        assert(u.role_busy <= kUcsiPollsPerCommand + 1);
    }

    // 5c. The first status came before the PD contract: it is read again, then the role is asked for.
    {
        Ppm p;
        p.status = (1u << 19) | (1u << 16) | ((uint32_t)kUcsiPartnerDfp << 29);
        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE];
        run(u, p, ucsi_start(&u, out), out);
        const uint32_t connection = u.connection_generation;
        run(u, p, ucsi_request_data_host(&u, out), out);
        assert(u.state == kUcsiReady && !u.role_asked && ucsi_data_host(&u) == 0);
        p.status = (1u << 19) | (3u << 16) | ((uint32_t)kUcsiPartnerDfp << 29);
        run(u, p, ucsi_request_data_host(&u, out), out);
        assert(!u.role_asked && u.power_op_mode == kUcsiPwrOpModePd);
        run(u, p, ucsi_request_data_host(&u, out), out);
        assert(u.role_asked == 1 && ucsi_data_host(&u) == 1 && u.connection_generation == connection);
    }

    // 5d. A computer that charges by PD keeps its data role, at every try; the next connection, a charger, gives it up.
    {
        Ppm p;
        p.status = (1u << 19) | (3u << 16) | (1u << 21) | ((uint32_t)kUcsiPartnerDfp << 29);
        QcomUcsi u;
        uint8_t out[QCOM_UCSI_MAX_MESSAGE], ind[12];
        run(u, p, ucsi_start(&u, out), out);
        for (int i = 0; i < 3; ++i) {
            ucsi_data_host_again(&u);
            assert(ucsi_data_host(&u) == 0 && ucsi_request_data_host(&u, out) == 0 && ucsi_data_host(&u) == -95);
        }
        assert(!u.role_asked && u.role_why == 1u << 29 && u.partner == kUcsiPartnerDfp);
        ucsi_put32(ind, QCOM_UCSI_OWNER); ucsi_put32(ind + 4, 2); ucsi_put32(ind + 8, kUcsiOpNotify);
        for (uint32_t status : {0u, (1u << 19) | (3u << 16) | ((uint32_t)kUcsiPartnerDfp << 29)}) {
            p.status = status | 1u << 14; p.pending = 1u << 1;
            run(u, p, ucsi_receive(&u, ind, 12, out), out);
        }
        run(u, p, ucsi_request_data_host(&u, out), out);
        assert(u.role_asked == 1 && ucsi_data_host(&u) == 1 && u.role_why == 0);
    }

    // 6. Supported notification mask matches SharkyWoA bm_ucsi_supported_ntfy() bit-for-bit.
    assert(ucsi_supported_ntfy(0x0110u, 0x0000u) == 0xdbe70000ull);
    assert(ucsi_supported_ntfy(0x0120u, kUcsiCapAltModeDetails) == (0xdbe70000ull & ~((1ull << 22) | (1ull << 21) | (1ull << 17) | (1ull << 23))));
    assert(ucsi_supported_ntfy(0x0200u, kUcsiCapAltModeDetails | kUcsiCapPdoDetails | kUcsiCapExtSupplyNtfy | kUcsiCapPdReset |
                                        kUcsiCapGetAttentionVdo | kUcsiCapFwUpdateReq | kUcsiCapSecurityReq | kUcsiCapSetRetimerMode)
           == (0xdbe70000ull | (1ull << 32) | (1ull << 19) | (1ull << 20) | (1ull << 26) | (1ull << 29)));

    puts("PASS QcomUcsi 1:1 SharkyWoA alignment tests");
    return 0;
}
