#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Host-only recovery tests. All partition I/O goes to a disposable file."""
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

if os.name == 'nt':
    sys.modules['fcntl'] = SimpleNamespace(ioctl=lambda *args: None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'installer/tablet'))
import setup
from setup import Refused, seed, system

B = system.BLOCK
SIZE = 2 * B
BLOB = seed.pack(SIZE, {})
IDENTITY = seed.identity(SIZE, {})
MANIFEST = b'M' * B
PLAIN = b'A' * B + b'B' * B
TABLE = b''.join(hashlib.sha256(PLAIN[i:i + B]).digest() for i in (0, B))
WINDOW = dict(name='OS', offset=system.MIB, size=len(PLAIN),
              table=dict(offset=2 * system.MIB, size=len(TABLE), sha256=hashlib.sha256(TABLE).hexdigest()),
              source=dict(kind='archive', start=0, size=len(PLAIN)))
PACK = dict(image_bytes=3 * system.MIB, manifest_sha256=hashlib.sha256(MANIFEST).hexdigest(), windows=[WINDOW])
SECOND = dict(WINDOW, name='SystemOS', offset=WINDOW['offset'] + SIZE,
              table=dict(WINDOW['table'], offset=WINDOW['table']['offset'] + len(TABLE)),
              source=dict(kind='raw', start=SIZE, size=SIZE))


class Archive:
    """Two clusters with a power cut after the first persisted checkpoint."""
    size = len(PLAIN)
    done = 0
    interrupt = False

    def __init__(self, stream, size):
        self.stream = stream

    def go_on(self, state, stream):
        self.done, self.stream = state['at'], stream

    def clusters(self, put):
        while self.done < self.size:
            put(self.done, self.stream.read(B))
            self.done += B
            self.state = dict(at=self.done)
            yield
            if self.interrupt:
                raise InterruptedError


def stream(start, size, progress):
    data = io.BytesIO(PLAIN[start:start + size])
    data.at = 0
    return data


class FileSystem(system.System):
    def __init__(self, device, pack, report=None):
        super().__init__(device, pack, report, stream=stream, archive=Archive)


class Recovery(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if os.name == 'nt':
            # Each small window uses one reader. Windows file descriptors lack positional I/O.
            open_fd = os.open

            def binary_open(path, flags, *args, **kwargs):
                return open_fd(path, flags | os.O_BINARY, *args, **kwargs)

            def pread(fd, count, at):
                os.lseek(fd, at, os.SEEK_SET)
                return os.read(fd, count)

            def pwrite(fd, data, at):
                os.lseek(fd, at, os.SEEK_SET)
                return os.write(fd, data)

            self.enterContext(patch.object(os, 'open', binary_open))
            self.enterContext(patch.object(os, 'pread', pread, create=True))
            self.enterContext(patch.object(os, 'pwrite', pwrite, create=True))
        self.enterContext(patch.object(system, 'RESERVE', system.MIB))
        self.path = folder / 'macos'
        with self.path.open('wb') as file:
            file.truncate(9 * system.MIB)
        self.start = self.path.stat().st_size - system.RESERVE - 4 * B
        self.boot = folder / 'boot'
        self.boot.write_bytes(b'original boot')
        self.present = SimpleNamespace(macos=b'old', volume=Mock(return_value=(BLOB, 42)))
        self.tablet = SimpleNamespace(present=self.present, storage=Mock(macos=True, room=463),
                                      macos_device=self.path, mounted_macos=lambda: False, macos_in_userdata=lambda: False,
                                      nodes=dict(boot_a=(self.boot, None), userdata=('userdata',), metadata=('metadata',)),
                                      slot='boot_a', changed=set(), words={}, disk='disk', open_storage=Mock())
        pack = SimpleNamespace(system=PACK, manifest=lambda: MANIFEST, seeds=folder)
        self.i = setup.Installer(Mock(), self.tablet, pack)
        self.i.ui.ask.return_value = dict(value=128)
        self.i.ready = self.i.network = self.i.message = Mock()
        self.i.boot_image = Mock(return_value=b'new boot')
        self.i.write_boot = Mock()
        self.i.do_install = Mock(wraps=self.i.do_install)
        self.i.do_update = Mock(wraps=self.i.do_update)
        for name in ('Work', 'restart', 'writable', 'wipe'):
            self.enterContext(patch.object(setup, name))
        self.enterContext(patch.object(seed, 'for_size', return_value=(BLOB, SIZE, IDENTITY)))
        self.enterContext(patch.object(system, 'System', FileSystem))
        with self.open() as target:
            target.new_store(SIZE, IDENTITY)
            system.write_all(target.fd, b'\x01' + bytes(B - 1) + b'U' * B, self.start + B)
        self.new_store = self.enterContext(patch.object(system.System, 'new_store', autospec=True,
                                                        side_effect=system.System.new_store))

    def open(self):
        return closing(system.System(self.path, self.i.pack.system))

    def store(self):
        with self.open() as target:
            return system.read_all(target.fd, 4 * B, self.start)

    def record(self, **state):
        with self.open() as target:
            target._keep(**state)

    def refuse(self, action=None):
        before = self.path.read_bytes()
        with self.assertRaisesRegex(Refused, '无法确认旧数据归属.*重新安装 macOS'):
            (action or self.i.go_on)()
        self.assertEqual(before, self.path.read_bytes())
        for call in (self.new_store, setup.wipe, self.i.do_install, self.i.write_boot):
            call.assert_not_called()

    def test_fresh_install_preserves_system_open_error(self):
        error = Refused('the partition for macOS is too small')
        with patch.object(system, 'System', side_effect=error), self.assertRaises(Refused) as caught:
            self.i.do_install(128)
        self.assertIs(caught.exception, error)

    def interrupt_install(self):
        with patch.object(self.i, 'put_system', side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.i.install()
        self.i.do_install.assert_called_once_with(128)
        self.i.do_install.reset_mock()
        setup.wipe.reset_mock()
        with self.open() as target:
            self.assertEqual(target._state()['mode'], 'install')
        self.assertEqual(self.i.unfinished(), 0)

    def test_exact_reads(self):
        with patch.object(os, 'pread', return_value=PLAIN) as read:
            self.assertEqual(system.read_all(7, 0, 11), b'')
            read.assert_not_called()
            self.assertIs(system.read_all(7, SIZE, 11), PLAIN)
            read.assert_called_once_with(7, SIZE, 11)
        with patch.object(os, 'pread', side_effect=[b'ab', b'c', b'de']) as read:
            result = system.read_all(7, 5, 11)
            self.assertIsInstance(result, bytes)
            self.assertEqual(result, b'abcde')
            self.assertEqual([c.args for c in read.call_args_list], [(7, 5, 11), (7, 3, 13), (7, 2, 14)])
        for fragments in ([b''], [b'ab', b'']):
            with patch.object(os, 'pread', side_effect=fragments), self.assertRaisesRegex(Refused, 'ends too early'):
                system.read_all(7, 5, 11)

    def test_short_writes(self):
        with patch.object(os, 'pwrite', side_effect=[2, 1, 2]) as write:
            system.write_all(7, b'abcde', 11)
            self.assertEqual([c.args for c in write.call_args_list],
                             [(7, b'abcde', 11), (7, b'cde', 13), (7, b'de', 14)])

    def test_stalled_write_recovery(self):
        self.readback_fixture()
        self.damage = None
        pwrite = os.pwrite
        for prefix in (0, 17):
            offsets = []

            def stall(fd, data, at):
                if not WINDOW['offset'] <= at < WINDOW['offset'] + SIZE:
                    return pwrite(fd, data, at)
                offsets.append(at)
                if prefix and len(offsets) == 1:
                    return pwrite(fd, data[:prefix], at)
                self.assertEqual(len(offsets), 2 if prefix else 1, 'retried a stalled write')
                return 0

            with patch.object(os, 'pwrite', stall), self.assertRaisesRegex(Refused, 'no progress'):
                self.i.go_on()
            self.assertEqual(offsets, [WINDOW['offset'] + n for n in ([0, prefix] if prefix else [0])])
            self.assertEqual(self.events, [])
            with self.open() as target:
                self.assertEqual(target.manifest(), bytes(B))
                self.assertEqual(target._state()['mode'], 'install')
        self.i.go_on()
        self.assertEqual(self.events, ['check', 'verified', 'finish'])
        with self.open() as target:
            self.assertTrue(target.is_there())

    def test_first_install(self):
        self.present.macos = None
        with self.open() as target:
            system.write_all(target.fd, bytes(4 * B), self.start)
        self.interrupt_install()
        self.i.go_on()
        self.i.do_install.assert_called_once_with(None)
        self.new_store.assert_called_once()
        setup.wipe.assert_not_called()

    def test_confirmed_reinstall(self):
        self.interrupt_install()
        self.i.go_on()
        self.i.do_install.assert_called_once_with(None)
        self.new_store.assert_called_once()
        setup.wipe.assert_not_called()

    def test_changed_boot_or_store(self):
        self.interrupt_install()
        self.present.volume.side_effect = OSError
        self.refuse()
        self.present.volume.side_effect = None
        self.boot.write_bytes(b'other boot')
        self.refuse()
        self.boot.write_bytes(b'original boot')
        with self.open() as target:
            system.write_all(target.fd, b'X', self.start + 24)
        self.refuse()

    def test_update(self):
        before = self.store()
        with patch.object(Archive, 'interrupt', True), self.assertRaises(InterruptedError):
            self.i.do_update()
        self.i.do_update.reset_mock()
        self.assertEqual(self.i.unfinished(), 0.5)
        with self.open() as target:
            self.assertEqual(target._state()['mode'], 'update')
        self.i.go_on()
        self.i.do_update.assert_called_once_with()
        self.i.do_install.assert_not_called()
        self.i.write_boot.assert_called_once()
        self.new_store.assert_not_called()
        setup.wipe.assert_not_called()
        self.assertEqual(self.store(), before)
        with self.open() as target:
            self.assertTrue(target.has_store(SIZE, IDENTITY))
            self.assertEqual(target._state(), {})
            self.assertTrue(target.is_there())

    def test_missing_or_unknown_intent(self):
        self.refuse()
        for state in (dict(windows=[]), dict(mode='unknown'), dict(mode='install'), dict(mode='install', erase=True)):
            self.record(**state)
            self.refuse()
        self.present.macos = None
        with self.open() as target:
            system.write_all(target.fd, bytes(4 * B), self.start)
        self.record(windows=[])
        self.refuse()
        self.record(mode='update')
        self.refuse()

    def test_read_errors(self):
        self.record(mode='update')
        for error in (Refused, subprocess.SubprocessError, OSError):
            self.present.volume.side_effect = error
            self.refuse()
            self.refuse(self.i.do_update)
            self.present.volume.side_effect = None
            with patch.object(system, 'System', side_effect=error):
                self.refuse()
        with patch.object(system.System, '_state', side_effect=OSError):
            self.refuse()

    def test_wrong_identity(self):
        self.record(mode='update')
        self.present.volume.return_value = seed.pack(SIZE, {0: b'X' * B}), 42
        self.refuse()
        self.refuse(self.i.do_update)
        self.present.volume.return_value = b'', 42
        self.refuse()
        self.tablet.storage.macos = None
        self.refuse()

    def test_archive_and_window_checkpoints(self):
        self.interrupt_install()
        with self.open() as target:
            intent = target._state()
            with patch.object(Archive, 'interrupt', True), self.assertRaises(InterruptedError):
                target.write()
            self.assertEqual(target._state(), dict(intent, windows=[], window=dict(name='OS', at=B)))
        with self.open() as target:
            target.write()
            self.assertEqual(target._state(), dict(intent, windows=['OS']))
            target.check()

    def readback_fixture(self, existing=False):
        self.i.pack.system = dict(PACK, windows=[WINDOW, SECOND])
        setup.Work.return_value.at = 2
        self.requests, self.events = [], []

        def download(start, size, progress):
            self.requests.append((start, size))
            return io.BytesIO((PLAIN * 2)[start:start + size])

        self.enterContext(patch.object(sys.modules[__name__], 'stream', download))
        if existing:
            with self.open() as target:
                target.write()
                target.check()
                target.finish(MANIFEST)
                # Stale progress must not suppress repair, even with an archive checkpoint.
                target._keep(mode='update', windows=['OS', 'SystemOS'], window=dict(name='OS', at=B))
            self.requests.clear()
        else:
            self.interrupt_install()

        check, finish = FileSystem.check, FileSystem.finish

        def verify(target):
            self.events.append('check')
            self.assertLessEqual(self.events.count('check'), 2, 'unbounded repair')
            if self.damage is not None:
                system.write_all(target.fd, b'!', self.damage)
            check(target)
            self.assertNotIn('failure', target._state())
            self.events.append('verified')

        def commit(target, manifest):
            self.events.append('finish')
            finish(target, manifest)

        self.enterContext(patch.object(FileSystem, 'check', verify))
        self.enterContext(patch.object(FileSystem, 'finish', commit))

    def retry_damage(self, bad, good, position):
        self.readback_fixture()
        with self.open() as target:
            intent = target._state()
        self.damage = bad['table']['offset'] if position == 'table' else bad['offset'] + position + 7
        with self.assertRaisesRegex(Refused, f'{bad["name"]}.*{position}'):
            self.i.go_on()
        self.assertEqual(self.events, ['check'])
        self.assertEqual(self.requests, [(0, SIZE), (SIZE, SIZE)])
        self.assertEqual(self.i.unfinished(), 0.5)
        with self.open() as target:
            self.assertEqual(target.manifest(), bytes(B))
            self.assertEqual(target._state(), dict(intent, windows=[good['name']],
                                                   failure=dict(name=bad['name'], position=position)))
        self.damage = None
        self.requests.clear()
        self.i.go_on()
        self.assertEqual(self.requests, [(bad['source']['start'], SIZE)])
        self.assertEqual(self.events, ['check', 'check', 'verified', 'finish'])
        with self.open() as target:
            self.assertTrue(target.is_there())
            self.assertEqual(target._state(), {})

    def test_table_retry(self):
        self.retry_damage(SECOND, WINDOW, 'table')

    def test_block_retry(self):
        self.retry_damage(WINDOW, SECOND, B)

    def test_persistent_damage_on_resume(self):
        self.readback_fixture()
        self.damage = SECOND['table']['offset']
        for attempt in (1, 2):
            with self.assertRaisesRegex(Refused, 'SystemOS.*table'):
                self.i.go_on()
            self.assertEqual(self.events, ['check'] * attempt)
            with self.open() as target:
                self.assertEqual(target.manifest(), bytes(B))
                self.assertEqual(target._state()['windows'], ['OS'])
        self.assertEqual(self.requests, [(0, SIZE), (SIZE, SIZE), (SIZE, SIZE)])

    def test_invalidation_io_error(self):
        self.readback_fixture(existing=True)
        self.damage = WINDOW['offset']
        with patch.object(FileSystem, '_keep', side_effect=OSError('STATE interrupted')), \
                self.assertRaisesRegex(OSError, 'STATE interrupted'):
            self.i.do_update()
        self.assertEqual(self.events, ['check'])
        self.assertEqual(self.requests, [])
        with self.open() as target:
            self.assertEqual(target.manifest(), bytes(B))

    def test_existing_manifest_repair(self):
        self.readback_fixture(existing=True)
        with self.open() as target:
            system.write_all(target.fd, b'!', WINDOW['offset'])
        self.damage = None
        self.i.do_update()
        self.assertEqual(self.requests, [(0, SIZE)])
        self.assertEqual(self.events, ['check', 'check', 'verified', 'finish'])
        with self.open() as target:
            self.assertTrue(target.is_there())
            self.assertEqual(target._state(), {})

    def test_existing_manifest_persistent_damage(self):
        self.readback_fixture(existing=True)
        self.damage = WINDOW['offset']
        with self.assertRaisesRegex(Refused, 'OS.*at 0'):
            self.i.do_update()
        self.assertEqual(self.requests, [(0, SIZE)])
        self.assertEqual(self.events, ['check', 'check'])
        with self.open() as target:
            self.assertEqual(target.manifest(), bytes(B))
            self.assertEqual(target._state(), dict(system=PACK['manifest_sha256'], mode='update',
                                                   windows=['SystemOS'], failure=dict(name='OS', position=0)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
