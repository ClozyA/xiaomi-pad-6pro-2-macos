// SPDX-License-Identifier: BSD-2-Clause-Patent
// What the start page is to start next time without asking, left by macOS: two cells of the power chip's memory that survives a restart
// (SID 0, peripheral 0x71, the one with the reboot reason at 0x48), a value and its complement. Whatever else is found there is somebody
// else's: it is no request, and it is not written over. A pair that is lost or half written only means the usual start.
// The idea and the two cells are those of yzddmr6/onepluspad-2pro-macos (boot/stage0/handoff.h).
#ifndef NEXT_START_H
#define NEXT_START_H

enum {NS_CELL = 0x50, NS_NONE = 0, NS_SETUP = 3, NS_MOST = 3, NS_TM120 = 0x78};   // the systems of the start page counted from 1: macOS, Android, installer

struct ns_cells {   // both return 0 when the power chip answered
    int (*read)(void *context, unsigned char cell, unsigned char *value);
    int (*write)(void *context, unsigned char cell, unsigned char value);
    void *context;
};

static inline int ns_known(unsigned value) {return (value > NS_NONE && value <= NS_MOST) || value == NS_TM120;}

// The request, or NS_NONE; -1 when the cells hold something else, -2 when they cannot be read.
static inline int ns_get(const struct ns_cells *c) {
    unsigned char value = 0, inverse = 0;
    if (c->read(c->context, NS_CELL, &value) || c->read(c->context, NS_CELL + 1, &inverse)) return -2;
    if (!value && (!inverse || ns_known((unsigned char)~inverse))) return NS_NONE;   // empty, or this file's writes cut short
    return ns_known(value) && inverse == (unsigned char)~value ? value : -1;
}

// 0 when the cells hold VALUE (NS_NONE to take a request back), read back.
static inline int ns_set(const struct ns_cells *c, int value) {
    const int before = ns_get(c);
    if (value != NS_NONE && !ns_known((unsigned)value)) return -1;
    if (before < 0) return before;
    // The value comes last and goes first, so that no moment in between looks like a request.
    if (c->write(c->context, NS_CELL, 0) || c->write(c->context, NS_CELL + 1, value ? (unsigned char)~value : 0) ||
        (value && c->write(c->context, NS_CELL, (unsigned char)value))) return -2;
    return ns_get(c) == value ? 0 : -2;
}

// The request, taken: it counts once. One that cannot be taken back is not followed, or every start would.
static inline int ns_take(const struct ns_cells *c) {
    const int value = ns_get(c);
    // Leave the display request for macOS. It never selects an OS.
    return value > NS_NONE && value <= NS_MOST && !ns_set(c, NS_NONE) ? value : NS_NONE;
}
#endif
