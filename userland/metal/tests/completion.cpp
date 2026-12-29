// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../backend/completion.h"
#include <array>
#include <cassert>
#include <random>
#include <utility>
#include <vector>

struct Queue {
    uint64_t submitted = 0, completed = 0;
    unsigned unfinished = 0;
    bool closed = false, dropped = false;
};
struct CountLock {
    unsigned calls = 0;
    bool held = false;
    void lock() { assert(!held); held = true; ++calls; }
    void unlock() { assert(held); held = false; }
};
struct Jobs : adreno::JobFifo<Queue, CountLock> {
    bool lost = false;
    unsigned locks() const { assert(!mutex.held); return mutex.calls; }
    uint64_t completedThrough() {
        return advance([&](Queue *q, uint64_t value) {
            assert(mutex.held && !q->dropped);
            return q->completed >= value || lost;
        }, [&](Queue *q) {
            assert(mutex.held && q->closed && !q->unfinished && !q->dropped);
            q->dropped = true;
        });
    }
};

using Freed = std::deque<uint64_t>;
static uint64_t number(uint64_t job) { return job; }

static void ordering() {
    Jobs jobs;
    Queue a, b;
    jobs.add(&a, 1);
    jobs.add(&b, 1);
    jobs.add(&a, 2);
    a.closed = b.closed = true;
    b.completed = 1;
    Freed entries(1024, 2);
    entries.push_back(3);
    unsigned recycled = 0;
    auto recycle = [&](uint64_t job) {
        jobs.locks(); // lock released before recycling
        assert(job == 2 || jobs.lost);
        ++recycled;
    };
    adreno::drainCompleted(jobs, entries, number, recycle);
    assert(!recycled && !a.dropped && !b.dropped);
    a.completed = 1;
    const unsigned start = jobs.locks();
    adreno::drainCompleted(jobs, entries, number, recycle);
    assert(jobs.locks() == start + 2 && recycled == 1024 && entries.size() == 1);
    assert(b.dropped && !a.dropped && a.unfinished == 1);
    jobs.lost = true;
    adreno::drainCompleted(jobs, entries, number, recycle);
    assert(a.dropped && entries.empty() && recycled == 1025);
    const unsigned end = jobs.locks();
    adreno::drainCompleted(jobs, entries, number, recycle);
    assert(jobs.locks() == end);
}

static void refresh() {
    Jobs jobs;
    Queue q;
    for (unsigned i = 1; i <= 3; ++i) jobs.add(&q, i);
    q.completed = 1;
    Freed entries{1, 2, 3};
    const unsigned start = jobs.locks();
    adreno::drainCompleted(jobs, entries, number, [&](uint64_t job) {
        assert(job == q.completed);
        ++q.completed;
    });
    assert(jobs.locks() == start + 2 && entries == Freed{3});
}

// Independent model of the old per-entry done() with stable slot readings during each drain.
static void differential() {
    std::mt19937 random(7123);
    for (unsigned trial = 0; trial < 100; ++trial) {
        Jobs jobs;
        std::array<Queue, 5> queues{};
        std::deque<std::pair<Queue *, uint64_t>> pending;
        uint64_t added = 0;
        Freed old, current;
        unsigned oldLocks = 0, newLocks = 0;
        auto done = [&](uint64_t job) {
            ++oldLocks;
            while (!pending.empty() && (pending.front().first->completed >= pending.front().second || jobs.lost))
                pending.pop_front();
            return job + pending.size() <= added;
        };
        for (unsigned step = 0; step <= 1000; ++step) {
            Queue &q = queues[random() % queues.size()];
            if (step == 1000) jobs.lost = true;
            else switch (random() % 5) {
            case 0:
                jobs.add(&q, ++q.submitted);
                pending.emplace_back(&q, q.submitted);
                assert(jobs.newest() == ++added);
                continue;
            case 1:
                q.completed += random() % (q.submitted - q.completed + 1);
                continue;
            case 2: case 3:
                old.push_back(added);
                current.push_back(added);
                continue;
            }
            std::vector<uint64_t> expected, actual;
            while (!old.empty() && done(old.front())) {
                expected.push_back(old.front());
                old.pop_front();
            }
            const unsigned start = jobs.locks();
            adreno::drainCompleted(jobs, current, number, [&](uint64_t job) {
                assert(job <= added - pending.size());
                actual.push_back(job);
            });
            assert(jobs.locks() - start <= 2);
            newLocks += jobs.locks() - start;
            assert(actual == expected && current == old);
        }
        assert(current.empty() && newLocks < oldLocks);
    }
}

int main() {
    ordering();
    refresh();
    differential();
}
