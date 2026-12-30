// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>

namespace argument {

// Reserve the entire element before multiplying its index by the stride.
constexpr std::optional<std::size_t> elementOffset(std::size_t length, std::size_t start,
                                                  std::size_t element, std::size_t encodedLength) {
    if (!encodedLength || start > length || encodedLength > length - start) return std::nullopt;
    if (element > (length - start - encodedLength) / encodedLength) return std::nullopt;
    return start + element * encodedLength;
}

// A constant may fit in the last few bytes even when a resource ID would not.
constexpr bool referenceFits(std::size_t length, std::size_t offset) {
    return offset <= length && sizeof(std::uint64_t) <= length - offset;
}

} // namespace argument
