// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/SurfaceUsage.h"

enum Format { none, packed, words, halfFloat };
constexpr unsigned read = 1, write = 2, render = 4, view = 16, writes = write | render;

constexpr bool converted(Format storage, Format color, unsigned usage) {
    return needsSurfaceColors(storage, color, none, usage, writes);
}

// BGR10_XR stays packed. Its sRGB view and direct sRGB surfaces need the same float path.
static_assert(!converted(packed, packed, 0) && !converted(packed, packed, render));
static_assert(converted(packed, halfFloat, 0) && converted(packed, halfFloat, render | view));
static_assert(converted(packed, halfFloat, write) && !converted(packed, halfFloat, read | view));
// Both BGRA10 variants use words. Video has no writable colour format.
static_assert(converted(words, halfFloat, 0) && converted(words, halfFloat, render));
static_assert(!converted(words, halfFloat, read) && !converted(words, none, 0));
static_assert(converted(words, none, write));
int main() {}
