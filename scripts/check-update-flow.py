#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""macOS host simulation. Pass the output directory of build-status-app.sh.
Uses the same cross tools and QEMU as check-start-stage.py. Only loopback and temporary files are used.
"""
import argparse
import gzip
import http.server
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer/tablet'))
import setup  # noqa: E402


def script(name):
    return SimpleNamespace(**runpy.run_path(str(ROOT / 'scripts' / (name + '.py'))))


stage = script('check-start-stage')
builder = script('build-installer')
fixture = script('check-installer-verify')
recovery = script('check-installer-recovery')
sha = fixture.sha


def boot_line(work, target):
    """Carry the controller's actual target through the driver's commit and the AArch64 stage."""
    code = (ROOT / 'package/BootReset.c').read_text()
    commit = code[code.index('static int next_mark('):code.index('int boot_reset_next(')]
    src = work / 'request.c'
    src.write_text(r'''
#include <stdio.h>
#include "LiuqinStatus.h"
#include "NextStart.h"
#include "BootResetCore.h"
''' + commit + r'''
static unsigned char memory[256];
static int get(void *p, unsigned char at, unsigned char *v) { *v = memory[at]; return 0; }
static int put(void *p, unsigned char at, unsigned char v) { memory[at] = v; return 0; }
int main(int argc, char **argv) {
    struct ns_cells c = { get, put, NULL };
    char result[96];
    if (argc != 2 || next_commit(&c, lq_restart_target(argv[1]), result, sizeof result)) return 1;
    printf("%u,%u", memory[NS_CELL], memory[NS_CELL+1]);
    return 0;
}
''')
    subprocess.run(['cc', '-std=c11', '-I', ROOT / 'package', src, '-o', work / 'request'], check=True)
    cells = subprocess.check_output([work / 'request', target], text=True)
    subprocess.run([ROOT / 'scripts/build-start-stage.sh', work / 'stage', *stage.FLAGS,
                    '-DSTART_TEST_CELLS=' + cells, '-DSTART_TEST_STUCK=0', '-DSTART_TEST_CHOICE=0'], check=True)
    tree = b'/dts-v1/; / { chosen { bootargs = "old"; }; memory { device_type = "memory"; reg = <0 0x80000000 0 0>; }; };'
    dtb = subprocess.check_output(['dtc', '-q', '-I', 'dts', '-O', 'dtb'], input=tree)
    mac, linux = (gzip.compress(stage.compile_system(work, name, 0x500000), mtime=0) for name in ('macos', 'linux'))
    installer = stage.boot_image(linux, b'INSTALLRD', 2, dtb, builder.LINE)
    image = stage.start_image.make((work / 'stage').read_bytes(), stage.boot_image(mac), None, installer)
    said = stage.run(work, target, image)
    assert said.startswith('linux el 1 caches 0') and ':INSTALLRD' in said, said
    line = re.search(r" line '([^']+)'", said)[1]
    assert line == builder.LINE + ' liuqin.wish=' + target, line
    print('PASS: controller → driver → QEMU', target, cells, line.split()[-1], flush=True)
    return line


def installer_image(version):
    """Two compressed newc archives, with a small pack and the real installer sources."""
    files = fixture.pack_files()
    files['manifest.bin'] = recovery.MANIFEST
    info = dict(version=version, memory=12, board=fixture.BOARD['board']['description'], kernel_args=fixture.ARGS,
                system=recovery.PACK, files={k: sha(v) for k, v in files.items()})
    files['pack.json'] = json.dumps(info).encode()
    pack = {'pack': (0o040755, b'')}
    pack.update({'pack/' + name: (0o100644, data) for name, data in files.items()})
    programs = builder.programs()
    for name in list(programs):
        for parent in Path(name).parents:
            programs.setdefault(parent.as_posix(), (0o040755, b''))
    ramdisk = b''.join(builder.packed(builder.archive(entries), level=1) for entries in (programs, pack))
    return stage.boot_image(b'kernel', ramdisk)


def release(tag, image):
    return dict(tag_name=tag, draft=False, prerelease='-pre.' in tag, assets=[
        dict(name='installer.json', state='uploaded', size=200),
        dict(name='installer.img', state='uploaded', size=len(image), digest='sha256:' + sha(image))])


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path[1:]
        self.server.hits.append((name, self.headers.get('Range')))
        data = self.server.files.get(name)
        if data is None:
            return self.send_error(404)
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        offset = int(self.headers.get('Range', 'bytes=0-')[6:-1])
        self.send_response(206 if offset else 200)
        if offset:
            self.send_header('Content-Range', f'bytes {offset}-{len(data) - 1}/{len(data)}')
        self.send_header('Content-Length', str(len(data) - offset))
        self.end_headers()
        self.wfile.write(data[offset:])

    def log_message(self, *_):
        pass


def install(work, line, have, want):
    """Enter through main and unpack the confirmed image. Replace only system boundaries with the recovery fixture."""
    class Finished(SystemExit):
        pass

    case = recovery.Recovery()
    try:
        case.setUp()
        case.present.about = dict(version=have)
        case.tablet.model = setup.model.Model(12 << 30, 512 * 10**9, 'dsi_display0=m81_36_02_0a')
        case.tablet.mounted_macos = lambda: True
        with case.open() as target:
            target.write()
            target.finish(recovery.MANIFEST)
            target.clear_state()
        before = case.store()
        ui = Mock()
        def confirm(title, text, items, **kwargs):
            if title != '有新版本 ' + want:
                raise AssertionError((title, text))
            return 'go'
        ui.choose.side_effect = confirm
        root = work / ('new-' + want)
        root.mkdir()

        def switch(program, argv, env):
            assert env['INSTALLER_WISH'] == 'update' and env['INSTALLER_INITRD'] == '/initrd'
            assert (root / argv[1].lstrip('/')).read_bytes() == Path(setup.__file__).read_bytes()
            pack = setup.bootimage.Pack(root / 'pack')
            assert pack.version == want
            pack.ready()
            case.i.pack = pack
            case.i.asked()
            case.i.do_update.assert_called_once()
            case.i.write_boot.assert_called_once()
            case.i.do_install.assert_not_called()
            case.new_store.assert_not_called()
            setup.wipe.assert_not_called()
            assert before == case.store()
            raise Finished

        real_read, real_run = Path.read_text, subprocess.run

        def read(path, *args, **kwargs):
            return line if str(path) == '/proc/cmdline' else real_read(path, *args, **kwargs)

        def command(args, **kwargs):
            if args[0] not in ('mount', 'umount'):
                return real_run(args, **kwargs)

        with (patch.dict(os.environ), patch.object(sys, 'argv', ['setup.py', '--pack', str(work / 'empty')]),
              patch.object(Path, 'read_text', read), patch.object(setup, 'Tablet', return_value=case.tablet),
              patch.object(setup, 'Ui', return_value=ui), patch.object(setup.Installer, 'network'),
              patch.object(tempfile, 'mkdtemp', return_value=str(root)), patch.object(subprocess, 'run', command),
              patch.object(os, 'chdir'), patch.object(os, 'chroot'), patch.object(os, 'fchdir'),
              patch.object(setup, 'mounts_below', return_value=False), patch.object(os, 'execve', switch),
              case.assertRaises(Finished)):
            os.environ.pop('INSTALLER_WISH', None)
            setup.main()
        assert ui.choose.call_count == 1 and ui.choose.call_args.args[0] == '有新版本 ' + want
        assert ui.choose.call_args.args[2][0]['title'] == '下载并更新'
    finally:
        case.doCleanups()


def exercise(work, server, binary):
    base = f'http://127.0.0.1:{server.server_port}/'
    lines = {}
    for have, stable, previews, enabled, want in (
            ('0.4.1', '0.4.1', ['0.4.2-pre.1'], True, '0.4.2-pre.1'),
            ('0.4.2-pre.2', '0.4.1', ['0.4.2-pre.10', '0.4.2-pre.2'], True, '0.4.2-pre.10'),
            ('0.4.2-pre.10', '0.4.2', ['0.4.2-pre.11'], True, '0.4.2'),
            ('0.4.2-pre.10', '0.4.3', ['0.4.4-pre.1'], False, '0.4.3'),
            ('0.4.1', '0.4.3', ['0.4.4-pre.1'], True, '0.4.4-pre.1'),
            ('0.4.1', '0.4.1', ['0.4.2-pre.1'], False, None),
            ('0.4.3', '0.4.1', ['0.4.3-pre.10'], True, None)):
        image = installer_image(want or stable)
        tag = want or stable
        meta = dict(version=tag, size=len(image), sha256=sha(image), models=dict(memory=[12], touch=[0, 1]))
        listed = [release(v, image) for v in [stable, *previews]]
        listed += [dict(release('9.0.0', image), draft=True), release('9.0.0-rc.1', image), release('9.00.1', image),
                   dict(release('9.0.1', image), prerelease=True), dict(release('9.0.2-pre.1', image), assets=[])]
        hit = 'cnb/download/' + tag + '/'
        server.hits = []
        server.files = {'cnb/latest/download/installer.json': dict(meta, version=stable), 'api?per_page=100': listed,
                        hit + 'installer.json': meta, hit + 'installer.img': image}
        answer = subprocess.check_output([binary, str(server.server_port), have, str(int(enabled))], text=True).split()
        target = 'update-pre' if enabled else 'update'
        assert answer == ([want, target] if want else ['-', '-']), (have, answer)
        if not want:
            inst = setup.Installer(None, None, None, previews=enabled)
            assert setup.number_of(inst.check_release(have)['version']) <= setup.number_of(have)
            assert not any(path.endswith('.img') for path, _ in server.hits)
            print('PASS: no update', have, enabled)
            continue
        if target not in lines:
            lines[target] = boot_line(work, answer[1])
        path = work / f"installer-{want}-{meta['sha256']}.img"
        path.write_bytes(image[:123])
        if want == '0.4.2-pre.10':
            # Wrong mirror image, correct GitHub asset. The second download must restart at byte 0.
            server.files[hit + 'installer.img'] = bytes(len(image))
            remote = release(tag, image)
            for asset in remote['assets']:
                asset['url'] = base + 'assets/' + asset['name']
            server.files.update({'api/tags/' + tag: remote, 'assets/installer.json': meta, 'assets/installer.img': image})
        install(work, lines[target], have, want)
        requests = [(p, r) for p, r in server.hits if p.endswith('.img')]
        assert requests == [(hit + 'installer.img', 'bytes=123-')] + (
            [('assets/installer.img', None)] if want == '0.4.2-pre.10' else []), requests
        if not enabled:
            assert not any('per_page' in p for p, _ in server.hits)
        print('PASS:', have, '→', want, requests, 'unpacked, simulated update preserved store', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('status_app', type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit('Assertions required')
    with tempfile.TemporaryDirectory() as directory, http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_port}/'
        try:
            with patch.multiple(setup, DOWNLOAD_DIR=Path(directory), MIRROR_LATEST=base + 'cnb/latest/download/',
                                RELEASE=base + 'api/latest', LATEST=base + 'site/latest/download/'):
                exercise(Path(directory), server, args.status_app / 'tests/mipad_update_test')
        finally:
            server.shutdown()


if __name__ == '__main__':
    main()
