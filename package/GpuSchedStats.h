/* SPDX-License-Identifier: MIT */
#ifndef LIUQIN_GPU_SCHED_STATS_H
#define LIUQIN_GPU_SCHED_STATS_H
#include <stdint.h>

/* One device. Pending has one writer under the scheduler lock, running under
 * completion_. Readers sample individual words without either lock. */
struct GpuSchedStats {
    uint32_t pending, pendingPeak, running, runningPeak;
    uint32_t prepare, order, fence, depth, full, halted, faults;
    uint32_t submits, completed, replayed, waits, timeouts;

    static uint32_t read(const uint32_t &v) {return __atomic_load_n(&v,__ATOMIC_RELAXED);}
    static void count(uint32_t &v) {__atomic_fetch_add(&v,1u,__ATOMIC_RELAXED);}
    static void grow(uint32_t &v,uint32_t &peak,uint32_t amount=1) {
        const uint32_t n=read(v)+amount;
        __atomic_store_n(&v,n,__ATOMIC_RELAXED);
        if(n>read(peak))__atomic_store_n(&peak,n,__ATOMIC_RELAXED);
    }
    static void drop(uint32_t &v) {__atomic_store_n(&v,read(v)-1,__ATOMIC_RELAXED);}
    bool blocked(uint32_t &reason) {count(reason);return false;}
    void add() {grow(pending,pendingPeak);count(submits);}
    void emit() {drop(pending);grow(running,runningPeak);}
    void finish() {drop(running);count(completed);}
    // rewind has detached the entire running list under completion_.
    void replayAll() {
        const uint32_t n=read(running);
        if(!n)return;
        __atomic_store_n(&running,0u,__ATOMIC_RELAXED);
        grow(pending,pendingPeak,n);
        __atomic_fetch_add(&replayed,n,__ATOMIC_RELAXED);
    }
};
extern GpuSchedStats liuqinGpuStats;
#endif
