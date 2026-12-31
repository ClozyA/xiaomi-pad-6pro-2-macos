# SPDX-License-Identifier: BSD-2-Clause-Patent
"""The partition "macos": Apple's system images behind the manifest the kernel reads, the tables of their blocks, and the empty store of the
user's data. How it is laid out: docs/concepts/userdata.md of UniXNU, drivers/ShengUfs/RootLayout.h, drivers/RamBlock/PersistOverlay.h.

The manifest in the first block is written last, so a partition that is not finished does not start. How far it came is kept behind it
(at STATE), and an installation that stopped goes on from there."""
import fcntl
import hashlib
import json
import os
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor

import apple
from disk import BLKFLSBUF, GIB, MIB, Refused, need

BLOCK = 4096
INFLATE_LIMIT = 2 * MIB
STATE = 64 * 1024       # inside the unused rest of the first MiB
GUARD = 1024            # blocks the kernel keeps between the system and the store
RESERVE = 1024 * MIB    # log-reserve


def write_all(fd, data, at):
    view = memoryview(data)
    while view:
        done = os.pwrite(fd, view, at)
        need(done > 0, 'partition write made no progress')
        view, at = view[done:], at + done


def read_all(fd, count, at):
    if count <= 0:
        return b''
    first = os.pread(fd, count, at)
    if len(first) == count:
        return first
    need(first, 'the partition ends too early')
    out = bytearray(first)
    while len(out) < count:
        data = os.pread(fd, count - len(out), at + len(out))
        need(data, 'the partition ends too early')
        out += data
    return bytes(out)


class ReadbackError(Refused):
    """A checksum mismatch whose recovery checkpoint has been saved."""


class System:
    """PACK: what the installer knows of the system: windows with name, offset, size, table (its offset, size and SHA-256) and source."""

    def __init__(self, device, pack, report=None, stream=None, archive=apple.Archive, readonly=False):
        self.pack, self.report = pack, report or (lambda name, done, total: None)
        self.fd = os.open(device, os.O_RDONLY if readonly else os.O_RDWR)
        try:
            self.bytes = os.lseek(self.fd, 0, os.SEEK_END)
            need(self.bytes >= pack['image_bytes'] + GUARD * BLOCK + RESERVE, 'the partition for macOS is too small')
        except Exception:
            os.close(self.fd)
            raise
        self.stream, self.archive = stream or self._remote, archive

    def close(self):
        os.close(self.fd)

    def _remote(self, start, size, progress):
        return apple.Remote(self.pack['url'], start, size, progress=progress)

    # What is on the partition.

    def manifest(self):
        return read_all(self.fd, BLOCK, 0)

    def is_there(self):
        """Whether the partition already holds exactly this system."""
        return hashlib.sha256(self.manifest()).hexdigest() == self.pack['manifest_sha256']

    def _state(self):
        raw = read_all(self.fd, BLOCK, STATE)
        state = self.decode_state(raw)
        return state if state.get('system') == self.pack['manifest_sha256'] else {}

    @staticmethod
    def decode_state(raw):
        if len(raw) != BLOCK:
            return {}
        size, crc = struct.unpack_from('<II', raw)
        if size > BLOCK - 8 or zlib.crc32(raw[8:8 + size]) != crc or not size:
            return {}
        try:
            state = json.loads(raw[8:8 + size])
        except ValueError:
            return {}
        return state if isinstance(state, dict) else {}

    def _keep(self, **state):
        raw = json.dumps(dict(state, system=self.pack['manifest_sha256'])).encode()
        need(len(raw) <= BLOCK - 8, 'the recovery record is too large')
        os.fsync(self.fd)
        write_all(self.fd, (struct.pack('<II', len(raw), zlib.crc32(raw)) + raw).ljust(BLOCK, b'\0'), STATE)
        os.fsync(self.fd)

    # Writing.

    def _clear_manifest(self):
        write_all(self.fd, bytes(BLOCK), 0)
        os.fsync(self.fd)

    def write(self):
        """Everything but the manifest."""
        windows = self.pack['windows']
        total = sum(w['source']['size'] for w in windows)
        state = self._state()
        done_windows, self.fetched = state.get('windows', []), 0
        # Keep recovery intent. A new checkpoint supersedes the old failure and archive position.
        checkpoint = state.copy()
        checkpoint.pop('window', None)
        checkpoint.pop('failure', None)
        checkpoint['windows'] = done_windows
        self._clear_manifest()
        for window in windows:
            source = window['source']
            if window['name'] in done_windows:
                self.fetched += source['size']
                continue
            begun = state.get('window') if (state.get('window') or {}).get('name') == window['name'] else None

            def progress(count):
                self.fetched += count
                self.report('download', min(self.fetched, total), total)
            table = bytearray(window['table']['size'])
            if source['kind'] in ('raw', 'deflate'):
                self._plain(window, table, progress)
            else:
                self._archive(window, table, begun, checkpoint, progress)
            need(hashlib.sha256(table).hexdigest() == window['table']['sha256'], f'the system image {window["name"]} is not the expected one')
            write_all(self.fd, table, window['table']['offset'])
            done_windows.append(window['name'])
            self._keep(**checkpoint)

    def _put(self, window, table):
        def put(offset, plain):
            need(offset % BLOCK == 0 and offset + len(plain) <= window['size'], 'the system image is larger than expected')
            write_all(self.fd, plain, window['offset'] + offset)
            view = memoryview(plain)
            table[offset // BLOCK * 32:-(-(offset + len(plain)) // BLOCK) * 32] = b''.join(
                hashlib.sha256(view[at:at + BLOCK]).digest() for at in range(0, len(plain), BLOCK))
        return put

    def _plain(self, window, table, progress):
        source, put, at, rest = window['source'], self._put(window, table), 0, bytearray()
        unpack = zlib.decompressobj(-15) if source['kind'] == 'deflate' else None

        def emit(data):
            nonlocal at
            need(at + len(rest) + len(data) <= window['size'], 'the system image is larger than expected')
            with memoryview(data) as view:
                take = 0
                if rest:
                    take = min(BLOCK - len(rest), len(view))
                    rest.extend(view[:take])
                    if len(rest) < BLOCK:
                        return
                    with memoryview(rest) as block:
                        put(at, block)
                    rest.clear()
                    at += BLOCK
                whole = (len(view) - take) // BLOCK * BLOCK
                if whole:
                    put(at, view[take:take + whole])
                    at += whole
                rest.extend(view[take + whole:])

        stream = self.stream(source['start'], source['size'], progress)
        try:
            while data := stream.read(MIB):
                if unpack is None:
                    emit(data)
                    continue
                while not unpack.eof:
                    plain = unpack.decompress(data, INFLATE_LIMIT)
                    emit(plain)
                    data = unpack.unconsumed_tail
                    # A full buffer can leave pending output even with no input left.
                    if not data and len(plain) < INFLATE_LIMIT:
                        break
            if unpack is not None and not unpack.eof:
                raise apple.Invalid('a deflate system image is cut off')
            if rest:
                put(at, rest)
        except zlib.error as error:
            raise apple.Invalid('a system image is damaged') from error
        finally:
            stream.close()
        need(at + len(rest) == window['size'], 'a system image has the wrong size')

    def _archive(self, window, table, begun, checkpoint, progress):
        source, put = window['source'], self._put(window, table)
        # The temporary stream may prefetch far beyond the header, even after close().
        if begun:
            need(0 <= begun['at'] <= source['size'], 'invalid archive checkpoint')
            stream = self.stream(source['start'], min(source['size'], MIB), lambda count: None)
        else:
            stream = self.stream(source['start'], source['size'], progress)
        try:
            archive = self.archive(stream, source['size'])
            need(archive.size == window['size'], 'a system image has the wrong size')
            if begun:
                stream.close()
                progress(begun['at'])
                table[:] = read_all(self.fd, len(table), window['table']['offset'])
                stream = self.stream(source['start'] + begun['at'], source['size'] - begun['at'], progress)
                archive.go_on(begun, stream)
            kept = archive.done // BLOCK * 32
            for _ in archive.clusters(put):
                upto = -(-archive.done // BLOCK) * 32
                write_all(self.fd, table[kept:upto], window['table']['offset'] + kept)
                kept = upto
                self._keep(**checkpoint, window=dict(archive.state, name=window['name']))
        finally:
            stream.close()

    def _invalidate(self, name, position):
        # An existing manifest must stop being bootable even if saving STATE fails.
        self._clear_manifest()
        state = self._state()
        state['windows'] = [item for item in state.get('windows', []) if item != name]
        if (state.get('window') or {}).get('name') == name:
            del state['window']
        state['failure'] = dict(name=name, position=position)
        self._keep(**state)
        raise ReadbackError(f'{name} did not read back at {position}')

    def check(self):
        """Read everything back from the storage and compare it with the tables, whose own checksums are known."""
        os.fsync(self.fd)
        try:
            fcntl.ioctl(self.fd, BLKFLSBUF)
        except OSError:
            os.posix_fadvise(self.fd, 0, 0, os.POSIX_FADV_DONTNEED)   # a file, in a test
        windows, piece = self.pack['windows'], 8 * MIB
        total, done = sum(w['size'] for w in windows), 0
        with ThreadPoolExecutor(6) as pool:
            for window in windows:
                table = read_all(self.fd, window['table']['size'], window['table']['offset'])
                if hashlib.sha256(table).hexdigest() != window['table']['sha256']:
                    self._invalidate(window['name'], 'table')

                def compare(at):
                    data = memoryview(read_all(self.fd, min(piece, window['size'] - at), window['offset'] + at))
                    hashes = b''.join(hashlib.sha256(data[i:i + BLOCK]).digest() for i in range(0, len(data), BLOCK))
                    expected = table[at // BLOCK * 32:at // BLOCK * 32 + len(hashes)]
                    if hashes != expected:
                        for i in range(0, len(hashes), 32):
                            if hashes[i:i + 32] != expected[i:i + 32]:
                                return 0, at + i // 32 * BLOCK
                    return len(data), None
                for count, mismatch in pool.map(compare, range(0, window['size'], piece)):
                    if mismatch is not None:
                        self._invalidate(window['name'], mismatch)
                    done += count
                    self.report('check', done, total)

    def finish(self, manifest):
        need(hashlib.sha256(manifest).hexdigest() == self.pack['manifest_sha256'], 'the manifest is damaged')
        write_all(self.fd, manifest, 0)
        os.fsync(self.fd)

    def clear_state(self):
        write_all(self.fd, bytes(BLOCK), STATE)
        os.fsync(self.fd)

    # The store of the user's data at the end of the partition.

    def new_store(self, seed_bytes, identity):
        """An empty store that belongs to the seed with this identity."""
        pages = seed_bytes // BLOCK
        bitmap = -(-pages // (8 * BLOCK))
        first = self.bytes // BLOCK - RESERVE // BLOCK - (1 + bitmap + pages)
        need(first >= self.pack['image_bytes'] // BLOCK + GUARD, 'the seed is too large for this partition')
        at = first * BLOCK
        write_all(self.fd, bytes(BLOCK), at)
        os.fsync(self.fd)
        for start in range(0, bitmap, 1024):
            write_all(self.fd, bytes(min(1024, bitmap - start) * BLOCK), at + BLOCK * (1 + start))
        os.fsync(self.fd)
        header = struct.pack('<8sIIQ32sI', b'SHNGDATA', 1, 64, pages, bytes.fromhex(identity), 1)
        write_all(self.fd, (header + struct.pack('<I', zlib.crc32(header))).ljust(BLOCK, b'\0'), at)
        os.fsync(self.fd)

    def store_offset(self, seed_bytes):
        pages = seed_bytes // BLOCK
        first = self.bytes // BLOCK - RESERVE // BLOCK - (1 - (-pages // (8 * BLOCK)) + pages)
        need(seed_bytes > 0 and not seed_bytes % BLOCK and first >= self.pack['image_bytes'] // BLOCK + GUARD,
             'the data store does not fit behind this system')
        return first * BLOCK

    def store_header(self, seed_bytes):
        return read_all(self.fd, 64, self.store_offset(seed_bytes))

    def empty_store(self, seed_bytes):
        bitmap = -(-(seed_bytes // BLOCK) // (8 * BLOCK))
        return not any(read_all(self.fd, bitmap * BLOCK, self.store_offset(seed_bytes) + BLOCK))

    def has_store(self, seed_bytes, identity):
        block = self.store_header(seed_bytes)
        return block[:8] == b'SHNGDATA' and zlib.crc32(block[:60]) == struct.unpack_from('<I', block, 60)[0] and \
            struct.unpack_from('<Q', block, 16)[0] == seed_bytes // BLOCK and block[24:56].hex() == identity


def largest_seed(partition_bytes, image_bytes):
    """The most GiB a data disk can have on a partition of this size."""
    blocks = partition_bytes // BLOCK - image_bytes // BLOCK - GUARD - RESERVE // BLOCK
    gib = blocks * BLOCK // GIB
    while gib > 0 and (1 - (-gib * GIB // BLOCK // (8 * BLOCK)) + gib * GIB // BLOCK) > blocks:
        gib -= 1
    return gib
