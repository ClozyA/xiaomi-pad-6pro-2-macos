// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../driver/ArgumentLayout.h"

int main() {
    static_assert(argument::elementOffset(64, 0, 0, 64) == 0);
    static_assert(argument::elementOffset(64, 16, 2, 16) == 48);
    static_assert(!argument::elementOffset(63, 16, 2, 16));
    static_assert(!argument::elementOffset(64, 60, 0, 8));
    static_assert(!argument::elementOffset(64, 65, 0, 8));
    static_assert(!argument::elementOffset(64, 0, 0, 0));
    static_assert(!argument::elementOffset(SIZE_MAX, 0, SIZE_MAX / 8 + 1, 8));
    static_assert(!argument::elementOffset(SIZE_MAX, SIZE_MAX - 15, 2, 8));
    static_assert(argument::referenceFits(64, 56));
    static_assert(!argument::referenceFits(64, 60));
    static_assert(!argument::referenceFits(64, SIZE_MAX)); // unknown argument index
}
