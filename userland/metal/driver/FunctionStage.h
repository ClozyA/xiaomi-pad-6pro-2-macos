// SPDX-License-Identifier: BSD-2-Clause-Patent
// One of these belongs to one immutable compiler result. Only live pipelines keep its GPU allocations alive.
#pragma once
#include <memory>
#include <mutex>

template <typename Stage> class FunctionStage {
public:
    std::shared_ptr<const Stage> get(auto *device, auto *variant) {
        // Loading the binary and its constant samplers calls only the backend, never Metal's compiler.
        std::lock_guard lock(_lock);
        if (auto stage = _loaded.lock(); stage && stage->device() == device) return stage;
        auto stage = std::make_shared<Stage>();
        if (!stage->load(device, variant)) return {};
        _loaded = stage;
        return stage;
    }

private:
    std::mutex _lock;
    std::weak_ptr<const Stage> _loaded;
};
