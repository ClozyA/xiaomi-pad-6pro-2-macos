#ifndef SHENG_TOUCH_DOZE_H
#define SHENG_TOUCH_DOZE_H

#include <stdint.h>
#ifndef __cplusplus
#include <stdbool.h>
#endif

// Only the touch thread changes this state. All times are absolute clock ticks.
struct touch_doze_state {
    uint64_t deadline;
    bool asked;
    bool dozeDisabled;
};

enum touch_doze_action {TouchDozeNone, TouchDozeAttempt, TouchDozeWake};

static inline enum touch_doze_action touch_doze_wake(struct touch_doze_state *state, uint64_t now,
                                                     uint64_t idle, bool activity, bool sleeping)
{
    if (state->dozeDisabled) return TouchDozeNone;
    // Never discard an outstanding command on a long gap, even across suspend.
    if (sleeping) {
        state->deadline = now + idle;
        return TouchDozeNone;
    }
    if (state->asked) return activity || now >= state->deadline ? TouchDozeWake : TouchDozeNone;
    if (activity) state->deadline = now + idle;
    return now >= state->deadline ? TouchDozeAttempt : TouchDozeNone;
}

// A failed entry can also mean the command took effect but its ACK was lost.
// Latch before returning the single reload request, even if that reload fails.
static inline bool touch_doze_result(struct touch_doze_state *state, enum touch_doze_action action,
                                     uint64_t now, uint64_t budget_end, uint64_t idle,
                                     uint64_t watchdog, bool success)
{
    if (state->dozeDisabled || action == TouchDozeNone) return false;
    if (!success || now >= budget_end) {
        state->dozeDisabled = true;
        state->asked = false;
        return true;
    }
    state->asked = action == TouchDozeAttempt;
    state->deadline = now + (state->asked ? watchdog : idle);
    return false;
}

#endif
