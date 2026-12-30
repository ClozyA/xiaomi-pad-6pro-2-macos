#!/usr/bin/env python3
"""Host regression tests for NT36532 touch charger noise-immunity mode."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

SOURCE = r"""
#include "NvtProtocol.h"
#include "TouchCharger.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define MEM_SIZE 0x200000
static uint8_t mem[MEM_SIZE];
static uint32_t page;
static int fail_bus;
static unsigned bus_writes;

static int mock_xfer(void *ctx, const uint8_t *tx, uint8_t *rx, size_t len) {
    (void)ctx;
    (void)rx;
    if (fail_bus) return -1;
    assert(len >= 2);
    if (tx[0] == 0xff && len == 3) {
        page = ((uint32_t)tx[1] << 8) | tx[2];
        return 0;
    }
    assert((tx[0] & 0x80) != 0);
    const uint32_t addr = (page << 7) | (tx[0] & 0x7f);
    assert(addr + len - 1 <= MEM_SIZE);
    memcpy(mem + addr, tx + 1, len - 1);
    ++bus_writes;
    return 0;
}

static void check_state_machine(void) {
    struct touch_charger c = TOUCH_CHARGER_INIT;
    assert(c.wanted == TouchChargerUnknown && c.applied == TouchChargerUnknown);
    assert(!touch_charger_needs_sync(&c, true));

    // Plugged in: needs sync, succeeds once, deduplicates repeats.
    assert(touch_charger_update(&c, 1));
    assert(touch_charger_needs_sync(&c, true));
    assert(!touch_charger_needs_sync(&c, false));
    touch_charger_record(&c, 0);
    assert(c.applied == TouchChargerOn && c.changes == 1 && c.failures == 0 && c.last_rc == 0);
    assert(!touch_charger_update(&c, 1));
    assert(!touch_charger_needs_sync(&c, true));

    // Reload invalidates applied state and requires re-applying charger-on mode.
    touch_charger_invalidate(&c);
    assert(c.applied == TouchChargerUnknown);
    assert(touch_charger_needs_sync(&c, true));
    touch_charger_record(&c, 0);
    assert(c.applied == TouchChargerOn && c.changes == 2);

    // Unplug with a transient SPI failure leaves applied unchanged so the next wake retries.
    assert(touch_charger_update(&c, 0));
    assert(touch_charger_needs_sync(&c, true));
    touch_charger_record(&c, NVT_ERR_BUS);
    assert(c.applied == TouchChargerOn && c.changes == 2 && c.failures == 1 && c.last_rc == NVT_ERR_BUS);
    assert(touch_charger_needs_sync(&c, true));
    touch_charger_record(&c, 0);
    assert(c.applied == TouchChargerOff && c.changes == 3 && c.failures == 1 && c.last_rc == 0);
    assert(!touch_charger_needs_sync(&c, true));
}

static void check_protocol_commands(void) {
    static uint8_t txbuf[NVT_TRANSFER_LEN + 8];
    static uint8_t rxbuf[NVT_READ_MAX + 8];
    const struct nvt_bus bus = {NULL, mock_xfer, NULL};
    const struct nvt_map map_single = {.name = "NT36532", .event_buf = 0x125800};
    const struct nvt_map map_e = {.name = "NT36532E-cascade", .event_buf = 0x11C400};
    struct nvt_chip chip = {.bus = &bus, .scratch = txbuf, .rxbuf = rxbuf, .map = NULL};

    assert(nvt_set_charger_mode(NULL, 1) == NVT_ERR_PARAM);
    assert(nvt_set_charger_mode(&chip, 1) == NVT_ERR_PARAM);

    const struct nvt_map *maps[2] = {&map_single, &map_e};
    for (unsigned m = 0; m < 2; ++m) {
        memset(mem, 0xaa, sizeof mem);
        chip.map = maps[m];
        const uint32_t cmd_addr = maps[m]->event_buf + NVT_EVENT_HOST_CMD;
        bus_writes = 0;
        fail_bus = 0;
        assert(nvt_set_charger_mode(&chip, 1) == 0);
        assert(bus_writes == 1 && mem[cmd_addr] == 0x53 && mem[cmd_addr + 1] == 0x00);

        assert(nvt_set_charger_mode(&chip, 0) == 0);
        assert(bus_writes == 2 && mem[cmd_addr] == 0x51 && mem[cmd_addr + 1] == 0x00);

        fail_bus = 1;
        assert(nvt_set_charger_mode(&chip, 1) == NVT_ERR_BUS);
        fail_bus = 0;
    }
}

int main(void) {
    check_state_machine();
    check_protocol_commands();
    puts("touch charger: all passed");
    return 0;
}
"""


def check_source_wiring():
    touch_probe = (ROOT / "package/TouchProbe.cpp").read_text(encoding="utf-8")
    battery = (ROOT / "package/ShengBattery.cpp").read_text(encoding="utf-8")
    diag = (ROOT / "package/BootDiagExport.c").read_text(encoding="utf-8")

    for token in (
        '#include "TouchCharger.h"',
        "liuqin_touch_charger_changed(int online)",
        'PE_parse_boot_argn("touch-charger"',
        "nvt_set_charger_mode(&s->chip",
        "touch_charger_invalidate(&charger)",
        "native_touch_charger_diag",
    ):
        assert token in touch_probe, f"missing {token!r} in package/TouchProbe.cpp"

    assert "liuqin_touch_charger_changed" in battery, "ShengBattery.cpp must notify liuqin_touch_charger_changed"
    assert battery.count("liuqin_touch_charger_changed(") >= 2, "ShengBattery.cpp should notify on online reply and cycle publish"
    assert "native_touch_charger_diag" in diag, "BootDiagExport.c must export native_touch_charger_diag"


def main():
    check_source_wiring()
    with tempfile.TemporaryDirectory() as directory:
        src = Path(directory) / "touch_charger_test.c"
        exe = Path(directory) / ("touch_charger.exe" if os.name == "nt" else "touch_charger")
        src.write_text(SOURCE, encoding="utf-8", newline="\n")
        subprocess.run(
            [
                os.environ.get("CC", "gcc"),
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                str(ROOT / "package"),
                "-I",
                str(ROOT / "drivers/ShengNovatekTouch"),
                str(src),
                str(ROOT / "drivers/ShengNovatekTouch/NvtProtocol.c"),
                "-o",
                str(exe),
            ],
            check=True,
        )
        subprocess.run([str(exe)], check=True, timeout=10)


if __name__ == "__main__":
    main()
