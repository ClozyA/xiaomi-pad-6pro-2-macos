#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Host-only recovery tests. All partition I/O goes to a disposable file."""
import gzip
import hashlib
import io
import os
import random
import runpy
import struct
import subprocess
import sys
import tempfile
import threading
import tracemalloc
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

if os.name == 'nt':
    sys.modules['fcntl'] = SimpleNamespace(ioctl=lambda *args: None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'installer/tablet'))
import disk
import setup
from setup import Refused, bootimage, payload, seed, start_image, system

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


class PartitionTable(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'gpt'

    def image(self, *, other=31, back=1, guid=b'G' * 16, first=4, last=28, count=64, array=29):
        # Empty entries let even overlapping arrays have valid CRCs.
        image = bytearray(32 * disk.SECTOR)

        def header(lba, alternate, start, end, identity, table, entries):
            at = lba * disk.SECTOR
            disk.HEADER.pack_into(image, at, b'EFI PART', 0x10000, 92, 0, 0, lba, alternate, start, end,
                                  identity, table, entries, 128, zlib.crc32(bytes(entries * 128)))
            struct.pack_into('<I', image, at + 16, disk.header_crc(image[at:at + 92], 92))

        header(1, other, 4, 28, b'G' * 16, 2, 64)
        header(31, back, first, last, guid, array, count)
        self.path.write_bytes(image)
        return image

    def test_refuse_malformed_copies(self):
        for change in (dict(other=1), dict(back=2), dict(guid=b'X' * 16), dict(first=5), dict(last=27),
                       dict(count=63), dict(array=2), dict(array=3), dict(array=28),
                       dict(other=2**64 - 1), dict(array=2**64 - 1)):
            with self.subTest(change=change):
                original = self.image(**change)
                with self.assertRaises(disk.Refused):
                    disk.Table(self.path)
                self.assertEqual(self.path.read_bytes(), original)

    def test_round_trip(self):
        original = self.image()
        table = disk.Table(self.path)
        entries = bytearray(table.entries)
        disk.ENTRY.pack_into(entries, 0, disk.APFS, b'P' * 16, 4, 28, 0, 'macos'.encode('utf-16-le'))
        updated = table.write(bytes(entries))
        self.assertEqual(updated.part('macos').last, 28)
        updated.write(table.entries)
        self.assertEqual(self.path.read_bytes(), original)


class BootDetection(unittest.TestCase):
    stage = bytes(56) + b'ARM\x64' + bytes(4096 - 60)

    @staticmethod
    def boot(kernel):
        page = bytearray(4096)
        struct.pack_into('<8sII', page, 0, b'ANDROID!', len(kernel), 7)
        struct.pack_into('<I', page, 40, 4)
        return bytes(page) + kernel + b'!' * (-len(kernel) % 4096) + b'ramdisk' + bytes(4089) + b'signature'

    def test_android_round_trip(self):
        raw = self.stage + b'android'
        for kernel, calls in ((gzip.compress(raw, mtime=0) + b'tail', 1), (raw, 0)):
            with self.subTest(gzip=bool(calls)):
                image = self.boot(kernel)
                with patch.object(start_image, 'gunzip', wraps=start_image.gunzip) as gunzip:
                    present = bootimage.Present(image)
                self.assertEqual(gunzip.call_count, calls)
                self.assertIsNone(present.parts)
                self.assertIsNone(present.macos)
                self.assertEqual(present.android['android'], raw)
                kept = start_image.boot_parts(gzip.decompress(present.android['keep']))
                self.assertEqual(kept[1], kernel if calls else bytes(len(kernel)))
                self.assertEqual(kept[2], bytes(7))
                menu = start_image.make(self.stage, (b'mac', b'', image[:4096]), present.android,
                                        about={'version': 'test'})
                restored = bootimage.Present(menu)
                self.assertEqual(restored.macos, b'mac')
                self.assertEqual(restored.android, dict(present.android, page=menu[:4096]))
                self.assertEqual(restored.about, {'version': 'test'})
                self.assertEqual(start_image.android_boot(menu), image)

    def test_legacy_macos(self):
        raw = self.stage.ljust(0x100000, b'\0') + payload.MAGIC
        present = bootimage.Present(self.boot(gzip.compress(raw, mtime=0)))
        self.assertIsNone(present.parts)
        self.assertIsNone(present.android)
        self.assertEqual(present.macos, raw)

    def test_invalid(self):
        for image in (b'bad', self.boot(b'unknown'), self.boot(b'\x1f\x8b'), self.boot(self.stage)[:4096]):
            present = bootimage.Present(image)
            self.assertIsNone(present.parts)
            self.assertIsNone(present.android)
            self.assertIsNone(present.macos)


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
    def __init__(self, device, pack, report=None, readonly=False):
        super().__init__(device, pack, report, stream=stream, archive=Archive, readonly=readonly)


class ArchiveWorkers(unittest.TestCase):
    def test_drain_before_close(self):
        self.drain(secondary=False)

    def test_original_worker_error(self):
        self.drain(secondary=True)

    def drain(self, secondary):
        apple = system.apple
        # Exercise the real cluster scheduler with four synthetic plaintext segments.
        archive = object.__new__(apple.Archive)
        archive.main = archive.mac = bytes(32)
        archive.entry, archive.segment, archive.per = 8, B, 4
        archive.size, archive.workers = 4 * B, 2
        archive.at = archive.done = archive.cluster = 0
        archive.stream = io.BytesIO(struct.pack('<II', B, B) * 4 + bytes(32 * 5) + PLAIN * 2)
        self.enterContext(patch.object(apple, '_ctr', lambda key, iv, data: data))
        self.enterContext(patch.object(apple, '_mac', return_value=archive.mac))
        blocked, resume, cancelled, closed = (threading.Event() for _ in range(4))
        original = OSError('first segment')
        writes = []

        class Pool(ThreadPoolExecutor):
            def submit(self, fn, prk, index, *args):
                job = super().submit(fn, prk, index, *args)
                if index == 3:
                    job.add_done_callback(lambda f: cancelled.set() if f.cancelled() else None)
                return job

        def segment(prk, index, data, size, mac, checksum, after):
            if index == 0:
                self.assertTrue(blocked.wait(5))
                raise original
            if index == 1:
                blocked.set()
            self.assertTrue(resume.wait(10))
            if index == 1:
                after(data)
                if secondary:
                    raise ValueError('secondary failure')

        target = object.__new__(system.System)
        target.fd = 7
        target.stream = lambda *args: archive.stream
        target.archive = lambda *args: archive
        window = dict(WINDOW, size=archive.size)
        table = bytearray(4 * 32)

        def write(fd, data, at):
            writes.append((at, data, closed.is_set(), archive.stream.closed))

        def install():
            try:
                target._archive(window, table, None, {}, None)
            finally:
                closed.set()  # simulate closing the partition fd

        self.enterContext(patch.object(system, 'write_all', write))

        archive._segment = segment
        with Pool(2) as archive.pool, ThreadPoolExecutor(1) as caller:
            result = caller.submit(install)
            try:
                # With both remaining workers gated, the fourth job must be cancelled.
                self.assertTrue(cancelled.wait(5))
                self.assertFalse(closed.is_set())
                self.assertFalse(result.done())
            finally:
                resume.set()
            self.assertIs(result.exception(timeout=5), original)
        self.assertEqual(writes, [(WINDOW["offset"] + B, PLAIN[B:], False, False)])
        self.assertTrue(archive.stream.closed)
        self.assertEqual((archive.done, archive.cluster), (0, 0))


class PlainWindows(unittest.TestCase):
    def exercise(self, plain, kind='deflate', *, truncate=False, excess=0):
        packed = zlib.compress(plain, wbits=-15) if kind == 'deflate' else plain
        if truncate:
            packed = packed[:-1]
        size = len(plain) - excess
        window = dict(WINDOW, size=size, source=dict(kind=kind, start=0, size=len(packed)))
        target = object.__new__(system.System)
        stream = io.BytesIO(packed)
        target.fd, target.stream = 7, lambda *args: stream
        table = bytearray(((size + B - 1) // B) * 32)
        expected = memoryview(plain)
        written = 0

        def write(fd, data, at):
            nonlocal written
            self.assertEqual(at, WINDOW['offset'] + written)
            self.assertLessEqual(written + len(data), size)
            self.assertLessEqual(len(data), 2 * system.MIB)
            if len(data) >= B:
                self.assertIsInstance(data, memoryview)
                self.assertEqual(len(data) % B, 0)
                if kind == 'raw':
                    self.assertIsInstance(data.obj, bytes)
            self.assertTrue(data == expected[written:written + len(data)])
            written += len(data)

        with patch.object(system, 'write_all', write):
            try:
                target._plain(window, table, None)
            finally:
                self.assertTrue(stream.closed)
        self.assertEqual(written, size)
        self.assertEqual(table, b''.join(hashlib.sha256(expected[i:i + B]).digest() for i in range(0, size, B)))

    def test_block_boundaries_and_multichunk(self):
        rng = random.Random(9)
        for size in (B - 1, B, B + 1, 3 * system.MIB + 17):
            plain = rng.randbytes(size)
            for kind in ('deflate', 'raw'):
                with self.subTest(size=size, kind=kind):
                    self.exercise(plain, kind)

    def test_bounded_inflate(self):
        plain = bytes(32 * system.MIB)
        tracemalloc.start()
        try:
            self.exercise(plain)
            self.assertLess(tracemalloc.get_traced_memory()[1], 12 * system.MIB)
        finally:
            tracemalloc.stop()

    def test_invalid_deflate(self):
        with self.assertRaisesRegex(system.apple.Invalid, 'cut off'):
            self.exercise(PLAIN, truncate=True)
        with self.assertRaisesRegex(Refused, 'larger than expected'):
            self.exercise(bytes(2 * system.MIB + B + 1), excess=1)


class PartitionBinding(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.entries = []
        self.parts = {}
        for number, name in enumerate(('metadata', 'userdata', 'macos', 'boot_a', 'boot_b'), 1):
            parent = {'boot_a': 'sdb', 'boot_b': 'sdc'}.get(name, 'sda')
            self.parts[name] = SimpleNamespace(number=number, first=number * 100, bytes=8192)
            self.add_node(parent, name)
        self.add_node('sdz', 'macos')
        self.tablet = setup.Tablet.__new__(setup.Tablet)
        self.tablet.storage = SimpleNamespace(table=self.table('/dev/sda'), tail=['userdata', 'macos'])
        self.tablet.boot_disks = {'boot_a': '/dev/sdb', 'boot_b': '/dev/sdc'}
        # Supply resolved sysfs paths without needing Windows symlink privileges.
        self.enterContext(patch.object(Path, 'iterdir', return_value=self.entries))

    def table(self, path):
        return SimpleNamespace(path=path, part=self.parts.get)

    def add_node(self, parent, name):
        part = self.parts[name]
        entry = self.root / parent / f'{parent}{part.number}'
        entry.mkdir(parents=True)
        (entry / 'uevent').write_text(f'PARTNAME={name}\nDEVNAME={entry.name}\n')
        for key, value in [('partition', part.number), ('start', part.first * 8), ('size', part.bytes // 512)]:
            (entry / key).write_text(str(value))
        self.entries.append(entry)

    def test_duplicate_and_missing_parent(self):
        found = disk.nodes()
        self.assertEqual(len(found['macos']), 2)
        self.assertEqual(disk.storage_disk(found), '/dev/sda')
        self.assertEqual(self.tablet.macos_device, '/dev/sda3')
        self.add_node('sdz', 'metadata')
        with self.assertRaises(Refused):
            disk.storage_disk(disk.nodes())
        self.entries.remove(self.root / 'sda/sda3')
        with patch.object(setup.time, 'sleep'), self.assertRaises(Refused):
            self.tablet.storage_nodes()

    def test_stale_layout_before_wipe(self):
        self.tablet.storage_nodes()
        for name, field in [('userdata', 'bytes'), ('macos', 'first'), ('metadata', 'number')]:
            with self.subTest(name=name), patch.object(self.parts[name], field, 999), self.assertRaises(Refused):
                self.tablet.storage_nodes()

    def test_repartition_refuses_before_first_wipe(self):
        tablet = self.tablet
        tablet.disk, tablet.changed = '/dev/sda', set()
        tablet.storage.shared = Mock()
        tablet.storage.apply = Mock()
        tablet.storage.userdata = self.parts['userdata']
        tablet.open_storage = Mock(side_effect=lambda: setattr(self.parts['macos'], 'first', 512))
        installer = setup.Installer(Mock(), tablet, None)
        installer.number = Mock(return_value=42)
        with patch.object(setup, 'Work'), patch.object(setup, 'writable'), patch.object(setup, 'wipe') as wipe:
            with self.assertRaisesRegex(Refused, 'GPT entry for macos'):
                installer.do_install(128)
            tablet.storage.apply.assert_called_once()
            wipe.assert_not_called()

    def test_boot_luns(self):
        with patch.object(disk, 'Table', side_effect=self.table):
            for slot, node in [('boot_a', '/dev/sdb4'), ('boot_b', '/dev/sdc5')]:
                self.tablet.slot = slot
                self.assertEqual(self.tablet.boot_node(), (node, node[:-1]))
            (self.root / 'sdc/sdc5/start').write_text('1')
            with self.assertRaises(Refused):
                self.tablet.boot_node()


class OnlineInstaller(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = folder / 'new-unique'
        self.root.mkdir()
        self.image = folder / 'installer.img'
        self.image.write_bytes(b'image')
        archive = runpy.run_path(str(Path(__file__).with_name('build-installer.py')))['archive']
        self.first = archive({'one': (0o100644, b'a')})
        self.second = archive({'two': (0o100644, b'xyz')})

    def test_archive_boundaries(self):
        for data in (b'', self.first[:109], self.first[:112], self.first[:116], self.first[:117],
                     self.first[:120], self.first[:-1], self.first + self.second[:-1], self.first + b'x'):
            with self.subTest(length=len(data)), self.assertRaises(Refused):
                setup.unpack(io.BytesIO(data), self.root)
        setup.unpack(io.BytesIO(self.first + self.second), self.root)
        self.assertEqual((self.root / 'one').read_bytes(), b'a')
        self.assertEqual((self.root / 'two').read_bytes(), b'xyz')

    def switch(self, *, status=0, failure=None, busy=False, wrong=None):
        self.events = []
        ui = Mock()
        program = ui.program

        def wait(timeout=None):
            self.events.append(('wait', timeout))
            if timeout and failure is None:
                raise subprocess.TimeoutExpired('ui', timeout)

        def command(args, check):
            self.events.append((args[0], args[-1].name))
            if self.events[-1] == ('mount', failure):
                raise OSError('mount')

        program.wait.side_effect = wait
        program.kill.side_effect = lambda: self.events.append('kill')
        with patch.object(tempfile, 'mkdtemp', return_value=str(self.root)) as create, \
                patch.object(start_image, 'boot_parts', return_value=(None, None, b'compressed')), \
                patch.object(subprocess, 'Popen') as popen, patch.object(subprocess, 'run', command), \
                patch.object(setup, 'mounts_below', return_value=busy):
            plain = popen.return_value.__enter__.return_value
            plain.stdout = io.BytesIO(self.first + self.second)
            plain.wait.return_value = status
            if failure == 'exec':
                real_open = os.open
                def open_root(path, *args, **kwargs):
                    return 77 if path == '/' else real_open(path, *args, **kwargs)
                self.enterContext(patch.object(os, 'open', open_root))
                real_close = os.close
                self.enterContext(patch.object(os, 'close', lambda fd: None if fd == 77 else real_close(fd)))
                chroot = self.enterContext(patch.object(os, 'chroot', create=True))
                self.enterContext(patch.object(os, 'chdir'))
                restore = self.enterContext(patch.object(os, 'fchdir', create=True))
                self.enterContext(patch.object(os, 'execve', side_effect=OSError('exec')))
            with self.assertRaises(Refused if status or wrong else OSError if failure else subprocess.TimeoutExpired):
                tablet = SimpleNamespace(present=SimpleNamespace(about={'version': '0.4.1'}), model=Mock())
                tablet.model.lacks.return_value = 'wrong memory' if wrong == 'device' else ''
                installer = setup.Installer(ui, tablet, None, previews=True)
                installer.version = '0.4.2-pre.1'
                version = '0.4.2-pre.2' if wrong == 'version' else installer.version
                with patch.object(bootimage, 'Pack', return_value=SimpleNamespace(version=version, models={})):
                    installer.run(self.image)
            if failure == 'exec':
                restore.assert_called_once_with(77)
                self.assertEqual([c.args[0] for c in chroot.call_args_list], [self.root, '.'])
            create.assert_called_once_with(dir='/run', prefix='new-')
            self.assertEqual(self.root.exists(), busy)

    def test_wrong_version_before_mount(self):
        self.switch(wrong='version')
        self.assertEqual(self.events, [])

    def test_wrong_device_before_mount(self):
        self.switch(wrong='device')
        self.assertEqual(self.events, [])

    def test_zstd_failure_before_mount(self):
        self.switch(status=1)
        self.assertEqual(self.events, [])

    def test_partial_mount_failure(self):
        self.switch(failure='dev')
        self.assertEqual(self.events, [('mount', 'proc'), ('mount', 'sys'), ('mount', 'dev'),
                                       ('umount', 'sys'), ('umount', 'proc')])

    def test_ui_timeout(self):
        self.switch()
        self.assertEqual(self.events[4:], [('wait', 5), 'kill', ('wait', None), ('umount', 'run'),
                                           ('umount', 'dev'), ('umount', 'sys'), ('umount', 'proc')])

    def test_exec_failure(self):
        self.switch(failure='exec')
        self.assertEqual(self.events[4:], [('wait', 5), ('umount', 'run'), ('umount', 'dev'),
                                           ('umount', 'sys'), ('umount', 'proc')])

    def test_remaining_mount_prevents_removal(self):
        self.switch(busy=True)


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
        elif sys.platform == 'darwin':
            # The test uses a regular file. Darwin has neither Linux's
            # BLKFLSBUF nor posix_fadvise. Keep fsync and real readback.
            import fcntl

            def no_cache(fd, request):
                self.assertEqual(request, system.BLKFLSBUF)
                return fcntl.fcntl(fd, fcntl.F_NOCACHE, 1)

            self.enterContext(patch.object(system, 'fcntl', SimpleNamespace(ioctl=no_cache)))
        self.enterContext(patch.object(system, 'RESERVE', system.MIB))
        self.path = folder / 'macos'
        with self.path.open('wb') as file:
            file.truncate(9 * system.MIB)
        self.start = self.path.stat().st_size - system.RESERVE - 4 * B
        self.boot = folder / 'boot'
        self.boot.write_bytes(b'original boot')
        self.present = SimpleNamespace(android=b'android', macos=b'old', volume=Mock(return_value=(BLOB, 42)))
        self.tablet = SimpleNamespace(present=self.present, model=SimpleNamespace(storage=512),
                                      storage=Mock(macos=SimpleNamespace(bytes=self.path.stat().st_size), room=463),
                                      macos_device=self.path, mounted_macos=lambda: False, macos_in_userdata=lambda: False,
                                      boot_node=lambda: (self.boot, None), storage_nodes=lambda: dict(userdata='userdata', metadata='metadata'),
                                      slot='boot_a', changed=set(), words={}, disk='disk', open_storage=Mock())
        pack = SimpleNamespace(system=PACK, manifest=lambda: MANIFEST, seeds=folder)
        self.i = setup.Installer(Mock(), self.tablet, pack)
        self.i.ui.ask.return_value = dict(value=128)
        self.i.fitting = Mock()
        self.i.settings = setup.seedcfg.settings
        self.enterContext(patch.object(setup.seedcfg, 'apply', side_effect=lambda blob, identity, settings: (blob, identity)))
        self.i.ready = self.i.network = self.i.message = Mock()
        self.i.boot_image = Mock(return_value=b'new boot')
        self.enterContext(patch.object(bootimage, 'BOOT_BYTES', 64))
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
        self.i.do_install.assert_called_once_with(128, setup.seedcfg.settings())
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
        self.i.do_install.assert_called_once_with(None, setup.seedcfg.settings())
        self.new_store.assert_called_once()
        setup.wipe.assert_not_called()

    def test_single_system_configured_seed(self):
        # After GPT reread, a stale userdata node may still name the old range.
        self.tablet.storage.userdata = None
        self.present.macos = None
        custom = seed.pack(SIZE, {0: b'Z' * B})
        identity = seed.identity(SIZE, {0: b'Z' * B})
        with patch.object(setup.seedcfg, 'apply', return_value=(custom, identity)):
            self.i.do_install(0, dict(region='en_US', user='tester', password='x'))
        setup.wipe.assert_called_once_with('metadata')
        self.assertEqual(self.i.boot_image.call_args.args[0], custom)
        with self.open() as target:
            self.assertTrue(target.has_store(SIZE, identity))

    def test_confirmed_reinstall(self):
        self.interrupt_install()
        self.i.go_on()
        self.i.do_install.assert_called_once_with(None, setup.seedcfg.settings())
        self.new_store.assert_called_once()
        setup.wipe.assert_not_called()

    def test_late_kernelcache_failure(self):
        with self.open() as target:
            target.new_store(SIZE, 'ab' * 32)
            before = target.store_header(SIZE)
        self.new_store.reset_mock()
        self.readback_fixture()
        self.damage = None
        self.i.ui.choose.reset_mock()
        self.i.boot_image.side_effect = [ConnectionResetError('kernelcache'), b'new boot']
        with self.assertRaisesRegex(ConnectionResetError, 'kernelcache'):
            self.i.go_on()
        self.assertEqual(self.events, ['check', 'verified'])
        self.new_store.assert_not_called()
        self.i.write_boot.assert_not_called()
        with self.open() as target:
            self.assertEqual(target.store_header(SIZE), before)
            self.assertEqual(target._state()['erase']['header'], before.hex())
        self.requests.clear()
        self.i.go_on()
        self.assertEqual(self.requests, [])
        self.assertEqual(self.events, ['check', 'verified', 'check', 'verified', 'finish'])
        self.i.ui.choose.assert_not_called()
        setup.wipe.assert_not_called()
        self.new_store.assert_called_once()
        self.i.write_boot.assert_called_once()
        with self.open() as target:
            self.assertTrue(target.has_store(SIZE, IDENTITY))
            self.assertTrue(target.is_there())
            self.assertEqual(target._state(), {})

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

    def final_break(self, mode, point):
        before = self.store()
        if mode == 'install':
            # A configured seed must not be confused with the pre-install header.
            custom = seed.pack(SIZE, {0: b'Z' * B})
            identity = seed.identity(SIZE, {0: b'Z' * B})
            self.enterContext(patch.object(setup.seedcfg, 'apply', return_value=(custom, identity)))
        del self.i.write_boot
        action = self.i.do_update if mode == 'update' else lambda: self.i.do_install(128)
        original = getattr(FileSystem, point, None)

        def interrupt(target, *args):
            original(target, *args)
            raise InterruptedError(point)

        def write(node, image):
            if point == 'rollback':
                raise InterruptedError(point)
            node.write_bytes(image.ljust(bootimage.BOOT_BYTES, b'\0'))
            if mode == 'install':
                self.present.volume.return_value = custom, 42

        with patch.object(bootimage, 'write', side_effect=write) as writes, \
                patch.object(disk, 'mark_successful') as mark:
            if point == 'mark':
                mark.side_effect = [InterruptedError(point), True]
            with self.assertRaisesRegex(InterruptedError, point):
                if original:
                    with patch.object(FileSystem, point, interrupt):
                        action()
                else:
                    action()
            with self.open() as target:
                state = target._state()
                self.assertEqual((state['mode'], state['phase']), (mode, 'boot_pending'))
                self.assertEqual(target.is_there(), point != 'new_store')
            self.tablet.mounted_macos = lambda: True
            self.assertEqual(self.i.unfinished(), 1)
            self.tablet.changed.clear()
            setup.remember_changes(self.tablet, self.tablet.changed)
            self.assertIn('boot', self.tablet.changed)
            point_before = point
            point = 'retry'
            self.i.go_on()
            self.assertEqual(writes.call_count, 2 if point_before == 'rollback' else 1)
            self.assertEqual(mark.call_count, 2 if point_before == 'mark' else 1)
            self.assertEqual(self.i.boot_image.call_count, 1 if point_before == 'mark' else 2)
        with self.open() as target:
            self.assertEqual(target._state(), {})
            self.assertTrue(target.is_there())
        if mode == 'update':
            self.new_store.assert_not_called()
            self.assertEqual(self.store(), before)
        else:
            self.new_store.assert_called_once()

    def test_install_after_store(self):
        self.final_break('install', 'new_store')

    def test_install_after_manifest(self):
        self.final_break('install', 'finish')

    def test_install_after_rollback(self):
        self.final_break('install', 'rollback')

    def test_install_after_mark_failure(self):
        self.final_break('install', 'mark')

    def test_update_after_manifest(self):
        self.final_break('update', 'finish')

    def test_update_after_rollback(self):
        self.final_break('update', 'rollback')

    def test_update_after_mark_failure(self):
        self.final_break('update', 'mark')

    def test_install_retry_with_new_salted_seed(self):
        self.i.write_boot.side_effect = [InterruptedError, None]
        with self.assertRaises(InterruptedError):
            self.i.do_install(128)
        custom = seed.pack(SIZE, {0: b'Z' * B})
        identity = seed.identity(SIZE, {0: b'Z' * B})
        with patch.object(setup.seedcfg, 'apply', return_value=(custom, identity)):
            self.i.go_on()
        with self.open() as target:
            self.assertTrue(target.has_store(SIZE, identity))
            self.assertTrue(target.empty_store(SIZE))
            self.assertEqual(target._state(), {})

    def test_pending_rejects_foreign_boot_and_nonempty_store(self):
        self.i.write_boot.side_effect = InterruptedError
        with self.assertRaises(InterruptedError):
            self.i.do_install(128)
        self.i.write_boot.reset_mock()
        self.i.do_install.reset_mock()
        self.new_store.reset_mock()
        setup.wipe.reset_mock()
        self.boot.write_bytes(b'foreign')
        self.refuse()
        self.boot.write_bytes(b'original boot')
        with self.open() as target:
            system.write_all(target.fd, b'X', self.start + B)
        self.refuse()

    def test_update_notice_and_reinstall(self):
        with patch.object(Archive, 'interrupt', True), self.assertRaises(InterruptedError):
            self.i.do_update()
        self.assertEqual(self.tablet.changed, {'system'})
        self.tablet.changed.clear()
        setup.remember_changes(self.tablet, self.tablet.changed)
        notice = setup.change_notice(self.tablet.changed)
        self.assertIn('更新', notice)
        self.assertNotIn('什么都没有改', notice)
        self.assertNotIn('安卓', notice)
        with self.open() as target:
            self.assertEqual(target.manifest(), bytes(B))
        self.present.macos = None
        self.i.ui.choose.side_effect = setup.Back
        with self.assertRaises(setup.Back):
            self.i.install()
        self.assertIn('安卓和现在这个 macOS 里的全部数据', self.i.ui.choose.call_args.args[1])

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

    def test_archive_download_progress(self):
        # Complete a raw window first. The archive header consumes one byte
        # while the remote has already prefetched the whole requested range.
        data = PLAIN + b'H' + PLAIN
        raw = dict(SECOND, source=dict(kind='raw', start=0, size=SIZE))
        archive = dict(WINDOW, source=dict(kind='archive', start=SIZE, size=SIZE + 1))
        self.i.pack.system = dict(PACK, windows=[raw, archive])

        class WithHeader(Archive):
            def __init__(self, stream, size):
                super().__init__(stream, size)
                stream.read(1)
                stream.at = 1

            def go_on(self, state, stream):
                self.done, self.stream = state['at'] - 1, stream

            def clusters(self, put):
                for _ in super().clusters(put):
                    self.state['at'] += 1
                    yield

        def download(start, size, progress):
            progress(size - 1)
            progress(1)
            return io.BytesIO(data[start:start + size])

        def write(expected, interrupt=False):
            events = []
            with self.open() as target:
                target.stream, target.archive = download, WithHeader
                target.report = lambda *event: events.append(event)
                with patch.object(WithHeader, 'interrupt', interrupt):
                    if interrupt:
                        with self.assertRaises(InterruptedError):
                            target.write()
                    else:
                        target.write()
                        self.assertEqual(target.fetched, len(data))
                self.assertEqual(events, [('download', n, len(data)) for n in expected])
                if not interrupt:
                    target.check()

        fresh = [SIZE - 1, SIZE, len(data) - 1, len(data)]
        write(fresh)
        self.record(windows=[])
        write(fresh, interrupt=True)
        write([SIZE + 1 + B, len(data) - 1, len(data)])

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
            self.assertEqual(system.read_all(target.fd, SIZE, WINDOW['offset']), PLAIN)
            self.assertEqual(system.read_all(target.fd, len(TABLE), WINDOW['table']['offset']), TABLE)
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
