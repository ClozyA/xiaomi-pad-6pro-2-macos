// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../backend/submission.h"
#include <cassert>
#include <cstdlib>
#include <new>

static size_t allocations;
void *operator new(size_t bytes) {
    ++allocations;
    if (void *p = std::malloc(bytes ? bytes : 1)) return p;
    throw std::bad_alloc();
}
void operator delete(void *p) noexcept { std::free(p); }
void operator delete(void *p, size_t) noexcept { std::free(p); }

struct Surface { uint64_t surface; bool written; };
struct Event { uint64_t handle; };
struct Point { Event *event; uint64_t value; };
struct Queue {
    std::span<const GpuSurfaceUse> surfaces;
    std::span<const GpuPoint> waits, signals;
    uint64_t value = 99;
};
struct Jobs {
    unsigned calls = 0;
    void add(Queue *queue, uint64_t value) {
        assert(value == 42 && queue->value == value);
        ++calls;
    }
};

static void check(size_t count, size_t before, size_t after, bool accepted, uint64_t submitted) {
    std::vector<int> commands(count);
    std::vector<Surface> surfaces;
    std::vector<Point> waits, signals;
    Event events[] = {{123}, {456}};
    for (size_t i = 0; i < count; ++i) {
        commands[i] = int(i);
        surfaces.push_back({100 + i, i % 2 == 0});
    }
    for (size_t i = 0; i < before; ++i) waits.push_back({&events[i % 2], i + 11});
    for (size_t i = 0; i < after; ++i) signals.push_back({&events[1 - i % 2], i + 29});

    Queue queue;
    Jobs jobs;
    allocations = 0;
    adreno::PackedSubmission<int *> packed(std::span<const int>{commands}, std::span<const Surface>{surfaces},
        std::span<const Point>{waits}, std::span<const Point>{signals},
        [](uint64_t handle) { return handle + 1; }, [&](int index) { return &commands[index]; });
    const auto result = adreno::submitPacked(&queue, jobs, packed, [&](std::span<int *> buffers) {
        assert(queue.value == 0 && buffers.size() == count && queue.surfaces.size() == count);
        assert(queue.waits.size() == before && queue.signals.size() == after);
        for (size_t i = 0; i < count; ++i) {
            assert(buffers[i] == &commands[i]);
            const auto use = queue.surfaces[i];
            assert(use.bo == 101 + i && use.zero == 0);
            assert(use.access == (i % 2 ? 1u : 3u));
        }
        for (size_t i = 0; i < before; ++i)
            assert(queue.waits[i].handle == waits[i].event->handle && queue.waits[i].value == i + 11);
        for (size_t i = 0; i < after; ++i)
            assert(queue.signals[i].handle == signals[i].event->handle && queue.signals[i].value == i + 29);
        queue.value = submitted;
        return accepted;
    });
    assert(allocations == 2u * (count > 4) + (before > 4) + (after > 4));
    assert(queue.surfaces.empty() && queue.waits.empty() && queue.signals.empty());
    assert(result == (accepted ? submitted : 0) && jobs.calls == unsigned(submitted != 0));
}

int main() {
    for (size_t count : {0, 1, 4, 5, 4096}) check(count, count, count, true, 42);
    check(1, 0, 0, true, 42);
    check(0, 7, 1, false, 0);
    check(5, 2, 100, false, 42);
}
