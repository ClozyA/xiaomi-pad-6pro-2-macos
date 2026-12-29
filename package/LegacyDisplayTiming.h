// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>

// The inherited GOP path has no latch interrupt. Keep validation and successful
// transfer callbacks separate: a swap can retire before the GPU copy finishes.
// A query samples the last window and enables collection for 15 seconds.
// No timer, allocation, extra clock read or waiting in the display callback.
enum { LQ_GOP_EVENTS = 4096, LQ_GOP_WINDOW_US = 15000000 };
struct lq_gop_sample {
    uint64_t version, now_us, session, written, lost;
    uint64_t events[LQ_GOP_EVENTS]; // (mach absolute microseconds << 1) | completed
};
struct lq_gop_recorder {
    uint64_t until_us, lost;
    unsigned busy;
    struct lq_gop_sample sample;
};

static inline void lq_gop_record(struct lq_gop_recorder *r, unsigned stage, uint64_t now) {
    if ((stage != 0 && stage != 2) || now >= __atomic_load_n(&r->until_us, __ATOMIC_ACQUIRE)) return;
    if (__atomic_exchange_n(&r->busy, 1u, __ATOMIC_ACQUIRE)) {
        __atomic_fetch_add(&r->lost, 1ull, __ATOMIC_RELAXED);
        return;
    }
    struct lq_gop_sample *s = &r->sample;
    // A callback preempted across a snapshot must not enter the new window.
    if (now < s->now_us) __atomic_fetch_add(&r->lost, 1ull, __ATOMIC_RELAXED);
    else s->events[s->written++ % LQ_GOP_EVENTS] = (now << 1) | (stage == 2);
    __atomic_store_n(&r->busy, 0u, __ATOMIC_RELEASE);
}

static inline int lq_gop_read(struct lq_gop_recorder *r, struct lq_gop_sample *out, uint64_t now) {
    if (__atomic_exchange_n(&r->busy, 1u, __ATOMIC_ACQUIRE)) return 0;
    struct lq_gop_sample *s = &r->sample;
    if (now < s->now_us || (s->written && now < (s->events[(s->written - 1) % LQ_GOP_EVENTS] >> 1))) {
        __atomic_store_n(&r->busy, 0u, __ATOMIC_RELEASE);
        return 0;
    }
    if (now >= __atomic_load_n(&r->until_us, __ATOMIC_RELAXED)) {
        ++s->session;
        s->written = 0;
        __builtin_memset(s->events, 0, sizeof s->events);
    }
    s->version = 1;
    s->now_us = now;
    s->lost = __atomic_load_n(&r->lost, __ATOMIC_RELAXED);
    __builtin_memcpy(out, s, sizeof *s);
    __atomic_store_n(&r->until_us, now + LQ_GOP_WINDOW_US, __ATOMIC_RELEASE);
    __atomic_store_n(&r->busy, 0u, __ATOMIC_RELEASE);
    return 1;
}
