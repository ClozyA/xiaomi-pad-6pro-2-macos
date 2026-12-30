#!/usr/bin/env python3
"""Host tests of the keyboard cover: the I2C engine core, the bridge's frames, the touchpad conversion, the HID devices with stubs, when
the on-screen keyboard shows and when the touch screen gets its firmware again."""
import shutil
import subprocess
from host_flags import ASAN
import sys
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / 'package'
TESTS = PACKAGE / 'tests'


def main():
    cc, cxx = ('gcc', 'g++') if sys.platform == 'win32' else ('clang', 'clang++')
    if not shutil.which(cc) or not shutil.which(cxx):
        sys.exit(f'{cc} or {cxx} not found')
    flags = ['-Wall', '-Wextra', '-Werror', '-O1', '-g', *ASAN, '-fno-sanitize-recover=all']
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)

        def test(name, *command):
            program = folder / name
            subprocess.run([*map(str, command), '-o', str(program)], check=True)
            print(f'== {name}', flush=True)
            subprocess.run([str(program)], check=True)

        c = [cc, '-std=c11', *flags]
        test('geni', *c, TESTS / 'geni_i2c_host.c', PACKAGE / 'GeniI2c.c')
        test('frames', *c, TESTS / 'liuqin_keyboard_frame_host.c')
        test('touch-reload', *c, TESTS / 'touch_reload_host.c')
        test('wn8030', *c, TESTS / 'wn8030_host.c', PACKAGE / 'Wn8030.c')
        test('on-screen-keyboard', cxx, '-std=c++17', *flags, PACKAGE.parent / 'userland/osk/tests/osk_policy.cpp')
        test('touch-keyboard-keys', cxx, '-std=c++17', *flags, PACKAGE.parent / 'userland/osk/tests/touch_keys.cpp')
        codec = folder / 'Wn8030.o'
        subprocess.run([*c, '-c', str(PACKAGE / 'Wn8030.c'), '-o', str(codec)], check=True)
        for macos in (0, 1):
            test(f'cover-macos{macos}', cxx, '-std=c++17', *flags, f'-DXNU_TARGET_OS_OSX={macos}',
                 '-I', TESTS / 'keyboard-hid', TESTS / 'keyboard_cover_host.cpp', codec)


if __name__ == '__main__':
    main()
