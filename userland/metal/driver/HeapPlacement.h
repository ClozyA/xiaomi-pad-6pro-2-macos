// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>

namespace heap {

constexpr std::optional<std::size_t> alignUp(std::size_t value, std::size_t alignment) {
    if (!alignment) return std::nullopt;
    const auto remainder = value % alignment;
    const auto padding = remainder ? alignment - remainder : 0;
    if (padding > SIZE_MAX - value) return std::nullopt;
    return value + padding;
}

constexpr bool fits(std::size_t offset, std::size_t bytes, std::size_t limit) {
    return bytes && offset <= limit && bytes <= limit - offset;
}

constexpr std::optional<std::size_t> inGap(std::size_t from, std::size_t to, std::size_t bytes, std::size_t alignment) {
    const auto offset = alignUp(from, alignment);
    return offset && fits(*offset, bytes, to) ? offset : std::nullopt;
}

} // namespace heap
