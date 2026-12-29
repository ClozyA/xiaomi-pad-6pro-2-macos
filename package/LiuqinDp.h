// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>

// SM8475 liuqin, port zero of PMIC_RTR_ADSP_APPS. See docs/USB-DP.md.
// The battery work loop is the sole PAN writer. No PHY or display work
// happens in a DSP callback or under the USB role lock.
namespace liuqin_dp {
enum class Mode { Off, Detect, Aux, Pattern, Mirror };
enum class Phase : unsigned {
    Off, Waiting, Detected, Usb, Mux, Clock, Phy, Aux, Dpcd, Edid, Unsupported,
    Training, Timing, Pattern, Buffer, Busy, Scan, Mirror, Suspended, StopFailed, Probed
};

// FSA4480 on i2c5@994000 shares the controller with the eUSB2 repeater.
// Refuse an active analog audio accessory before routing SBU and USB.
template<class Read, class Write, class Delay>
bool switchAux(unsigned orientation, unsigned pin, Read get, Write set, Delay wait) {
    uint8_t id = 0, enable = 0, select = 0;
    if (orientation > 2 || (orientation && (pin < 3 || pin > 6)) || !get(0, id) || id == 255 || !get(4, enable) ||
        !get(5, select) || (enable & 7) || (select & 7)) return false;
    auto program = [&](uint8_t sel, uint8_t en) {
        if (!set(4, uint8_t(enable & ~0x60))) return false;
        wait(35);
        if (!set(5, sel) || !set(4, en)) return false;
        wait(15);
        uint8_t a = 0, b = 0;
        return get(4, a) && get(5, b) && a == en && b == sel;
    };
    // C/E are dedicated DP. D/F are combined DP + USB assignments.
    const unsigned usb = !orientation || !(pin & 1) ? 0x18 : 0;
    if (program(uint8_t(usb | (orientation == 2 ? 0x60 : 0)),
                uint8_t(usb | (orientation ? 0xe0 : 0x80)))) return true;
    program(0x18, 0x98);
    return false;
}

// DPU8 uses 32-bit scan addresses. Accept only the firmware's physical
// aperture, with unambiguous entries for both display stream IDs.
template<class Read>
bool identity(Read read) {
    const uint32_t id0 = read(0x20), id1 = read(0x24);
    const unsigned groups = id0 & 255, banks = id1 & 255, pages = 1u << (((id1 >> 28) & 7) + 1);
    if (!groups || groups > 128 || !banks || banks > 128 || (id1 >> 31) ||
        (pages + banks) * 4096 > 0xd0000) return false;
    unsigned matched = 0;
    for (unsigned i = 0; i < groups; ++i) {
        const uint32_t smr = read(0x800 + 4 * i);
        if (!(smr >> 31)) continue;
        for (unsigned k = 0; k < 2; ++k) {
            if ((smr ^ (0x2800 + 2 * k)) & 0x7fff & ~(smr >> 16)) continue;
            if (matched & (1u << k)) return false;
            matched |= 1u << k;
            const uint32_t route = read(0xc00 + 4 * i), bank = route & 255;
            const unsigned type = route >> 16 & 3;
            if (type == 1) continue; // explicit bypass
            if (type || bank >= banks || ((read(0x1000 + 4 * bank) >> 16) & 3) != 1) return false;
            const unsigned cb = (pages + bank) * 4096;
            if ((read(cb) & 1) || (read(cb + 0x58) & 0x7fe)) return false;
        }
    }
    return matched == 3;
}

inline Mode mode(const char *args) {
    Mode pick = Mode::Off;
    bool usb = false, inherited = false;
    if (!args) return pick;
    while (*args) {
        if (*args == ' ' || *args == '\t') { ++args; continue; }
        const char *a = args;
        while (*args && *args != ' ' && *args != '\t') ++args;
        const auto n = args - a;
        auto key = [&](const char *name, int k) {
            return n >= k && (n == k || a[k] == '=') && !__builtin_memcmp(a, name, unsigned(k));
        };
        if (key("usb", 3)) {
            if (usb || n != 5 || a[4] != '1') return Mode::Off;
            usb = true;
        } else if (key("usb-host", 8) || key("usb-back", 8) || key("dpu", 3)) return Mode::Off;
        else if (key("dpu-scanout", 11)) {
            if (inherited || n != 13 || a[12] != '0') return Mode::Off;
            inherited = true;
        } else if (key("usb-dp", 6)) {
            if (pick != Mode::Off) return Mode::Off;
            if (n == 13 && !__builtin_memcmp(a + 7, "detect", 6)) pick = Mode::Detect;
            else if (n == 10 && !__builtin_memcmp(a + 7, "aux", 3)) pick = Mode::Aux;
            else if (n == 14 && !__builtin_memcmp(a + 7, "pattern", 7)) pick = Mode::Pattern;
            else if (n == 13 && !__builtin_memcmp(a + 7, "mirror", 6)) pick = Mode::Mirror;
            else return Mode::Off;
        }
    }
    return usb && inherited ? pick : Mode::Off;
}

constexpr uint32_t kOwner = 32780, kWrite = 0x15, kNotify = 0x16, kEnable = 0x10, kAck = 0x11;
constexpr uint32_t kHpd = 1 << 8, kIrq = 1 << 9;
// Each PAN packet carries a pulse, not a sampled IRQ level. Docks do not
// necessarily send a deassert message between two pulses. A rising HPD is
// allowed to complete a session that has already powered AUX for this plug.
struct Change {bool restart, irq, wake;};
inline Change change(unsigned old, unsigned event) {
    const bool route = (old ^ event) & ~(kHpd | kIrq);
    const bool down = (old & kHpd) && !(event & kHpd);
    const bool irq = (event & (kHpd | kIrq)) == (kHpd | kIrq);
    return {route || down, irq, old != event || irq};
}
inline uint32_t read32(const uint8_t *p) {
    return p[0] | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24;
}
inline void put32(uint8_t *p, uint32_t v) {
    for (unsigned i = 0; i < 4; ++i) p[i] = uint8_t(v >> (8 * i));
}

// pmic_glink_altmode.c, SC8280XP notification layout on liuqin. PAN pin
// numbers are 1-based ordinals, not the bit fields of UCSI GET_CAM_CS.
// Orientation 0/1 means CC1/CC2. 2 is a disconnect, never a direction.
inline uint32_t signal(uint32_t opcode, const uint8_t *body) {
    const unsigned pin = body[8] & 63;
    if ((opcode >> 16) != 0xff01 || body[1] > 1 || pin < 3 || pin > 6) return 0;
    return (1u + body[1]) | (pin << 4) | (body[8] & 64 ? kHpd : 0) |
           (body[8] & 128 ? kIrq : 0);
}

struct Pan {
    uint32_t event, notifications, errors;
    unsigned pending, sent, attempts;
    bool enabled;

    // PAN_EN and PAN_ACK have indistinguishable replies. Serialize them,
    // including a plug arriving before the PAN_EN response.
    unsigned send(uint8_t *out) {
        if (sent || (!pending && (enabled || attempts >= 3))) return 0;
        sent = pending ? kAck : kEnable;
        if (pending) --pending;
        ++attempts;
        put32(out, kOwner);
        put32(out + 4, 1);
        put32(out + 8, kWrite);
        put32(out + 12, sent);
        put32(out + 16, 0); // port zero, or PAN_EN reserved arg
        put32(out + 20, 0);
        return 24;
    }
    unsigned expire(uint8_t *out) {
        if (!sent) return 0;
        ++errors;
        if (sent == kAck && attempts < 3) ++pending;
        if (enabled && (sent == kEnable || attempts >= 3)) attempts = 0;
        sent = 0;
        return send(out);
    }
    unsigned receive(const uint8_t *data, unsigned bytes, uint8_t *out) {
        if (bytes < 12 || read32(data) != kOwner) return 0;
        const uint32_t op = read32(data + 8);
        if (op == kWrite && read32(data + 4) == 1 && sent) {
            if (bytes != 12 && bytes != 16) return 0;
            if (bytes == 16 && read32(data + 12)) return expire(out);
            if (sent == kEnable) enabled = true;
            sent = attempts = 0;
            return send(out);
        }
        if ((op & 255) != kNotify || read32(data + 4) != 2 || bytes != 32 || data[12]) return 0;
        enabled = true;
        ++notifications;
        event = signal(op, data + 12); // includes non-DP, HPD low and detach
        if (pending < 16) ++pending;
        else ++errors;
        return send(out);
    }
};

// DP status is independent of UCSI capabilities and the USB data role.
// Published with atomic loads/stores, sampled on demand by LiuqinStatus.
enum Stat : unsigned {
    Event, Stage, LinkRate, Lanes, Width, Height, Frames, Attempts, PanCount, PanErrors,
    AuxStatus, LinkStatus, EdidModes, Count
};
extern uint32_t stats[Count];
inline void publish(Stat s, uint32_t value) { __atomic_store_n(&stats[s], value, __ATOMIC_RELEASE); }
inline uint32_t sample(Stat s) { return __atomic_load_n(&stats[s], __ATOMIC_ACQUIRE); }
void notify(uint32_t event);
void start(Mode);
void sleepChanged();
} // namespace liuqin_dp
