// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

// A software presentation target only. Parse whole tokens because the numeric
// boot parser also accepts prefixes, suffixes and overflowing integers.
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

inline Refresh refresh(const char *args) {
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
} // namespace liuqin

extern "C" char *PE_boot_args(void);
