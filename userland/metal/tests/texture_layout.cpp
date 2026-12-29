// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/TextureLayout.h"

using texture::bufferExtent;

static_assert(bufferExtent(4, 2, 4, 16, 8, 40) == 32);
static_assert(!bufferExtent(4, 2, 4, 16, 8, 39));
static_assert(bufferExtent(4, 3, 4, 32, 8, 88) == 80);
static_assert(!bufferExtent(4, 3, 4, 15, 0, 88));
static_assert(!bufferExtent(0, 2, 4, 16, 0, 32));
static_assert(!bufferExtent(4, 0, 4, 16, 0, 32));
static_assert(!bufferExtent(4, 2, 0, 16, 0, 32));
static_assert(!bufferExtent(4, 1, 4, 16, SIZE_MAX, 32));
static_assert(!bufferExtent(4, 1, 4, 16, SIZE_MAX - 14, SIZE_MAX));
static_assert(!bufferExtent(SIZE_MAX / 4 + 2, 1, 4, 16, 0, SIZE_MAX));
static_assert(!bufferExtent(1, 3, 1, SIZE_MAX / 2 + 1, 0, SIZE_MAX));
static_assert(!bufferExtent(2, 2, 1, SIZE_MAX - 1, 0, SIZE_MAX));
static_assert(bufferExtent(1, 1, 1, UINT32_MAX, 0, 1) == 1);
#if SIZE_MAX > UINT32_MAX
static_assert(!bufferExtent(1, 1, 1, std::size_t{UINT32_MAX} + 1, 0, 1));
#endif

// Texel buffers can omit the pitch, but never contain a second row.
static_assert(bufferExtent(4, 1, 4, 0, 0, 16, true) == 16);
static_assert(!bufferExtent(4, 1, 4, 0, 0, 15, true));
static_assert(!bufferExtent(4, 2, 4, 0, 0, 32, true));
static_assert(!bufferExtent(4, 1, 4, 0, 0, 16));

int main() {}
