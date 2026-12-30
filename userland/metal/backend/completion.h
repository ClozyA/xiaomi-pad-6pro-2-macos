// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <atomic>
#include <deque>
#include <mutex>
#include <stdint.h>

namespace adreno {

// One sequence across all queues. The mutex also protects the Turnip queue list.
template<class Queue, class Mutex = std::mutex> class JobFifo {
    struct Job { Queue *queue; uint64_t value; };
    std::deque<Job> unfinished;
    std::atomic<uint64_t> added = 0;

protected:
    Mutex mutex;

    template<class Complete, class Drop>
    uint64_t advance(Complete complete, Drop drop) {
        std::lock_guard lock(mutex);
        while (!unfinished.empty()) {
            const auto [queue, value] = unfinished.front();
            if (!complete(queue, value)) break;
            unfinished.pop_front();
            if (!--queue->unfinished && queue->closed)
                drop(queue);
        }
        return newest() - unfinished.size();
    }

public:
    uint64_t newest() const { return added.load(std::memory_order_acquire); }

    void add(Queue *queue, uint64_t value) {
        std::lock_guard lock(mutex);
        unfinished.push_back({queue, value});
        queue->unfinished++;
        added.fetch_add(1, std::memory_order_release);
    }
};

// The caller holds the pool or heap lock. Never hold the jobs lock while recycling.
// Refresh once if the GPU could have caught up while we recycled the first prefix.
template<class Jobs, class Entries, class JobNumber, class Recycle>
void drainCompleted(Jobs &jobs, Entries &entries, JobNumber number, Recycle recycle) {
    for (unsigned pass = 0; pass < 2 && !entries.empty(); ++pass) {
        const uint64_t through = jobs.completedThrough();
        if (number(entries.front()) > through) break;
        do {
            const auto entry = entries.front();
            entries.pop_front();
            recycle(entry);
        } while (!entries.empty() && number(entries.front()) <= through);
    }
}

}  // namespace adreno
