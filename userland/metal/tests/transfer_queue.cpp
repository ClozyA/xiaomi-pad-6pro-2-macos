// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/TransferQueue.h"

#include <atomic>
#include <cstdlib>
#include <thread>
#include <vector>

namespace {
struct Queue {};

void check(bool ok) {
    if (!ok) std::abort();
}

void failures() {
    TransferQueue<Queue> transfers;
    Queue queue;
    int allocations = 0, issued = 0;
    auto make = [&] { return ++allocations == 1 ? nullptr : &queue; };
    auto issue = [&](Queue *q) {
        check(q == &queue);
        return ++issued > 1;
    };
    check(!transfers.run(false, make, issue));       // recording failed
    check(!allocations && !issued);
    check(!transfers.run(true, make, issue));        // allocation failed
    check(allocations == 1 && !issued);
    check(!transfers.run(true, make, issue));        // submission failed
    check(allocations == 2 && issued == 1);
    check(!transfers.run(false, make, issue));       // no work even with a queue
    check(transfers.run(true, make, issue));
    check(allocations == 2 && issued == 2);
}

void concurrentFirstUse() {
    TransferQueue<Queue> transfers;
    Queue queue;
    constexpr unsigned workers = 8, rounds = 64;
    std::atomic<unsigned> ready = 0, allocations = 0, busy = 0, copies = 0;
    std::vector<std::thread> threads;
    for (unsigned i = 0; i < workers; i++) {
        threads.emplace_back([&] {
            ready++;
            while (ready != workers) std::this_thread::yield();
            auto make = [&] {
                allocations++;
                std::this_thread::yield();
                return &queue;
            };
            auto issue = [&](Queue *q) {
                check(q == &queue && busy.fetch_add(1) == 0);
                std::this_thread::yield();
                copies++;
                busy--;
                return true;
            };
            for (unsigned n = 0; n < rounds; n++)
                check(transfers.run(true, make, issue));
        });
    }
    for (auto &thread : threads) thread.join();
    check(allocations == 1 && copies == workers * rounds && busy == 0);
}
}  // namespace

int main() {
    failures();
    concurrentFirstUse();
}
