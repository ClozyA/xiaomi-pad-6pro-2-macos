/* SPDX-License-Identifier: BSD-2-Clause-Patent
 * UCSI 1.2/2.0 over Qualcomm PMIC GLINK (owner 32779), aligned 1:1 with
 * SharkyWoA/QcomAudio qcom_battmgr_mipps.c (8531b88):
 *   - Init: FirstRead -> [ClearReset ->] PPM_RESET -> SET_NTFY_ENABLE(MIN) ->
 *     GET_CAPABILITY -> GET_CONNECTOR_CAP(1..N) -> GET_CONNECTOR_STATUS(1..N) ->
 *     SET_NTFY_ENABLE(supported_ntfy(version, features)) -> PostEnableRead -> Ready
 *   - Strict UCSI 6.5.4 separate ACK_CC (bit 17) and ACK_CI (bit 16)
 *   - UCSI 6.5.2 CANCEL on unexpected CCI_BUSY (non-PPM_RESET commands)
 *   - Async IND_READ stale CC cleanup (kUcsiAckStaleCc)
 *   - SET_UOR(DFP/Host) role swap for Xiaomi MiPPS SVID discovery; it talks to the other side, so BUSY is waited out there, and what the
 *     port manager says about a refusal (GET_ERROR_STATUS) is kept
 * No I/O and no waits: the owner hands in each message and tick, and sends what
 * comes back in out. */
#ifndef QCOM_UCSI_H
#define QCOM_UCSI_H
#include <stdint.h>
#include "UsbRole.h"
#include <string.h>
#define QCOM_UCSI_OWNER 32779u
#define QCOM_UCSI_V2_BUFFER 528u
#define QCOM_UCSI_MAX_MESSAGE (12u + QCOM_UCSI_V2_BUFFER + 4u)
enum {kUcsiOpRead = 0x11, kUcsiOpWrite = 0x12, kUcsiOpNotify = 0x13};
enum {kUcsiOffVersion = 0, kUcsiOffCci = 4, kUcsiOffControl = 8, kUcsiOffMessageIn = 16};
enum : uint32_t {
    kUcsiCciNotSupported = 1u << 25,
    kUcsiCciCancelComplete = 1u << 26,
    kUcsiCciResetComplete = 1u << 27,
    kUcsiCciBusy = 1u << 28,
    kUcsiCciAckComplete = 1u << 29,
    kUcsiCciError = 1u << 30,
    kUcsiCciCommandComplete = 1u << 31
};
enum : uint16_t {
    kUcsiCapAltModeDetails = 1u << 2,
    kUcsiCapPdoDetails = 1u << 3,
    kUcsiCapExtSupplyNtfy = 1u << 5,
    kUcsiCapPdReset = 1u << 7,
    kUcsiCapGetAttentionVdo = 1u << 9,
    kUcsiCapFwUpdateReq = 1u << 10,
    kUcsiCapSecurityReq = 1u << 11,
    kUcsiCapSetRetimerMode = 1u << 12
};
/* ucsi.h commands & notification masks matching SharkyWoA qcom_battmgr_mipps.h */
static const uint64_t
    kUcsiReset = 0x01ull,
    kUcsiCancel = 0x02ull,
    kUcsiClearReset = 0x05ull,
    kUcsiCmdEnableMin = 0x05ull | (1ull << 16) | (1ull << 31),
    kUcsiEnableAll = 0x05ull | 0xdbe70000ull,
    kUcsiGetCapability = 0x06ull,
    kUcsiCmdGetConnCap = 0x07ull,
    kUcsiStatus = 0x12ull | (1ull << 16),
    kUcsiAckCommand = 0x04ull | (1ull << 17),
    kUcsiAckChange = 0x04ull | (1ull << 16),
    kUcsiDataHost = 0x09ull | (1ull << 16) | (1ull << 23) | (1ull << 25),
    kUcsiGetError = 0x13ull | (1ull << 16);

enum QcomUcsiState {
    kUcsiIdleOff,
    kUcsiFirstRead,
    kUcsiClearing,
    kUcsiResetting,
    kUcsiEnabling,
    kUcsiAckEnable,
    kUcsiAskStatus,
    kUcsiAckStatus,
    kUcsiAckChangeSent,
    kUcsiReady,
    kUcsiSetDataHost,
    kUcsiAckDataHost,
    kUcsiFailed,
    /* SharkyWoA UCSI 1.2/2.0 init + recovery states */
    kUcsiEnableMin,
    kUcsiAckEnableMin,
    kUcsiGetCap,
    kUcsiAckGetCap,
    kUcsiGetConnCap,
    kUcsiAckGetConnCap,
    kUcsiGetInitStatus,
    kUcsiAckInitStatus,
    kUcsiPostEnableRead,
    kUcsiIndRead,
    kUcsiAckStaleCc,
    kUcsiCancelling,
    kUcsiAckCancel,
    kUcsiDpQuery, kUcsiDpAck,
    /* why the port manager refused the data role */
    kUcsiAskError,
    kUcsiAckError
};
enum {kUcsiPartnerDfp = 1, kUcsiPartnerUfp = 2, kUcsiPartnerCableUfp = 4};
enum {kUcsiPwrOpModePd = 3};
enum {kUcsiPollMs = 20, kUcsiPollsPerCommand = 250};
enum {dpIdle, dpPartner, dpCam, dpLocal, dpConfig, dpAttention};
struct UcsiDp {
    uint8_t step, offset, cam, pins, selected, lanes;
    uint8_t capability; // 0 unknown, 1 absent, 2 DP
    uint8_t active;     // 0 unknown, 1 inactive, 2 DP active
    uint8_t hpd;        // 0 unknown, 1 low, 2 high
    uint8_t irq;
    uint32_t mode;
};
struct QcomUcsi {
    UcsiDp dp;
    uint8_t orientation, notify_pending;
    bool dock_host, resync;
    uint32_t watchdog, status_retries;
    int state;
    uint32_t buffer_bytes, version, cci, status, polls, polling, changes, errors, connection_generation;
    int change_pending, change_read;   /* connector change latched; status read and awaiting ACK_CI */
    int connected, partner, usb, status_valid;   /* latest GET_CONNECTOR_STATUS */
    int data_host_requested, data_host_error, connect_change_latched;
    uint32_t role_asked, role_busy, role_why;   /* SET_UOR: how often sent, how often BUSY was read, the last error status (bit 31: cancelled, bit 29: not sent to a computer) */
    /* SharkyWoA UCSI 1.2/2.0 metadata & recovery tracking */
    uint8_t num_connectors, init_conn_idx, active_conn, pending_conn_change;
    uint16_t features;
    uint32_t last_conn_cap;
    uint64_t ntfy_mask;
    uint8_t power_op_mode, power_dir;
    int cmd_had_error, ready, cancel_next_state;
};
static inline void ucsi_put32(uint8_t *p, uint32_t v) {p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);}
static inline uint32_t ucsi_get32(const uint8_t *p) {return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;}
static inline uint16_t ucsi_get16(const uint8_t *p) {return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));}
static inline uint64_t ucsi_supported_ntfy(uint32_t version, uint16_t features) {
    uint64_t ntfy = 0xdbe70000ull;
    /* Xiaomi sheng ADSP UCSI v1.1 (0x0110) reports features=0x0000 while supporting full base mask.
     * Only strip optional feature bits when the PPM explicitly advertises a non-zero bitmask. */
    if (features != 0u) {
        if (!(features & kUcsiCapAltModeDetails)) ntfy &= ~(1ull << 24);
        if (!(features & kUcsiCapPdoDetails)) ntfy &= ~((1ull << 22) | (1ull << 21));
        if (!(features & kUcsiCapExtSupplyNtfy)) ntfy &= ~(1ull << 17);
        if (!(features & kUcsiCapPdReset)) ntfy &= ~(1ull << 23);
    }
    if (version <= 0x0120u) return ntfy;
    ntfy |= (1ull << 32); /* UCSI_NTFY_SINK_PATH_STS_CHANGE */
    if (features & kUcsiCapGetAttentionVdo) ntfy |= (1ull << 19);
    if (features & kUcsiCapFwUpdateReq) ntfy |= (1ull << 20);
    if (features & kUcsiCapSecurityReq) ntfy |= (1ull << 26);
    if (features & kUcsiCapSetRetimerMode) ntfy |= (1ull << 29);
    return ntfy;
}
static inline uint32_t ucsi_read_request(uint8_t *out) {
    ucsi_put32(out, QCOM_UCSI_OWNER); ucsi_put32(out + 4, 1); ucsi_put32(out + 8, kUcsiOpRead);
    return 12;
}
static inline uint32_t ucsi_write_request(const struct QcomUcsi *u, uint8_t *out, uint64_t control) {
    memset(out, 0, 12 + u->buffer_bytes + 4);
    ucsi_put32(out, QCOM_UCSI_OWNER); ucsi_put32(out + 4, 1); ucsi_put32(out + 8, kUcsiOpWrite);
    ucsi_put32(out + 12 + kUcsiOffControl, (uint32_t)control);
    ucsi_put32(out + 12 + kUcsiOffControl + 4, (uint32_t)(control >> 32));
    return 12 + u->buffer_bytes + 4;
}
/* The channel came up: ask for the buffer. Returns the bytes to send. */
static inline uint32_t ucsi_start(struct QcomUcsi *u, uint8_t *out) {
    memset(u, 0, sizeof *u);
    u->state = kUcsiFirstRead;
    u->num_connectors = 1;
    u->init_conn_idx = 1;
    u->active_conn = 1;
    return ucsi_read_request(out);
}
static inline uint32_t ucsi_command(struct QcomUcsi *u, int state, uint8_t *out, uint64_t control) {
    u->watchdog = 0;
    u->state = state; u->polls = 0; u->polling = 0;
    if (control != kUcsiAckCommand) u->cmd_had_error = 0;
    return ucsi_write_request(u, out, control);
}
// liuqin's ADSP sometimes clears PARTNER_FLAG_USB or reports an unknown
// partner while negotiating a dock. Keep a proven host on the same cable.
// Neither VBUS nor being a PD sink identifies a USB peripheral on its own.
static inline bool ucsi_dock_host(const QcomUcsi *u, bool prior) {
    if (!u->connected) return false;
    const bool alt = (u->status & (1u << 22)) != 0;
    if (u->partner == kUcsiPartnerUfp || u->partner == kUcsiPartnerCableUfp)
        return u->usb || prior || u->power_dir || alt;
    if (u->partner != 0) return false; // DFP, cable only, debug or audio
    return prior || (u->power_dir && (u->usb || alt)) ||
           (alt && u->dp.active == 2 && (u->dp.mode & 1)); // confirmed DP sink
}
static inline int ucsi_usb_role(const QcomUcsi *u) {
    if (!u->status_valid || !u->connected || u->state == kUcsiFailed) return kRoleNone;
    if (u->partner == kUcsiPartnerDfp) return u->usb ? kRoleDevice : kRoleNone;
    return ucsi_dock_host(u, u->dock_host) ? kRoleHost : kRoleNone;
}
static inline void ucsi_apply_conn_status(struct QcomUcsi *u, const uint8_t *mi, unsigned length) {
    if (length < 4) return;
    const uint32_t status = ucsi_get32(mi);
    /* UCSI_CONSTAT: change_connect bit 14, opmode bits 18:16, connected bit 19,
     * power_dir bit 20, partner flag USB bit 21, partner type bits 31:29. */
    const int connected = (int)((status >> 19) & 1u);
    const int connect_change = (int)((status >> 14) & 1u);
    if (!u->status_valid || connected != u->connected || (connect_change && !u->connect_change_latched)) {
        u->connection_generation++;
        u->data_host_requested = u->data_host_error = 0;
        u->dock_host = false;
    }
    u->connect_change_latched = connect_change;
    u->orientation = connected && u->version >= 0x0200 && length >= 11 ? 1 + ((mi[10] >> 6) & 1) : 0;
    u->dp = {};
    if (connected && (status & (1u << 22)) && (u->features & kUcsiCapAltModeDetails))
        u->dp.step = dpPartner;
    u->status = status;
    u->connected = connected;
    u->power_op_mode = (uint8_t)((status >> 16) & 7u);
    u->power_dir = (uint8_t)((status >> 20) & 1u);
    u->usb = (int)((status >> 21) & 1u);
    u->partner = (int)(status >> 29);
    u->status_valid = 1;
    u->dock_host = ucsi_dock_host(u, u->dock_host);
    if (!u->connected) {u->data_host_requested = 0; u->data_host_error = 0;}
}

static inline bool ucsi_status_size(const QcomUcsi *u, unsigned bytes) {
    return bytes >= 4 && bytes <= (u->buffer_bytes == 48 ? 16u : 255u);
}

// An ACKed error, short status and BUSY/CANCEL must share the same budget.
// Never acknowledge the connector change before the status retries finish.
static inline uint32_t ucsi_status_done(QcomUcsi *u, uint8_t *out, bool failed) {
    if (failed && u->status_retries < 2) {
        ++u->status_retries;
        return ucsi_command(u, kUcsiAskStatus, out, 0x12ull | ((uint64_t)u->active_conn << 16));
    }
    u->status_retries = 0;
    if (failed && u->active_conn == 1) {
        const uint8_t disconnected[4] = {};
        ucsi_apply_conn_status(u, disconnected, 4);
    }
    if (u->active_conn == 1) u->resync = false;
    if (u->change_read) {
        u->change_read = 0;
        u->pending_conn_change = 0;
        ++u->changes;
        return ucsi_command(u, kUcsiAckChangeSent, out, kUcsiAckChange);
    }
    u->state = kUcsiReady;
    u->polling = 0;
    return 0;
}
static inline uint32_t ucsi_after_cancel_or_err(struct QcomUcsi *u, int state, uint8_t *out) {
    switch (state) {
    case kUcsiEnableMin:
    case kUcsiGetCap:
    case kUcsiEnabling:
        u->state = kUcsiFailed; u->polling = 0; return 0;
    case kUcsiGetConnCap:
        return ucsi_command(u, kUcsiGetInitStatus, out, 0x12ull | ((uint64_t)u->init_conn_idx << 16));
    case kUcsiGetInitStatus:
        if (u->init_conn_idx < u->num_connectors) {
            u->init_conn_idx++;
            return ucsi_command(u, kUcsiGetConnCap, out, kUcsiCmdGetConnCap | ((uint64_t)u->init_conn_idx << 16));
        }
        u->ntfy_mask = ucsi_supported_ntfy(u->version, u->features);
        return ucsi_command(u, kUcsiEnabling, out, 0x05ull | u->ntfy_mask);
    case kUcsiSetDataHost:
        u->data_host_error = 1; u->role_why = 1u << 31; u->active_conn = 1;
        return ucsi_command(u, kUcsiAskStatus, out, kUcsiStatus);
    case kUcsiAskStatus:
    case kUcsiAckStatus:
        return ucsi_status_done(u, out, true);
    default:
        u->state = u->ready ? kUcsiReady : kUcsiFailed; u->polling = 0; return 0;
    }
}
static inline uint32_t ucsi_busy_cancel(struct QcomUcsi *u, uint8_t *out) {
    u->cmd_had_error = 1;
    u->errors++;
    if (u->state == kUcsiDpQuery || u->state == kUcsiDpAck) u->dp.step = dpIdle;
    u->cancel_next_state = u->state;
    return ucsi_command(u, kUcsiCancelling, out, kUcsiCancel);
}
// Read-only DP1. Partner offsets and connector CAM indices are different namespaces.
// Resolve the current connector index back to a local SVID before interpreting status.
static inline uint64_t ucsi_dp_control(const UcsiDp &d) {
    switch (d.step) {
    case dpPartner: return 0x0101000cull | ((uint64_t)d.offset << 32); // SOP, connector 1, one entry
    case dpCam: return 0x1000e;
    case dpLocal: return 0x0100000cull | ((uint64_t)d.cam << 32);
    case dpConfig: return 0x10018ull | ((uint64_t)d.cam << 24);
    case dpAttention: return 0x10016;
    default: return 0;
    }
}
static inline void ucsi_dp_status(UcsiDp &d, uint32_t status) {
    d.hpd = (status & 0x80) ? 2 : 1;
    d.irq = (status >> 8) & 1;
}
static inline void ucsi_dp_reply(QcomUcsi *u, const uint8_t *mi, unsigned n, bool error) {
    UcsiDp &d = u->dp;
    const unsigned step = d.step;
    d.step = dpIdle;
    if (step == dpConfig && (u->features & kUcsiCapGetAttentionVdo) && (u->status & 8))
        d.step = dpAttention;
    if (error || n > (u->buffer_bytes == 48 ? 16u : 255u)) return;
    switch (step) {
    case dpPartner:
        if (!n || (n == 6 && !ucsi_get16(mi))) {d.capability = 1; break;}
        if (n != 6) break;
        if (ucsi_get16(mi) != 0xff01) {
            if (++d.offset < 16) d.step = dpPartner;
            break;
        }
        d.capability = 2;
        d.mode = ucsi_get32(mi + 2);
        // Sink pin field swaps for a captive plug versus a receptacle.
        if (d.mode & 1) d.pins = (d.mode >> ((d.mode & 64) ? 16 : 8)) & 0x1c;
        d.step = dpCam;
        break;
    case dpCam:
        if (n != 1) break;
        if (mi[0] == 0xff) {d.active = 1; break;} // ambiguous multi-CAM array
        d.cam = mi[0];
        d.step = dpLocal;
        break;
    case dpLocal:
        if (n != 6 || ucsi_get16(mi) != 0xff01) break;
        d.active = 2;
        u->dock_host = ucsi_dock_host(u, u->dock_host);
        if (u->version >= 0x0200) d.step = dpConfig;
        break;
    case dpConfig:
        if (n < 6 || mi[0] != d.cam || n != 6u + 4u * mi[5]) break;
        ucsi_dp_status(d, ucsi_get32(mi + 1));
        if (mi[5] == 1 && (mi[6] & 3) == 2 && (mi[7] & d.pins) &&
            (mi[7] == 4 || mi[7] == 8 || mi[7] == 16)) {
            d.selected = mi[7];
            d.lanes = d.selected == 8 ? 2 : 4;
        }
        break;
    case dpAttention:
        if (n == 11 && ucsi_get16(mi) == d.cam && (mi[2] & 7) == 1 &&
            (ucsi_get32(mi + 3) & 0xffff80dfu) == 0xff018006u)
            ucsi_dp_status(d, ucsi_get32(mi + 7));
        break;
    }
}
/* A complete read answer. */
static inline uint32_t ucsi_advance(struct QcomUcsi *u, uint8_t *out, const uint8_t *buffer) {
    const uint32_t cci = ucsi_get32(buffer + kUcsiOffCci);
    const uint8_t *mi = buffer + kUcsiOffMessageIn;
    u->cci = cci;
    if (!u->version) u->version = ucsi_get16(buffer + kUcsiOffVersion);
    /* Check BUSY: during init/ready commands (non-PPM_RESET), issue CANCEL per UCSI 6.5.2. */
    if (cci & kUcsiCciBusy) {
        if (u->state == kUcsiPostEnableRead || u->state == kUcsiIndRead) {
            // No outstanding command to cancel. Re-read the pending CCI
            // rather than losing the only notification of an unplug.
            u->polling = 1; return 0;
        }
        /* The swap is an exchange with the other side and takes longer than any other command: read on until it is done (ucsi_tick
         * cancels it after kUcsiPollsPerCommand). */
        if (u->state == kUcsiSetDataHost) {u->role_busy++; u->polling = 1; return 0;}
        if (u->state != kUcsiResetting && u->state != kUcsiFirstRead && u->state != kUcsiReady &&
            u->state != kUcsiCancelling && u->state != kUcsiAckCancel) {
            return ucsi_busy_cancel(u, out);
        }
        u->polling = u->state != kUcsiReady;
        return 0;
    }
    const uint32_t conn = (cci >> 1) & 0x7fu;
    if (conn >= 1u && conn <= 3u && !u->change_read && u->ready) {
        u->change_pending = 1;
        u->pending_conn_change = (uint8_t)conn;
    }
    switch (u->state) {
    case kUcsiDpQuery:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            const bool error = (cci & (kUcsiCciError | kUcsiCciNotSupported)) != 0;
            if (error) ++u->errors;
            ucsi_dp_reply(u, mi, (cci >> 8) & 255u, error);
            return ucsi_command(u, kUcsiDpAck, out, kUcsiAckCommand);
        }
        break;
    case kUcsiDpAck:
        if (cci & kUcsiCciAckComplete) {u->state = kUcsiReady; return 0;}
        break;
    case kUcsiFirstRead:
        if (!u->version) {u->state = kUcsiFailed; u->polling = 0; return 0;}
        /* SharkyWoA: if RESET_COMPLETE is latched, clear via SET_NTFY_ENABLE(0) first. */
        if (cci & kUcsiCciResetComplete) return ucsi_command(u, kUcsiClearing, out, kUcsiClearReset);
        return ucsi_command(u, kUcsiResetting, out, kUcsiReset);
    case kUcsiClearing:
        if (cci & kUcsiCciCommandComplete) return ucsi_command(u, kUcsiResetting, out, kUcsiReset);
        break;
    case kUcsiResetting:
        if (cci & kUcsiCciResetComplete) {
            if (cci & (kUcsiCciError | kUcsiCciNotSupported)) {u->errors++; u->state = kUcsiFailed; u->polling = 0; return 0;}
            return ucsi_command(u, kUcsiEnableMin, out, kUcsiCmdEnableMin);
        }
        if ((cci & ~kUcsiCciResetComplete) != 0u && u->polls < 10u) {
            u->polls++;
            return ucsi_write_request(u, out, kUcsiReset);
        }
        break;
    case kUcsiEnableMin:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            if (cci & (kUcsiCciError | kUcsiCciNotSupported)) {u->errors++; u->cmd_had_error = 1;}
            return ucsi_command(u, kUcsiAckEnableMin, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckEnableMin:
        if (cci & kUcsiCciAckComplete) {
            if (u->cmd_had_error) {u->state = kUcsiFailed; u->polling = 0; return 0;}
            return ucsi_command(u, kUcsiGetCap, out, kUcsiGetCapability);
        }
        break;
    case kUcsiGetCap:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            if (cci & (kUcsiCciError | kUcsiCciNotSupported)) {
                u->errors++; u->cmd_had_error = 1;
            } else {
                uint8_t ncon = mi[4] & 0x7fu;
                if (ncon == 0u) ncon = 1u;
                if (ncon > 3u) ncon = 3u;
                u->num_connectors = ncon;
                u->features = ucsi_get16(mi + 5);
            }
            return ucsi_command(u, kUcsiAckGetCap, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckGetCap:
        if (cci & kUcsiCciAckComplete) {
            if (u->cmd_had_error) {u->state = kUcsiFailed; u->polling = 0; return 0;}
            u->init_conn_idx = 1;
            return ucsi_command(u, kUcsiGetConnCap, out, kUcsiCmdGetConnCap | ((uint64_t)u->init_conn_idx << 16));
        }
        break;
    case kUcsiGetConnCap:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            if (cci & (kUcsiCciError | kUcsiCciNotSupported)) {u->errors++; u->cmd_had_error = 1;}
            else if (u->init_conn_idx == 1u) u->last_conn_cap = ucsi_get32(mi);
            return ucsi_command(u, kUcsiAckGetConnCap, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckGetConnCap:
        if (cci & kUcsiCciAckComplete) {
            return ucsi_command(u, kUcsiGetInitStatus, out, 0x12ull | ((uint64_t)u->init_conn_idx << 16));
        }
        break;
    case kUcsiGetInitStatus:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            if ((cci & (kUcsiCciError | kUcsiCciNotSupported)) || !ucsi_status_size(u, (cci >> 8) & 255u)) {
                u->errors++; u->cmd_had_error = 1;
            }
            else if (u->init_conn_idx == 1u) ucsi_apply_conn_status(u, mi, (cci >> 8) & 255u);
            return ucsi_command(u, kUcsiAckInitStatus, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckInitStatus:
        if (cci & kUcsiCciAckComplete) {
            if (u->init_conn_idx < u->num_connectors) {
                u->init_conn_idx++;
                return ucsi_command(u, kUcsiGetConnCap, out, kUcsiCmdGetConnCap | ((uint64_t)u->init_conn_idx << 16));
            }
            u->ntfy_mask = ucsi_supported_ntfy(u->version, u->features);
            return ucsi_command(u, kUcsiEnabling, out, 0x05ull | u->ntfy_mask);
        }
        break;
    case kUcsiEnabling:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            if (cci & (kUcsiCciError | kUcsiCciNotSupported)) {u->errors++; u->cmd_had_error = 1;}
            return ucsi_command(u, kUcsiAckEnable, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckEnable:
        if (cci & kUcsiCciAckComplete) {
            if (u->cmd_had_error) {u->state = kUcsiFailed; u->polling = 0; return 0;}
            u->ready = 1;
            u->resync = !u->status_valid; // retry an unreadable cold-plug status after enabling notifications
            u->state = kUcsiPostEnableRead; u->polls = 0; u->polling = 0;
            return ucsi_read_request(out);
        }
        break;
    case kUcsiPostEnableRead:
    case kUcsiIndRead:
        if (conn >= 1u && conn <= 3u) {
            u->active_conn = (uint8_t)conn;
            u->change_pending = 0;
            u->pending_conn_change = (uint8_t)conn;
            u->change_read = 1;
            return ucsi_command(u, kUcsiAskStatus, out, 0x12ull | ((uint64_t)conn << 16));
        }
        if (u->state == kUcsiIndRead && (cci & (kUcsiCciCommandComplete | kUcsiCciError))) {
            return ucsi_command(u, kUcsiAckStaleCc, out, kUcsiAckCommand);
        }
        u->state = kUcsiReady; u->polling = 0;
        return 0;
    case kUcsiAckStaleCc:
        if (cci & kUcsiCciAckComplete) {
            u->state = kUcsiReady; u->polling = 0;
            return 0;
        }
        break;
    case kUcsiCancelling:
        if (cci & (kUcsiCciCancelComplete | kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            return ucsi_command(u, kUcsiAckCancel, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckCancel:
        if (cci & kUcsiCciAckComplete) {
            return ucsi_after_cancel_or_err(u, u->cancel_next_state, out);
        }
        break;
    case kUcsiAskStatus:
        if ((cci & (kUcsiCciError | kUcsiCciNotSupported)) ||
            ((cci & kUcsiCciCommandComplete) && !ucsi_status_size(u, (cci >> 8) & 255u))) {
            u->errors++; u->cmd_had_error = 1;
            return ucsi_command(u, kUcsiAckStatus, out, kUcsiAckCommand);
        }
        if (cci & kUcsiCciCommandComplete) {
            if (u->active_conn == 1u) ucsi_apply_conn_status(u, mi, (cci >> 8) & 255u);
            return ucsi_command(u, kUcsiAckStatus, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckStatus:
        if (cci & kUcsiCciAckComplete) return ucsi_status_done(u, out, u->cmd_had_error);
        break;
    case kUcsiAckChangeSent:
        if (cci & kUcsiCciAckComplete) {
            u->connect_change_latched = 0;
            if (u->change_pending) {
                const uint8_t next_conn = u->pending_conn_change ? u->pending_conn_change : 1u;
                u->active_conn = next_conn;
                u->change_pending = 0; u->change_read = 1;
                return ucsi_command(u, kUcsiAskStatus, out, 0x12ull | ((uint64_t)next_conn << 16));
            }
            u->state = kUcsiReady; u->polling = 0;
            return 0;
        }
        break;
    case kUcsiReady:
        if (u->change_pending) {
            const uint8_t next_conn = u->pending_conn_change ? u->pending_conn_change : 1u;
            u->active_conn = next_conn;
            u->change_pending = 0; u->change_read = 1;
            return ucsi_command(u, kUcsiAskStatus, out, 0x12ull | ((uint64_t)next_conn << 16));
        }
        return 0;
    case kUcsiSetDataHost:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            if (cci & (kUcsiCciError | kUcsiCciNotSupported)) {u->errors++; u->data_host_error = 1;}
            return ucsi_command(u, kUcsiAckDataHost, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckDataHost:
        if (cci & kUcsiCciAckComplete) {
            if (u->data_host_error) return ucsi_command(u, kUcsiAskError, out, kUcsiGetError);
            u->active_conn = 1;
            return ucsi_command(u, kUcsiAskStatus, out, kUcsiStatus);
        }
        break;
    case kUcsiAskError:
        if (cci & (kUcsiCciCommandComplete | kUcsiCciError | kUcsiCciNotSupported)) {
            u->role_why = cci & (kUcsiCciError | kUcsiCciNotSupported) ? 1u << 30 : ucsi_get16(mi);
            return ucsi_command(u, kUcsiAckError, out, kUcsiAckCommand);
        }
        break;
    case kUcsiAckError:
        if (cci & kUcsiCciAckComplete) {   /* and what the port is now */
            u->active_conn = 1;
            return ucsi_command(u, kUcsiAskStatus, out, kUcsiStatus);
        }
        break;
    default:
        return 0;
    }
    u->polling = 1;   /* state did not advance: tick reads again */
    return 0;
}
/* A message of the USB-C owner. Returns the bytes to send. */
static inline uint32_t ucsi_receive(struct QcomUcsi *u, const uint8_t *data, uint32_t length, uint8_t *out) {
    if (length < 12 || ucsi_get32(data) != QCOM_UCSI_OWNER || u->state == kUcsiIdleOff) return 0;
    const uint32_t opcode = ucsi_get32(data + 8);
    if (u->state == kUcsiFailed) {
        if (!u->ready || opcode != kUcsiOpNotify) return 0;
        // A runtime timeout can recover on a new indication. Clear stale
        // completion first, then refresh connector 1. Never replay SET_UOR.
        u->state = kUcsiReady;
        u->resync = true;
        u->change_pending = u->change_read = u->pending_conn_change = u->notify_pending = 0;
        u->watchdog = u->status_retries = 0;
    }
    if (opcode == kUcsiOpNotify) {
        if (u->state != kUcsiReady) {u->notify_pending = 1; return 0;}
        u->state = kUcsiIndRead;
        u->polls = 0;
        return ucsi_read_request(out);
    }
    if (opcode == kUcsiOpWrite) {
        if (length != 16 || ucsi_get32(data + 12)) {++u->errors; return 0;}
        return u->state == kUcsiReady ? 0 : ucsi_read_request(out);
    }
    if (opcode != kUcsiOpRead || length < 16 + 48) return 0;
    const uint32_t bytes = length - 16;
    if (bytes != 48 && bytes != QCOM_UCSI_V2_BUFFER) return 0;
    if (ucsi_get32(data + length - 4)) {++u->errors; return 0;}
    u->buffer_bytes = bytes;
    u->watchdog = 0;
    const uint32_t result = ucsi_advance(u, out, data + 12);
    if (result || u->state != kUcsiReady) return result;
    if (u->change_pending && u->pending_conn_change) {
        u->active_conn = u->pending_conn_change;
        u->change_pending = 0;
        u->change_read = 1;
        return ucsi_command(u, kUcsiAskStatus, out, 0x12ull | ((uint64_t)u->active_conn << 16));
    }
    if (u->notify_pending) {
        u->notify_pending = 0;
        u->state = kUcsiIndRead;
        u->polls = 0;
        return ucsi_read_request(out);
    }
    if (u->resync) {
        u->active_conn = 1;
        return ucsi_command(u, kUcsiAskStatus, out, kUcsiStatus);
    }
    const uint64_t control = ucsi_dp_control(u->dp);
    return control ? ucsi_command(u, kUcsiDpQuery, out, control) : 0;
}
/* Every kUcsiPollMs while polling is set. Returns the bytes to send. */
static inline uint32_t ucsi_tick(struct QcomUcsi *u, uint8_t *out) {
    if (u->state == kUcsiReady || u->state == kUcsiFailed || u->state == kUcsiIdleOff) return 0;
    // GLINK may drop a write response or a read. Only re-read CCI, never replay SET_UOR.
    if (++u->polls > kUcsiPollsPerCommand) {
        if (u->state == kUcsiDpQuery || u->state == kUcsiSetDataHost) return ucsi_busy_cancel(u, out);
        ++u->errors;
        if (u->ready) {
            const uint8_t disconnected[4] = {};
            ucsi_apply_conn_status(u, disconnected, 4);
        }
        u->state = kUcsiFailed; u->polling = 0;
        return 0;
    }
    if (!u->polling && ++u->watchdog < 25) return 0;
    u->watchdog = 0;
    u->polling = 0;
    return ucsi_read_request(out);
}
/* MiPPS authentication uses the host data role. SET_UOR leaves the power role
 * and the firmware's PD/PPS contract unchanged. Sent once until ucsi_data_host_again, as soon as the port shows a PD contract with a
 * source that is the host; before that and after it the port's status is asked for again. A computer, which says in its offer that it
 * speaks USB, keeps its role: the connection to it would end. */
static inline uint32_t ucsi_request_data_host(struct QcomUcsi *u, uint8_t *out) {
    if (u->state != kUcsiReady || !u->connected || u->data_host_error || u->dock_host ||
        u->partner == kUcsiPartnerUfp || u->partner == kUcsiPartnerCableUfp) return 0;
    if (u->data_host_requested || u->power_op_mode != kUcsiPwrOpModePd || u->partner != kUcsiPartnerDfp) {
        u->active_conn = 1;
        return ucsi_command(u, kUcsiAskStatus, out, kUcsiStatus);
    }
    // Never ask an alternate-mode partner or a port we power to swap data roles.
    if (u->usb || u->power_dir || (u->status & (1u << 22))) {
        u->data_host_error = 1; u->role_why = 1u << 29; return 0;
    }
    u->data_host_requested = 1; u->role_asked++; u->role_why = 0;
    return ucsi_command(u, kUcsiSetDataHost, out, kUcsiDataHost);
}
/* Another try at the handshake: a refusal of the last one no longer counts. */
static inline void ucsi_data_host_again(struct QcomUcsi *u) {
    if (u->state != kUcsiSetDataHost && u->state != kUcsiAckDataHost) u->data_host_requested = u->data_host_error = 0;
}
static inline int ucsi_data_host(const struct QcomUcsi *u) {
    if (u->state == kUcsiFailed || u->data_host_error) return -95;
    if (!u->status_valid || u->state != kUcsiReady) return 0;
    if (!u->connected) return -107;
    return (u->partner == kUcsiPartnerUfp || u->partner == kUcsiPartnerCableUfp) ? 1 : 0;
}
#endif
