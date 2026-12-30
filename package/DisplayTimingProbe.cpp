// SPDX-License-Identifier: BSD-2-Clause-Patent
// ABL owns scanout. Start 26 reset during the old DPU dump. Even the
// preceding pipe reads were not cleared. Keep the BootLog ABI inert until
// a safe SM8475 source of physical scan timing has been verified.
#include <IOKit/IOLib.h>
#include "RefreshPolicy.h"

extern "C" {
volatile uint32_t native_dpu_stats[20];
volatile uint32_t native_dpu_pipes[54];
volatile uint32_t native_dpu_more[40];

void sheng_dpu_probe(void) {
    const auto mode = liuqin::refresh(PE_boot_args());
    IOLog("liuqin-display: ABL/GOP software target=%uHz period=%uns fallback=%u physical=unknown dpu-probe=disabled\n",
          mode.hz, mode.periodNs(), unsigned(mode.fallback));
}
}
