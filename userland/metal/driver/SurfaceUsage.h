// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>

// A surface and a view of its codes must agree on when to decode before rendering.
// Usage zero permits writes, but video without a render format remains sampleable.
// Explicit writes to such video still reach the unsupported-format check.
template<class Format>
constexpr bool needsSurfaceColors(Format storage, Format render, Format undefined, uint64_t usage, uint64_t writes) {
    return storage != render && ((usage & writes) || (!usage && render != undefined));
}
