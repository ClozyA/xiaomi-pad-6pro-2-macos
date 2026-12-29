// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>

enum Role {kRoleNone, kRoleDevice, kRoleHost};

// All calls under the role lock. Blocking IOKit operations run between begin and finish.
struct UsbRole {
    struct Request {int role; uint64_t generation;};
    int wanted, applied;
    uint64_t generation, settled;
    unsigned failures;

    bool request(int role, bool newCable = false) {
        if (role == wanted && !newCable) return false;
        wanted = role;
        ++generation;
        failures = 0;
        return true;
    }
    bool pending() const {return generation != settled && failures < 4;}
    unsigned delayMs() const {return pending() && failures ? 100u << (failures - 1) : 0;}
    Request begin() {
        applied = kRoleNone;
        return {wanted, generation};
    }
    // Return the role to tear down, including successful but superseded starts.
    int finish(Request r, bool success) {
        if (r.generation != generation) return r.role;
        if (!success) {++failures; return r.role;}
        applied = r.role;
        settled = generation;
        failures = 0;
        return kRoleNone;
    }
};
