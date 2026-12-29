// SPDX-License-Identifier: BSD-2-Clause-Patent
// Only textures without CPU access need the device's private queue. Like the device, it lives for the process.
#pragma once
#include <mutex>

template <typename Queue> class TransferQueue {
public:
    // A failed allocation can be retried. Keep the wait and fault check with the submit, so a later copy cannot mask a fault.
    bool run(bool recorded, auto make, auto execute) {
        if (!recorded) return false;
        std::lock_guard lock(_lock);
        if (!_queue) _queue = make();
        return _queue && execute(_queue);
    }

private:
    std::mutex _lock;
    Queue *_queue = nullptr;
};
