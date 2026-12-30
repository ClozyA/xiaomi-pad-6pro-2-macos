// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <cstddef>
#include <cstdint>

namespace texture {

// Zero denotes an invalid layout. The driver passes row pitches to 32-bit fields.
constexpr std::size_t rowBytes(std::size_t width, std::size_t blockBytes) {
    if (!blockBytes || width > UINT32_MAX / blockBytes) return 0;
    return width * blockBytes;
}

// Only one image is supported. The last row needs no trailing padding.
constexpr std::size_t bufferExtent(std::size_t width, std::size_t height, std::size_t blockBytes,
                                   std::size_t pitch, std::size_t offset, std::size_t length, bool texelBuffer = false) {
    const auto row = rowBytes(width, blockBytes);
    if (!row || !height || height > UINT32_MAX || offset > length || row > length - offset) return 0;
    if (texelBuffer && height != 1) return 0;
    if (texelBuffer && !pitch) return row;
    if (pitch < row || pitch > UINT32_MAX || height - 1 > (length - offset - row) / pitch) return 0;
    return (height - 1) * pitch + row;
}

} // namespace texture
