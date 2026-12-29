#!/usr/bin/env python3
"""Host checks of package/LiuqinSleep.h (the pins while the system sleeps, the power key's hold) and package/LidClamshell.h's lid messages and backlight."""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = r"""
#include <stdio.h>
#include <stdlib.h>
#include "LiuqinSleep.h"
#include "LidClamshell.h"
static unsigned checks;
static void check(bool ok, const char *what) {++checks; if (!ok) {fprintf(stderr, "FAIL: %s\n", what); exit(1);}}
// The presses macOS sees for a key held from 1000 to `up`, looked at every `step`: how long the reported one lasts, and how many there are.
static void press(uint64_t up, uint64_t step, uint64_t *length, unsigned *count) {
    uint64_t until = 0, began = 0;
    bool reported = false;
    *length = 0; *count = 0;
    for (uint64_t now = 0; now < 5000; now += step) {
        const bool next = lq_power_key_hold(now >= 1000 && now < up, reported, now, 420, &until);
        if (next && !reported) {began = now; ++*count;}
        if (!next && reported) *length = now - began;
        reported = next;
    }
    check(!reported && !until, "the key comes up");
}
// A press from 1000 to `up`, reported as macOS sees it (at least 420): when sleep is asked for, 0 if never. lit: from when the panel is
// lit; answered: when macOS announces a sleep of its own, which it takes back 100 later.
static uint64_t unanswered(uint64_t up, uint64_t lit, uint64_t answered, uint64_t step) {
    struct lq_power_press p = {0};
    uint64_t until = 0, asked = 0;
    bool reported = false;
    unsigned times = 0;
    for (uint64_t now = 0; now < 9000; now += step) {
        reported = lq_power_key_hold(now >= 1000 && now < up, reported, now, 420, &until);
        const bool sleeping = answered && now >= answered && now < answered + 100;
        if (lq_power_press_unanswered(&p, reported, now, now >= lit && !sleeping, answered && now >= answered, 1000, 700)) {asked = now; ++times;}
    }
    check(times <= 1, "asked for once");
    return asked;
}
// A sleep that ends at 1000, then a frame every `every` (0: none). The screen is locked at `lock` (0: never). When the panel is lit, and whether
// the frame it shows then was drawn after the lock.
static uint64_t woken(struct lid_backlight_lock *s, uint64_t base, uint64_t lock, unsigned every, bool *exposed) {
    uint32_t frames = 0, at_wake = 0, at_lock = 0;
    lid_backlight_slept(s, base);
    for (uint64_t t = base + 1;; ++t) {
        const uint64_t ms = t - base;
        if (lock && ms == lock) {lid_backlight_session(s, true, true, frames, t); at_lock = frames;}
        if (ms == 1000) {lid_backlight_woke(s, t); at_wake = frames;}
        if (ms < 1000) continue;
        if (every && ms % every == 0) ++frames;
        if (ms % 20 || !lid_backlight_wake_ready(true, at_wake, frames, ms - 1000) || !lid_backlight_lock_ready(s, true, frames, t)) continue;
        *exposed = !s->locked || (every && frames == at_lock);
        return ms - 1000;
    }
}
static void unlocked(struct lid_backlight_lock *s, uint64_t t) {lid_backlight_session(s, true, false, 0, t);}
int main(void) {
    unsigned usable = 0;
    for (uint32_t pin = 0; pin < 400; ++pin) {
        const bool secure = (pin >= 28 && pin <= 31) || (pin >= 36 && pin <= 39);
        check(lq_sleep_pin_usable(pin) == (pin < 210 && !secure), "secure and absent pins are never touched");
        usable += lq_sleep_pin_usable(pin);
        for (uint32_t cfg = 0; cfg < 256; ++cfg)
            check(lq_sleep_pin_masked(pin, cfg) == (pin != 10 && pin < 210 && !secure && (cfg & 1) && cfg >> 5 == 3),
                  "enabled interrupts of this processor go off, the lid's stays");
    }
    check(usable == 202, "eight secure pins");
    for (uint32_t cfg = 0; cfg < 4096; ++cfg) {
        const uint32_t shut = lq_sleep_lid_cfg(cfg, true), open = lq_sleep_lid_cfg(cfg, false);
        check((shut & 0xff) == 0x72, "closed: high level, to this processor, not yet enabled");
        check((open & 0xff) == 0x7e, "open: both edges, to this processor, not yet enabled");
        check((shut & ~0xffu) == (cfg & ~0xffu) && (open & ~0xffu) == (cfg & ~0xffu), "the other bits stay");
    }
    // The ninth start: slept by the power key with the lid open, the lid's pin interrupted at once and every wait ended within 1 ms.
    bool was_closed = false;
    for (unsigned i = 0; i < 5; ++i) check(!lq_sleep_lid_wakes(false, &was_closed), "an open lid that did not move wakes nothing");
    check(!lq_sleep_lid_wakes(true, &was_closed) && was_closed, "closing it wakes nothing");
    check(lq_sleep_lid_wakes(false, &was_closed), "opening it then does");
    was_closed = true;
    check(lq_sleep_lid_wakes(false, &was_closed), "closed as the wait began: opening it wakes");
    for (uint64_t step = 1; step <= 50; ++step)
        for (uint64_t up = 1050; up < 3000; up += 37) {
            uint64_t length; unsigned count;
            press(up, step, &length, &count);
            check(count == 1, "one press is reported once");
            check(length >= 420 && length >= up - 1000 - step, "a short press lasts long enough for loginwindow, a long one as long as it is");
            check(length <= (up - 1000 > 420 ? up - 1000 : 420) + 2 * step, "and not longer");
        }
    struct lid_clamshell lid = LID_CLAMSHELL_INIT;
    check(lid_clamshell_step(&lid, false) == LidClamshellNone, "an open lid at the start is not told");
    check(lid_clamshell_step(&lid, true) == LidClamshellClosed && lid_clamshell_step(&lid, true) == LidClamshellNone, "closed, told once");
    check(lid_clamshell_step(&lid, false) == LidClamshellOpened && lid_clamshell_step(&lid, false) == LidClamshellNone, "opened, told once");
    struct lid_clamshell shut = LID_CLAMSHELL_INIT;
    check(lid_clamshell_step(&shut, true) == LidClamshellClosed, "a closed lid at the start is told");
    for (uint64_t step = 1; step <= 50; step += 7) {
        for (uint64_t up = 1050; up < 1900; up += 50) {
            const uint64_t asked = unanswered(up, 0, 0, step), end = up < 1420 ? 1420 : up;
            check(asked >= end + 700 && asked <= end + 700 + 3 * step, "a press on the locked screen asks for sleep once macOS had its time");
            check(!unanswered(up, 0, end + 20, step), "macOS's own sleep is left alone, taken back or not");
            check(!unanswered(up, 1100, 0, step), "a press that lights the panel asks for nothing");
        }
        check(!unanswered(2100, 0, 0, step) && !unanswered(6000, 0, 0, step), "a long press belongs to the restart dialog");
    }
    // The ninth start: the display asked for darkness and, 3.5 s later, for light, 26 s before the system said that it was awake.
    check(lid_backlight_relit(0, 2047, true, false), "light asked for after darkness ends the hold of a sleep not reached");
    check(!lid_backlight_relit(2047, 1800, true, false), "a level that follows another lit one does not");
    check(!lid_backlight_relit(2047, 0, true, false) && !lid_backlight_relit(0, 0, true, false), "darkness does not");
    check(!lid_backlight_relit(0, 2047, false, false), "nothing is held while the system is awake");
    check(!lid_backlight_relit(0, 2047, true, true), "a wake that waits for the display is left alone");
    struct lid_backlight_lock lock = LID_BACKLIGHT_LOCK_INIT;
    bool exposed = false;
    check(woken(&lock, 0, 0, 8, &exposed) <= 40, "the login page waits for its frames only");
    uint64_t t = 100000;
    for (unsigned every = 8; every < 200; every += 7)
        for (uint64_t at = 100; at < 3500; at += 60, t += 30000) {
            unlocked(&lock, t);
            const uint64_t lit = woken(&lock, t, at, every, &exposed), least = at > 1000 ? at - 1000 : 0;
            check(!exposed, "the desktop is not shown before the lock");
            check(lit >= least && lit <= least + 2 * every + 40, "and the lock screen is not kept back");
        }
    unlocked(&lock, t);
    check(woken(&lock, t, 1300, 0, &exposed) <= 1520, "a lock that draws nothing new is shown all the same");
    t += 30000; unlocked(&lock, t);
    check(woken(&lock, t, 0, 8, &exposed) == LID_BACKLIGHT_LOCK_TIMEOUT_MS, "no lock at all: the panel comes back in the end");
    check(woken(&lock, t + 5000, 0, 8, &exposed) == LID_BACKLIGHT_LOCK_TIMEOUT_MS, "a short time awake says nothing about the setting");
    t += 60000;
    check(woken(&lock, t, 0, 8, &exposed) <= 40, "somebody without a password after a sleep waits once");
    lid_backlight_session(&lock, true, true, 0, t + 5000); unlocked(&lock, t + 9000);
    check(woken(&lock, t + 60000, 1500, 8, &exposed) >= 500 && !exposed, "until the screen is locked again");
    printf("sleep: PASS (%u checks)\n", checks);
    return 0;
}
"""
with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / 'main.c'
    source.write_text(MAIN)
    subprocess.run([os.environ.get('CC') or 'cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-fsanitize=address,undefined', '-I',
                    str(ROOT / 'package'), str(source), '-o', folder + '/t'], check=True)
    subprocess.run([folder + '/t'], check=True)
