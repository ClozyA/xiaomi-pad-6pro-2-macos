// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

// DisplayTimingProbe runs once before the display and frequency governors
// start. A request for a hardware switch must never publish an unverified Hz.
extern "C" unsigned liuqin_tm_scan_hz(void);

namespace liuqin {
struct Refresh {
    unsigned hz;
    bool fallback;

    unsigned periodNs() const { return 1000000000u / hz; }
    // Keep the existing idle timeout and 60 Hz cadence. Round active high
    // refresh windows to the nearest millisecond for InputWake::wait.
    unsigned pollMs(bool active) const {
        return active && hz > 60 ? (periodNs() + 500000) / 1000000 : 16;
    }
};

// Parse whole tokens because the numeric boot parser also accepts prefixes,
// suffixes and overflowing integers.
inline Refresh requestedRefresh(const char *args) {
    unsigned hz = 0;
    bool seen = false, fixed = false;
    if (!args) return {60, true};
    while (*args) {
        if (*args == ' ' || *args == '\t') { ++args; continue; }
        const char *start = args;
        while (*args && *args != ' ' && *args != '\t') ++args;
        const auto len = args - start;
        if (len < 5 || __builtin_memcmp(start, "vsync", 5)) continue;
        if (len == 5 || start[5] == '=') {
            if (seen) return {60, true};
            seen = true;
            if (len == 8 && !__builtin_memcmp(start + 6, "60", 2)) hz = 60;
            if (len == 9 && !__builtin_memcmp(start + 6, "120", 3)) hz = 120;
            if (len == 9 && !__builtin_memcmp(start + 6, "144", 3)) hz = 144;
        } else if (len >= 11 && !__builtin_memcmp(start, "vsync-fixed", 11) &&
                   (len == 11 || start[11] == '=')) {
            if (fixed || len != 13 || start[12] != '1') return {60, true};
            fixed = true;
        }
    }
    if (!hz || (hz > 60 && !fixed)) return {60, true};
    return {hz, false};
}

enum class TmRequest { Off, Invalid, Probe, Hz120 };

// Require a single, explicit opt-in. A touch firmware selection by itself
// cannot identify a panel. The physical mode also needs a matching handoff.
inline TmRequest tmRequest(const char *args, Refresh requested, bool menu = false) {
    const char *p = args;
    if (!p) return TmRequest::Off;
    TmRequest result = TmRequest::Off;
    bool tm = false, inherited = false, invalid = false, fixed = false;
    while (*p) {
        if (*p == ' ' || *p == '\t') { ++p; continue; }
        const char *start = p;
        while (*p && *p != ' ' && *p != '\t') ++p;
        const auto len = p - start;
        auto key = [&](const char *s, int n) {
            return len >= n && (len == n || start[n] == '=') && !__builtin_memcmp(start, s, unsigned(n));
        };
        if (key("vsync-fixed", 11)) fixed = true;
        if (key("tm-dsi", 6)) {
            if (menu) return TmRequest::Invalid;
            if (result != TmRequest::Off) return TmRequest::Invalid;
            if (len == 12 && !__builtin_memcmp(start + 7, "probe", 5)) result = TmRequest::Probe;
            else if (len == 10 && !__builtin_memcmp(start + 7, "120", 3)) result = TmRequest::Hz120;
            else return TmRequest::Invalid;
        } else if (key("touch-fw", 8)) {
            invalid |= tm || len != 10 || start[9] != '1';
            tm = true;
        } else if (key("dpu-scanout", 11)) {
            invalid |= inherited || len != 13 || start[12] != '0';
            inherited = true;
        } else if (key("dpu", 3)) invalid = true;
    }
    if (menu) {
        return !invalid && tm && inherited && fixed && !requested.fallback && requested.hz == 60
            ? TmRequest::Hz120 : TmRequest::Invalid;
    }
    if (result == TmRequest::Off) return result;
    if (invalid || !tm || !inherited || requested.fallback ||
        requested.hz != (result == TmRequest::Probe ? 60u : 120u)) return TmRequest::Invalid;
    return result;
}

inline Refresh refresh(const char *args) {
    const auto requested = requestedRefresh(args);
    const auto request = tmRequest(args, requested);
    if (request == TmRequest::Invalid ||
        (request == TmRequest::Hz120 && liuqin_tm_scan_hz() != 120)) return {60, true};
    if (request == TmRequest::Off && requested.hz == 60 && !requested.fallback &&
        liuqin_tm_scan_hz() == 120 && tmRequest(args, requested, true) == TmRequest::Hz120)
        return {120, false};
    return requested;
}
} // namespace liuqin

extern "C" char *PE_boot_args(void);
