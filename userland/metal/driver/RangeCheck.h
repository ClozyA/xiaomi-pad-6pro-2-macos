// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <algorithm>
#include <cstdint>
#include <limits>
#include <optional>

namespace checked {

constexpr bool rangeFits(std::uint64_t start, std::uint64_t length, std::uint64_t capacity) {
    return start <= capacity && length <= capacity - start;
}

constexpr std::optional<std::uint64_t> byteCount(std::uint64_t count, std::uint64_t stride) {
    if (!stride || count > std::numeric_limits<std::uint64_t>::max() / stride) return std::nullopt;
    return count * stride;
}

constexpr std::optional<std::uint64_t> remainingBytes(std::uint64_t address, std::uint64_t offset, std::uint64_t capacity) {
    if (offset > capacity || !rangeFits(address, offset, UINT64_MAX)) return std::nullopt;
    return capacity - offset;
}

constexpr bool destinationFits(std::uint64_t address, std::uint64_t capacity, std::uint64_t length) {
    return length <= capacity && rangeFits(address, length, UINT64_MAX);
}

struct ByteRange {
    std::uint64_t offset, length;
};

constexpr std::optional<ByteRange> byteRange(std::uint64_t start, std::uint64_t length,
                                             std::uint64_t count, std::uint64_t stride) {
    if (!rangeFits(start, length, count) || !byteCount(count, stride)) return std::nullopt;
    return ByteRange{start * stride, length * stride};
}

// The CPU side of indirect commands. Validate before forming either iterator.
template<class Commands>
void resetCommands(Commands &commands, std::uint64_t start, std::uint64_t length) {
    if (!length || !rangeFits(start, length, commands.size())) return;
    for (auto i = start; i < start + length; ++i) commands[i] = {};
}

template<class Commands>
void copyCommands(const Commands &from, std::uint64_t start, std::uint64_t length, Commands &to, std::uint64_t index) {
    if (!length || !rangeFits(start, length, from.size()) || !rangeFits(index, length, to.size())) return;
    const auto first = from.begin() + start;
    if (&from == &to && index > start && index - start < length)
        std::copy_backward(first, first + length, to.begin() + index + length);
    else
        std::copy_n(first, length, to.begin() + index);
}

} // namespace checked
