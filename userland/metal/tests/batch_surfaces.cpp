// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/SubmissionBatch.h"
#include <algorithm>
#include <cassert>
#include <numeric>
#include <random>

struct Handle {
    int id;
    bool operator==(const Handle &) const = default;
};
static std::size_t hashes;
template<> struct std::hash<Handle> {
    std::size_t operator()(Handle handle) const noexcept {
        ++hashes;
        return handle.id;
    }
};

struct Use {
    Handle surface;
    bool written;
    bool operator==(const Use &) const = default;
};
struct Retirement {
    void push(std::vector<int>) {}
};

int main() {
    SubmissionBatch<int, Use, int, int> batch;
    Retirement retirement;
    const auto &actual = batch.surfaces.uses();
    std::vector<Use> expected;
    auto add = [&](int id, bool written) {
        Handle surface{id};
        batch.surfaces.add({surface, written});
        auto known = std::ranges::find(expected, surface, &Use::surface);
        if (known == expected.end()) expected.push_back({surface, written});
        else known->written |= written;
    };
    auto reset = [&] {
        assert(actual == expected);
        const auto capacity = actual.capacity();
        batch.retire(retirement);
        assert(actual.empty() && actual.capacity() == capacity);
        expected.clear();
    };

    for (int i = 0; i < 16; ++i) add(i, false);
    add(0, true);
    add(0, false);
    assert(actual == expected && actual.front().written);
    assert(hashes == 0);
    add(16, false);
    assert(hashes > 0);
    add(15, true);
    add(16, true);
    add(16, false);
    reset();

    std::mt19937 random(8475);
    for (int count : {4, 256, 1024, 16, 17}) {
        std::vector<int> ids(count);
        std::iota(ids.begin(), ids.end(), 0);
        std::shuffle(ids.begin(), ids.end(), random);
        // Hazards followed by overlapping recording and queue residency sets.
        for (int i = 0; i < count / 2; ++i) add(ids[i], i % 3 == 0);
        for (int i = count / 4; i < count; ++i) add(ids[i], false);
        for (int i = count - 1; i >= 0; --i) add(ids[i], false);
        assert(actual == expected && actual.size() == ids.size());
        for (int i = 0; i < 8 * count; ++i) add(ids[random() % count], random() % 5 == 0);
        reset();
        hashes = 0;
        add(ids.back(), false);
        assert(hashes == 0);
        assert(actual.size() == 1 && !actual.front().written);
        reset();
    }
}
