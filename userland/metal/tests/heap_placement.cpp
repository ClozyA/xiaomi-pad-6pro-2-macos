// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/HeapPlacement.h"

int main() {
    static_assert(heap::fits(256, 256, 512));
    static_assert(!heap::fits(256, 257, 512));
    static_assert(!heap::fits(0, 0, 512));
    static_assert(!heap::fits(SIZE_MAX - 255, 256, SIZE_MAX));
    static_assert(heap::alignUp(257, 256) == 512);
    static_assert(heap::alignUp(SIZE_MAX - 255, 256) == SIZE_MAX - 255);
    static_assert(!heap::alignUp(SIZE_MAX, 256));
    static_assert(!heap::alignUp(0, 0));
    static_assert(heap::inGap(1, 512, 256, 256) == 256);
    static_assert(!heap::inGap(1, 511, 256, 256));
    static_assert(!heap::inGap(1, 512, 0, 256));
    static_assert(!heap::inGap(SIZE_MAX - 254, SIZE_MAX, 1, 256));
    static_assert(!heap::inGap(SIZE_MAX - 255, SIZE_MAX, 256, 256));
}
