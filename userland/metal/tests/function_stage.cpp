// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/FunctionStage.h"

#include <array>
#include <atomic>
#include <cstdlib>
#include <thread>

namespace {

void check(bool ok) {
    if (!ok) std::abort();
}

struct Device {
    std::atomic<unsigned> attempts = 0, freed = 0;
    bool available = true;
};

struct Stage;
struct Variant {
    FunctionStage<Stage> stage;
};

struct Stage {
    Device *gpu = nullptr;
    Variant *source = nullptr;
    Device *device() const { return gpu; }
    bool load(Device *d, Variant *v) {
        gpu = d;
        source = v;
        d->attempts++;
        std::this_thread::yield();
        return d->available;
    }
    ~Stage() { gpu->freed++; }
};

void sharing() {
    Device gpu;
    Variant variant;
    std::array<std::shared_ptr<const Stage>, 16> pipelines;
    std::array<std::thread, 16> threads;
    std::atomic<unsigned> ready = 0;
    for (size_t i = 0; i < threads.size(); i++) {
        threads[i] = std::thread([&, i] {
            ready++;
            while (ready != threads.size()) std::this_thread::yield();
            pipelines[i] = variant.stage.get(&gpu, &variant);
        });
    }
    for (auto &thread : threads) thread.join();
    check(gpu.attempts == 1 && !gpu.freed);
    for (const auto &stage : pipelines) check(stage && stage == pipelines.front() && stage->source == &variant);
    auto last = pipelines.front();
    pipelines.fill(nullptr);
    check(!gpu.freed);
    last.reset();
    check(gpu.freed == 1);
    check(variant.stage.get(&gpu, &variant) != nullptr);
    check(gpu.attempts == 2 && gpu.freed == 2);
}

void separationAndRetry() {
    Device one, other;
    Variant a, b;
    one.available = false;
    check(!a.stage.get(&one, &a) && one.freed == 1);
    one.available = true;
    auto first = a.stage.get(&one, &a);
    auto second = b.stage.get(&one, &b);
    check(first && second && first != second && second->source == &b);
    other.available = false;
    check(!a.stage.get(&other, &a));
    check(a.stage.get(&one, &a) == first && one.attempts == 3);
    other.available = true;
    auto third = a.stage.get(&other, &a);
    check(third && third != first && third->device() == &other && first->device() == &one);
}
}  // namespace

int main() {
    sharing();
    separationAndRetry();
}
