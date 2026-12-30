// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/SubmissionBatch.h"
#include <array>
#include <cassert>
#include <memory>

struct Use { int surface; bool written; };
struct Segment {
    int commands;
    std::vector<int> waits, signals;
};
using Work = std::unique_ptr<int>;
struct Retirement {
    std::vector<Work> owned;
    void push(std::vector<Work> work) {
        for (auto &one : work) owned.push_back(std::move(one));
    }
};

int main() {
    SubmissionBatch<int, Use, int, Work> batch;
    Retirement retirement;
    auto capacity = [&] {
        return std::array{batch.commands.capacity(), batch.surfaces.uses().capacity(),
                          batch.waits.capacity(), batch.signals.capacity()};
    };
    std::vector<int> signalled;
    auto flush = [&](bool refused) {
        if (refused) batch.signalOnRefusal([&](int point) { signalled.push_back(point); });
        const auto before = capacity();
        batch.retire(retirement);
        assert(batch.commands.empty() && batch.surfaces.uses().empty() && batch.finished.empty());
        assert(batch.waits.empty() && batch.signals.empty() && capacity() == before);
    };
    for (int i = 1; i <= 128; ++i) {
        const bool refused = i % 2 == 0;
        Segment wait{i, {i, i + 1}, {}}, signal{i + 1, {}, {i + 2, i + 3}};
        assert(!batch.splitBefore(wait));
        batch.surfaces.add({i, false});
        assert(!batch.append(wait, false));
        assert(batch.splitBefore(wait) && !batch.splitBefore(signal));
        assert(batch.append(signal, false));
        batch.finished.push_back(std::make_unique<int>(refused ? -i : i));
        const auto *owner = batch.finished.front().get();
        assert((batch.commands == std::vector<int>{i, i + 1}));
        assert(batch.surfaces.uses().size() == 1 && batch.surfaces.uses()[0].surface == i);
        assert(batch.waits == wait.waits && batch.signals == signal.signals);
        flush(refused);
        assert(signalled == (refused ? signal.signals : std::vector<int>{}));
        signalled.clear();
        assert(retirement.owned.back().get() == owner);
        if (refused) {
            // A failed recording still forwards events and finishes work, without its commands.
            batch.append(wait, true);
            assert(!batch.splitBefore(wait));
            batch.append(signal, true);
            assert(batch.commands.empty() && batch.waits == wait.waits && batch.signals == signal.signals);
            batch.finished.push_back(std::make_unique<int>(0));
            assert(batch.splitBefore(wait));
            flush(false);
            assert(signalled.empty());
        }
    }
    size_t index = 0;
    for (int i = 1; i <= 128; ++i) {
        assert(*retirement.owned[index++] == (i % 2 ? i : -i));
        if (!(i % 2)) assert(*retirement.owned[index++] == 0);
    }
    assert(index == retirement.owned.size());
}
