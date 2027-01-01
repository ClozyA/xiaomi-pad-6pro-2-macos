// SPDX-License-Identifier: BSD-2-Clause-Patent
// What the start page is to start next time without asking, left by macOS: two cells of the power chip's memory that survives a restart
// (SID 0, peripheral 0x71, the one with the reboot reason at 0x48), a value and its complement. Whatever else is found there is somebody
// else's: it is no request, and it is not written over. A pair that is lost or half written only means the usual start.
// The idea and the two cells are those of yzddmr6/onepluspad-2pro-macos (boot/stage0/handoff.h).
#ifndef NEXT_START_H
#define NEXT_START_H

// 1..3 are the menu entries. The preview request is a separate encoding of the installer, never a menu index.
enum {NS_CELL = 0x50, NS_NONE = 0, NS_SETUP = 3, NS_MOST = 3, NS_SETUP_PRE = 0x53, NS_TM120 = 0x78};

struct ns_cells {   // both return 0 when the power chip answered
    int (*read)(void *context, unsigned char cell, unsigned char *value);
    int (*write)(void *context, unsigned char cell, unsigned char value);
    void *context;
};

static inline int ns_boot(unsigned value) {return (value > NS_NONE && value <= NS_MOST) || value == NS_SETUP_PRE;}
static inline int ns_known(unsigned value) {return ns_boot(value) || value == NS_TM120;}

struct ns_pair { unsigned char value, inverse; };

// Keep the exact bytes, including a recognized interrupted clear.
static inline int ns_snapshot(const struct ns_cells *c, struct ns_pair *p) {
    if (c->read(c->context, NS_CELL, &p->value) || c->read(c->context, NS_CELL + 1, &p->inverse)) return -2;
    if (!p->value && (!p->inverse || ns_known((unsigned char)~p->inverse))) return NS_NONE;
    return ns_known(p->value) && (p->inverse ^ p->value) == 255 ? p->value : -1;
}
static inline int ns_get(const struct ns_cells *c) {
    struct ns_pair p;
    return ns_snapshot(c, &p);
}

// Invalidate first, commit last. Verify both bytes even when clearing.
static inline int ns_write_pair(const struct ns_cells *c, struct ns_pair p) {
    struct ns_pair check;
    if (c->write(c->context, NS_CELL, 0) || c->write(c->context, NS_CELL + 1, p.inverse) ||
        (p.value && c->write(c->context, NS_CELL, p.value))) return -2;
    return ns_snapshot(c, &check) >= 0 && check.value == p.value && check.inverse == p.inverse ? 0 : -2;
}

// -2: failed, original pair restored. -3: restoration could not be verified.
static inline int ns_replace(const struct ns_cells *c, struct ns_pair before, int value) {
    const struct ns_pair next = {(unsigned char)value, (unsigned char)(value ? ~value : 0)};
    if (!ns_write_pair(c, next)) return 0;
    return ns_write_pair(c, before) ? -3 : -2;
}
static inline int ns_set(const struct ns_cells *c, int value) {
    struct ns_pair before;
    if (value != NS_NONE && !ns_known((unsigned)value)) return -1;
    const int old = ns_snapshot(c, &before);
    return old < 0 ? old : ns_replace(c, before, value);
}

// The request, taken: it counts once. One that cannot be taken back is not followed, or every start would.
static inline int ns_take(const struct ns_cells *c) {
    struct ns_pair before;
    const int value = ns_snapshot(c, &before);
    // Leave the display request for macOS. It never selects an OS.
    return ns_boot((unsigned)value) && !ns_replace(c, before, NS_NONE) ? value : NS_NONE;
}
#endif
