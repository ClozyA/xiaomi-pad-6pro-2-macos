// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/RangeCheck.h"

#include <array>
#include <cassert>
#include <cstring>

using namespace checked;

static_assert(rangeFits(7, 1, 8) && rangeFits(8, 0, 8));
static_assert(!rangeFits(9, 0, 8) && !rangeFits(8, 1, 8));
static_assert(rangeFits(UINT64_MAX, 0, UINT64_MAX));
static_assert(!rangeFits(UINT64_MAX, 1, UINT64_MAX) && !rangeFits(2, UINT64_MAX, 8));

static void indirect() {
    const std::array source{1, 2, 3, 4};
    const std::array original{5, 6, 7, 8};
    auto commands = original;
    resetCommands(commands, 3, 2);
    resetCommands(commands, 1, UINT64_MAX);
    assert(commands == original);
    copyCommands(source, 3, 2, commands, 0);
    copyCommands(source, 0, 2, commands, 3);
    copyCommands(source, UINT64_MAX, 2, commands, 0);
    copyCommands(source, 0, 2, commands, UINT64_MAX);
    copyCommands(source, 4, 0, commands, 4);
    assert(commands == original);
    copyCommands(source, 2, 2, commands, 2);
    resetCommands(commands, 0, 2);
    assert((commands == std::array{0, 0, 3, 4}));
    copyCommands(commands, 0, 3, commands, 1);
    assert((commands == std::array{0, 0, 0, 3}));
}

static void counters() {
    constexpr auto stride = sizeof(std::uint64_t);
    static_assert(byteCount(0, stride) == 0 && byteCount(UINT64_MAX / stride, stride));
    static_assert(!byteCount(UINT64_MAX / stride + 1, stride));
    static_assert(!byteRange(0, 1, UINT64_MAX, stride));
    std::array<std::uint64_t, 10> entries; // Eight entries between two guards.
    auto invalidate = [&](std::uint64_t start, std::uint64_t length, bool valid) {
        entries.fill(UINT64_MAX);
        const auto bytes = byteRange(start, length, 8, stride);
        assert(bool(bytes) == valid);
        if (bytes && bytes->length)
            std::memset(reinterpret_cast<char *>(entries.data() + 1) + bytes->offset, 0, bytes->length);
        for (std::size_t i = 0; i < entries.size(); ++i) {
            const bool cleared = valid && i > start && i <= start + length;
            assert(entries[i] == (cleared ? 0 : UINT64_MAX));
        }
    };
    invalidate(0, 8, true);
    invalidate(7, 1, true);
    invalidate(8, 0, true);
    invalidate(7, 2, false);
    invalidate(8, 1, false);
    invalidate(UINT64_MAX, 2, false);
    invalidate(1, UINT64_MAX, false);

    static_assert(remainingBytes(1024, 64, 64) == 0 && !remainingBytes(1024, 65, 64));
    static_assert(!remainingBytes(UINT64_MAX, 1, 64));
    constexpr auto left = remainingBytes(1024, 56, 64);
    static_assert(left && destinationFits(1080, *left, stride));
    static_assert(!destinationFits(1080, *left - 1, stride));
    static_assert(!destinationFits(UINT64_MAX - 3, 64, stride));
    static_assert(destinationFits(1088, 0, 0));
}

int main() {
    indirect();
    counters();
}
