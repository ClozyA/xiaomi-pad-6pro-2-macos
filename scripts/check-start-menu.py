#!/usr/bin/env python3
"""Host check of the start menu (StartMenu.h): what it draws on a stand-in for the portrait panel, and what it starts for which keys and
touches.

--preview FOLDER writes the pictures the code itself drew, turned the way the tablet is held (needs Pillow)."""
import argparse
import subprocess
from host_flags import ASAN
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT / 'firmware/StartStage'

TEST = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "StartMenu.h"
enum {STRIDE = SM_HEIGHT + 8, GUARD = 0x12345678};
static unsigned pixels[STRIDE * SM_WIDTH + 64];
static const struct sm_panel panel = {pixels, STRIDE};
static void save(const char *name) {
	FILE *f = fopen(name, "wb");
	fwrite(pixels, 4, STRIDE * SM_WIDTH, f); fclose(f);
}
// WHAT: "ms:keys ..." or "ms@x,y ..." with x 0 for no finger; prints what starts and when.
static void play(const char *title, const char *what, unsigned have) {
	struct sm_state s; unsigned ms = 0, now = 0; int finger = SM_NO_FINGER;
	sm_begin(&s, &panel, have);
	for (; ms < 600000; ms += SM_STEP_MS) {
		unsigned at, value, y; int used;
		if (sscanf(what, "%u:%u%n", &at, &value, &used) == 2) {if (ms >= at) {now = value; what += used;}}
		else if (sscanf(what, "%u@%u,%u%n", &at, &value, &y, &used) == 3 && ms >= at) {finger = value ? sm_card(&s, value, y) : SM_NO_FINGER; what += used;}
		if (sm_step(&s, &panel, now, finger)) {printf("%s: %s at %u\n", title, ((const char *[]){"macos", "android", "setup"})[s.chosen], ms); return;}
	}
	printf("%s: nothing%s\n", title, s.chosen < 0 ? "" : ", but one is marked");
}
int main(void) {
	for (unsigned i = 0; i < sizeof pixels / 4; ++i) pixels[i] = GUARD;
	struct sm_state s;
	sm_begin(&s, &panel, 7); save("keys.raw");
	sm_draw(&panel, &smNoteTouch); save("touch.raw");
	for (int i = 0; i < 2; ++i) sm_step(&s, &panel, 0, SM_NO_FINGER);
	for (int i = 0; i < 2; ++i) sm_step(&s, &panel, 0, SM_ANDROID);
	save("marked.raw");
	for (int i = 0; i < 2; ++i) sm_step(&s, &panel, SM_KEY_POWER, SM_ANDROID);
	sm_draw(&panel, &smNoteSetup); save("setup.raw");
	sm_begin(&s, &panel, 1); save("alone.raw");
	unsigned outside = 0, undrawn = 0;
	for (unsigned row = 0; row < SM_WIDTH; ++row)
		for (unsigned column = 0; column < STRIDE; ++column) {
			const unsigned value = pixels[row * STRIDE + column];
			if (column >= SM_HEIGHT ? value != GUARD : 0) ++outside;
			if (column < SM_HEIGHT && value == GUARD) ++undrawn;
		}
	for (unsigned i = STRIDE * SM_WIDTH; i < sizeof pixels / 4; ++i) outside += pixels[i] != GUARD;
	printf("outside %u undrawn %u\n", outside, undrawn);
	play("nothing pressed", "", 7);
	play("up", "1000:1 1100:0", 7);
	play("down", "1000:2 1100:0", 7);
	play("power", "1000:4 1100:0", 7);
	play("a spike", "1000:2 1020:0", 7);
	play("down since power on", "0:2", 7);
	play("down since power on, let go, down", "0:2 1000:0 1500:2 1600:0", 7);
	play("power since power on, down as well", "0:4 1000:6 1500:4", 7);
	play("both, up let go first", "1000:3 1500:2 2000:0", 7);
	play("both, then up", "1000:3 1500:0 2000:1", 7);
	play("down, no android", "1000:2 1100:0", 5);
	play("power, no installer", "1000:4 1100:0", 3);
	play("tap on macos", "1000@720,900 1100@0,0", 7);
	play("tap on android", "1000@1440,900 1100@0,0", 7);
	play("tap on setup", "1000@2160,900 1100@0,0", 7);
	play("tap between", "1000@1080,900 1100@0,0", 7);
	play("tap below", "1000@1440,1560 1100@0,0", 7);
	play("resting", "1000@1440,900", 7);
	play("finger since power on", "0@1440,900 1000@0,0", 7);
	play("moved off", "1000@1440,900 1100@1440,1560 1200@0,0", 7);
	play("moved off and back", "1000@1440,900 1100@1440,1560 1200@1440,900 1300@0,0", 7);
	play("moved to another", "1000@1440,900 1100@2160,900 1200@0,0", 7);
	play("tap on android, none there", "1000@1440,900 1100@0,0", 5);
	play("tap below, then on setup", "1000@1440,1560 1100@0,0 1200@2160,900 1300@0,0", 7);
	return 0;
}
"""

EXPECTED = """outside 0 undrawn 0
nothing pressed: nothing
up: macos at 1020
down: android at 1020
power: setup at 1020
a spike: nothing
down since power on: nothing
down since power on, let go, down: android at 1520
power since power on, down as well: nothing
both, up let go first: nothing
both, then up: macos at 2020
down, no android: nothing
power, no installer: nothing
tap on macos: macos at 1120
tap on android: android at 1120
tap on setup: setup at 1120
tap between: nothing
tap below: nothing
resting: nothing, but one is marked
finger since power on: nothing
moved off: nothing
moved off and back: android at 1320
moved to another: nothing
tap on android, none there: nothing
tap below, then on setup: setup at 1320
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        (folder / 'test.c').write_text(TEST)
        subprocess.run(['cc', '-std=gnu11', '-O1', '-g', '-Wall', '-Wextra', '-Werror', '-Wno-unused-const-variable', *ASAN,
                        '-I', str(MENU), 'test.c', '-o', 'test'], cwd=folder, check=True)
        got = subprocess.run([str(folder / 'test')], cwd=folder, capture_output=True, text=True, check=True, timeout=60).stdout
        if args.preview:
            from PIL import Image
            for which in ('keys', 'touch', 'marked', 'setup', 'alone'):
                picture = Image.frombytes('RGB', (1808, 2880), (folder / f'{which}.raw').read_bytes(), 'raw', 'BGRX').crop((0, 0, 1800, 2880))
                picture.transpose(Image.ROTATE_90).save(args.preview / f'{which}.png')
    print(got, end='')
    if got != EXPECTED:
        raise SystemExit(f'expected:\n{EXPECTED}')
    print('the start menu draws and chooses as written')


if __name__ == '__main__':
    main()
