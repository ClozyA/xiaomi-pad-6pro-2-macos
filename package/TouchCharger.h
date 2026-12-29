// SPDX-License-Identifier: BSD-2-Clause-Patent
// Charger noise-immunity state tracking for the NT36532 touch controller (TouchProbe.cpp).
// Host-tested by scripts/check-touch-charger.py.
//
// While a USB/AC charger is attached, switching-supply common-mode noise couples into the
// capacitive panel and causes the NT36532 firmware to drop finger tracking mid-drag / mid-hold
// unless the host notifies it with EVENT_MAP_HOST_CMD 0x53 (charger on) and 0x51 (charger off).
// Firmware reloads reset the IC back to battery mode, so applied state must be invalidated
// after every reload and re-synced from the touch thread.
#ifndef LIUQIN_TOUCH_CHARGER_H
#define LIUQIN_TOUCH_CHARGER_H
#include <stdint.h>
#ifndef __cplusplus
#include <stdbool.h>
#endif

enum touch_charger_state {
    TouchChargerUnknown = -1,
    TouchChargerOff = 0,
    TouchChargerOn = 1,
};

struct touch_charger {
    int wanted;
    int applied;
    uint32_t changes;
    uint32_t failures;
    int last_rc;
};

#define TOUCH_CHARGER_INIT { TouchChargerUnknown, TouchChargerUnknown, 0u, 0u, 0 }

static inline bool touch_charger_update(struct touch_charger *c, int online)
{
    const int next = online ? TouchChargerOn : TouchChargerOff;
    const bool changed = c->wanted != next;
    c->wanted = next;
    return changed || c->applied != next;
}

static inline void touch_charger_invalidate(struct touch_charger *c)
{
    c->applied = TouchChargerUnknown;
}

static inline bool touch_charger_needs_sync(const struct touch_charger *c, bool enabled)
{
    return enabled && c->wanted != TouchChargerUnknown && c->wanted != c->applied;
}

static inline void touch_charger_record(struct touch_charger *c, int rc)
{
    c->last_rc = rc;
    if (rc == 0) {
        c->applied = c->wanted;
        ++c->changes;
    } else {
        ++c->failures;
    }
}

#endif
