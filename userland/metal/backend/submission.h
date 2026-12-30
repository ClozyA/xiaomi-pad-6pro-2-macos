// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <array>
#include <stddef.h>
#include <span>
#include <vector>
#include "gpu_abi.h"

namespace adreno {

// The input count is final. Only the populated prefix is exposed to Turnip.
template<class T, size_t N = 4> class SubmissionArray {
    std::array<T, N> local;
    std::vector<T> overflow;
    size_t count;

public:
    template<class Input, class Convert>
    SubmissionArray(std::span<const Input> input, Convert convert) : count(input.size()) {
        if (count <= N) {
            for (size_t i = 0; i < count; ++i)
                local[i] = convert(input[i]);
        } else {
            overflow.reserve(count);
            for (const auto &item : input)
                overflow.push_back(convert(item));
        }
    }

    std::span<T> view() {
        if (!count) return {};
        return {count <= N ? local.data() : overflow.data(), count};
    }
};

inline GpuSurfaceUse surfaceUse(uint64_t bo, bool written) {
    return {bo, uint32_t(written ? GpuSurfaceRead | GpuSurfaceWrite : GpuSurfaceRead), 0};
}

template<class Buffer> struct PackedSubmission {
    SubmissionArray<GpuSurfaceUse> surfaces;
    SubmissionArray<GpuPoint> waits, signals;
    SubmissionArray<Buffer> commands;

    template<class Command, class Surface, class Point, class Handle, class Convert>
    PackedSubmission(std::span<const Command> buffers, std::span<const Surface> uses,
                     std::span<const Point> before, std::span<const Point> after, Handle handle, Convert convert)
        : surfaces(uses, [&](const Surface &use) { return surfaceUse(handle(use.surface), use.written); }),
          waits(before, eventPoint<Point>), signals(after, eventPoint<Point>), commands(buffers, convert) {}

private:
    template<class Point>
    static GpuPoint eventPoint(const Point &point) { return {point.event->handle, point.value}; }
};

// Turnip can accept a prefix before refusing a later stream. Track that prefix even on failure.
template<class Queue, class Jobs, class Buffer, class Submit>
uint64_t submitPacked(Queue *queue, Jobs &jobs, PackedSubmission<Buffer> &packed, Submit submit) {
    queue->surfaces = packed.surfaces.view();
    queue->waits = packed.waits.view();
    queue->signals = packed.signals.view();
    queue->value = 0;
    const bool accepted = submit(packed.commands.view());
    queue->surfaces = {};
    queue->waits = queue->signals = {};
    if (queue->value)
        jobs.add(queue, queue->value);
    return accepted ? queue->value : 0;
}

}  // namespace adreno
