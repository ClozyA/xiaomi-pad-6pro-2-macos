#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""The boot image with the start menu: the start stage, macOS, Android's own kernel and the installer in one boot partition.

  start_image.py make OUTPUT --stage start.bin --macos boot.img [--android boot.img] [--installer installer.img] [--about about.json]
  start_image.py show IMAGE
  start_image.py android IMAGE OUTPUT    Android's boot image as it was before

The installer on the tablet uses the same file: read() takes an image apart, make() puts one together. Nothing but Python's own library,
and liblz4 where Android's kernel is packed with it."""
import argparse
import ctypes
import gzip
import json
import struct
import zlib
from pathlib import Path

PARTITION = 201326592          # boot_a and boot_b
MIB2 = 1 << 21
MAGIC = b'LQSTART1'
TABLE = struct.Struct('<8sQ' + 'QQ' * 3 + 'Q' + 'QQ' * 4 + '1024s')   # firmware/StartStage/StartTable.h, at 0x40 of the kernel
PARTS = ('macos', 'android', 'linux', 'linuxImage', 'initrd', 'dtb', 'keep', 'about')
ROOM = {'bootargs': 4096, 'liuqin,abl-bootargs': 4096, 'liuqin,abl-bootconfig': 16384}   # filled in by the stage
MEMORY_ROOM = 64 * 16


class Bad(Exception):
    pass


def up(value, to):
    return -(-value // to) * to


def boot_parts(image):
    """page 0, kernel, ramdisk, dtb and command line of an Android boot image."""
    if image[:8] != b'ANDROID!':
        raise Bad('not an Android boot image')
    version = struct.unpack_from('<I', image, 40)[0]
    if version >= 3:
        kernel, ramdisk = struct.unpack_from('<II', image, 8)
        page, line = 4096, image[44:44 + 1536]
        dtb = 0
    else:
        kernel, _, ramdisk, _, second, _, _, page = struct.unpack_from('<8I', image, 8)
        line = image[64:576].split(b'\0')[0] + image[608:1632]
        dtb = struct.unpack_from('<I', image, 1648)[0] if version == 2 else 0
        if second or page not in (2048, 4096, 8192, 16384):
            raise Bad('an Android boot image of a kind this does not know')
    at = page
    out = []
    for size in (kernel, ramdisk, dtb):
        out.append(bytes(image[at:at + size]))
        if len(out[-1]) != size:
            raise Bad('the Android boot image is cut off')
        at += up(size, page)
    return bytes(image[:page]), *out, line.split(b'\0')[0].decode()


def is_image(data):
    return data[56:60] == b'ARM\x64'


def gunzip(data):
    """The unpacked bytes and what follows them."""
    unpacker = zlib.decompressobj(31)
    try:
        raw = unpacker.decompress(data)
    except zlib.error as error:
        raise Bad(f'the kernel is damaged: {error}') from error
    if not unpacker.eof:
        raise Bad('the kernel is cut off')
    return raw, unpacker.unused_data


def tree_with_room(dtb):
    """The device tree with room for what the stage fills in."""
    magic, _, structure, strings, reserve, version, last, cpu, strings_size, structure_size = struct.unpack_from('>10I', dtb)
    if magic != 0xd00dfeed or version != 17:
        raise Bad('not a device tree')
    names = bytearray(dtb[strings:strings + strings_size])
    body, out, at, depth = dtb[structure:structure + structure_size], bytearray(), 0, 0
    node, done = None, set()

    def name_of(offset):
        return names[offset:names.index(0, offset)].decode()

    def put(name, value):
        key = name.encode() + b'\0'
        offset = names.find(b'\0' + key) + 1 or len(names)
        if offset == len(names):
            names.extend(key)
        out.extend(struct.pack('>III', 3, len(value), offset) + value + bytes(-len(value) % 4))

    while at < len(body):
        token = struct.unpack_from('>I', body, at)[0]
        start, at = at, at + 4
        if token == 1:
            end = body.index(0, at)
            name = body[at:end].decode()
            at = up(end + 1, 4)
            out += body[start:at]
            depth += 1
            if depth == 2:
                node = name.split('@')[0]
                if node == 'chosen':
                    done.add(node)
                    put('linux,initrd-start', bytes(8))
                    put('linux,initrd-end', bytes(8))
                    for wanted, room in ROOM.items():
                        put(wanted, bytes(room))
                elif node == 'memory' and node not in done:
                    done.add(node)
                    put('reg', bytes(MEMORY_ROOM))
            continue
        if token == 3:
            size, offset = struct.unpack_from('>II', body, at)
            at += 8 + up(size, 4)
            name = name_of(offset)
            if depth == 2 and (node == 'memory' and name == 'reg' or node == 'chosen' and (name in ROOM or name.startswith('linux,initrd'))):
                continue
        elif token == 2:
            if depth == 2:
                node = None
            depth -= 1
        out += body[start:at]
    if done != {'chosen', 'memory'}:
        raise Bad('the device tree has no /chosen or no /memory')
    reserved = dtb[reserve:structure] if reserve < structure else bytes(16)
    head = 40
    body_at = up(head + len(reserved), 8)
    names_at = body_at + len(out)
    total = up(names_at + len(names), 16)
    tree = struct.pack('>10I', magic, total, body_at, names_at, head, version, last, cpu, len(names), len(out)) + reserved
    tree += bytes(body_at - len(tree)) + out + names
    return tree + bytes(total - len(tree))


def tree_line(dtb):
    """The command line in a device tree."""
    structure, strings, size = (struct.unpack_from('>I', dtb, at)[0] for at in (8, 12, 36))
    name = dtb.find(b'\0bootargs\0', strings) + 1 - strings
    for at in range(structure, structure + size, 4):
        token, count, of = struct.unpack_from('>III', dtb, at)
        if token == 3 and of == name:
            return dtb[at + 12:at + 12 + count].split(b'\0')[0].decode()
    return ''


def macos_kernel(image):
    """The unpacked kernel of an image that starts macOS (BootShim, the firmware, its payload), the device tree behind it, page 0."""
    page, kernel, _, _, _ = boot_parts(image)
    raw, tail = gunzip(kernel) if kernel[:2] == b'\x1f\x8b' else (kernel, b'')
    if raw[0x40:0x48] == MAGIC:
        return read(image)['macos'], tail, page
    if not is_image(raw):
        raise Bad('this image does not start macOS')
    return raw, tail, page


def unlz4(data):
    """Linux's own "legacy" frame: blocks of 8 MiB, each behind its size."""
    lib, out, at = ctypes.CDLL('liblz4.so.1'), bytearray(), 4
    room = ctypes.create_string_buffer(8 << 20)
    while at + 4 <= len(data):
        size = struct.unpack_from('<I', data, at)[0]
        block = data[at + 4:at + 4 + size]
        got = lib.LZ4_decompress_safe(block, room, size, len(room)) if len(block) == size else -1
        if got < 0:
            raise Bad("Android's kernel is damaged")
        out += room.raw[:got]
        at += 4 + size
    return bytes(out)


def unpacked_kernel(kernel):
    if kernel[:2] == b'\x1f\x8b':
        return gunzip(kernel)[0]
    if kernel[:4] == b'\x02\x21\x4c\x18':
        return unlz4(kernel)
    if not is_image(kernel):
        raise Bad("Android's kernel is packed in a way this does not know")
    return kernel


def android_parts(image):
    """What make() needs of Android's boot image. The bootloader takes the header and the ramdisk from the image it starts, whatever is
    chosen later: this tablet has no init_boot, so the ramdisk Android starts with is the one in here, and the version of its security
    patches is in the header. `keep` is the rest, with zeros for the kernel and the ramdisk where those are in the new image anyway."""
    return android_from_parts(image, boot_parts(image))


def android_from_parts(image, boot, raw=None):
    """Reuse the same kernel object for which unpacked_kernel returned raw."""
    page, kernel, ramdisk, *_ = boot
    if struct.unpack_from('<I', page, 40)[0] < 3:
        raise Bad("Android's boot image is of an older kind than this tablet has")
    if raw is None:
        raw = unpacked_kernel(kernel)
    blank = bytearray(image)
    if raw is kernel:
        blank[len(page):len(page) + len(kernel)] = bytes(len(kernel))
    at = len(page) + up(len(kernel), len(page))
    blank[at:at + len(ramdisk)] = bytes(len(ramdisk))
    return {'android': raw, 'ramdisk': ramdisk, 'page': page, 'keep': gzip.compress(bytes(blank), 6, mtime=0)}


def make(stage, macos, android=None, installer=None, about=None, level=6):
    """The boot image. MACOS and ANDROID are boot images; INSTALLER is one too, or the parts read() gave for it. MACOS may also be what
    macos_kernel() gives."""
    raw, tail, page = macos if isinstance(macos, tuple) else macos_kernel(macos)
    if stage[56:60] != b'ARM\x64' or len(stage) % 4096:
        raise Bad('not a start stage')
    body = bytearray(stage)
    table = {}

    def add(name, data, align=4096):
        body.extend(bytes(-len(body) % align))
        table[name] = (len(body), len(data))
        body.extend(data)

    add('macos', raw)
    line, unpacked = '', 0
    if isinstance(installer, dict):
        for name in ('linux', 'initrd', 'dtb'):
            add(name, installer[name])
        line, unpacked = installer['cmdline'], installer['linuxImage']
    elif installer:
        _, kernel, ramdisk, dtb, line = boot_parts(installer)
        image = gunzip(kernel)[0] if kernel[:2] == b'\x1f\x8b' else kernel
        if not is_image(image) or not ramdisk or not dtb:
            raise Bad('not an installer image')
        line = line or tree_line(dtb)   # installer.img has its line there
        unpacked = len(image)
        add('linux', gzip.compress(image, 9, mtime=0))
        add('initrd', ramdisk)
        add('dtb', tree_with_room(dtb))
    if len(line.encode()) > 1000:
        raise Bad("the installer's command line is too long")
    kernel, ramdisk = None, b''
    if android:
        parts = android if isinstance(android, dict) else android_parts(android)
        kernel, ramdisk, page = parts['android'], parts['ramdisk'], parts['page']
        add('keep', parts['keep'])
    if about:
        add('about', json.dumps(about, sort_keys=True).encode())
    whole = up(len(body), 4096)
    if kernel:   # last, for the memory it uses behind its own end, and room to move up to a 2 MiB boundary
        add('android', kernel, MIB2)
        needs = max(struct.unpack_from('<Q', kernel, 16)[0], len(kernel))
        table['android'] = (table['android'][0], up(needs, 4096))
        whole = sum(table['android']) + MIB2
    body.extend(bytes(-len(body) % 4096))
    values = []
    for name in PARTS:
        values += [unpacked] if name == 'linuxImage' else table.get(name, (0, 0))
    struct.pack_into('<Q', body, 16, whole)
    TABLE.pack_into(body, 0x40, MAGIC, whole, *values, line.encode())
    packed = gzip.compress(bytes(body), level, mtime=0) + tail
    first = bytearray(page)
    struct.pack_into('<II', first, 8, len(packed), len(ramdisk))
    if struct.unpack_from('<I', first, 40)[0] >= 4:
        struct.pack_into('<I', first, 1580, 0)   # Android's signature covers another kernel
    out = b''.join(part + bytes(-len(part) % 4096) for part in (bytes(first), packed, ramdisk))
    if len(out) > PARTITION:
        raise Bad(f'{len(out)} bytes do not fit the boot partition ({PARTITION})')
    check = read(out)
    if check['macos'] != raw or check.get('android', b'') != (kernel or b''):
        raise Bad('the image does not read back as it was put together')
    return out


def read(image):
    """The parts of an image make() wrote, or None."""
    try:
        boot = boot_parts(image)
        raw = gunzip(boot[1])[0]
    except Bad:
        return None
    return menu_parts(boot, raw)


def menu_parts(boot, raw):
    """Only a gzip kernel can be a start image written by make()."""
    page, kernel, ramdisk, *_ = boot
    if kernel[:2] != b'\x1f\x8b' or raw[0x40:0x48] != MAGIC:
        return None
    values = list(TABLE.unpack_from(raw, 0x40))
    line, values = values[-1], values[2:-1]
    out = {'cmdline': line.split(b'\0')[0].decode(), 'stage': raw[:values[0]]}
    for name in PARTS:
        if name == 'linuxImage':
            out[name] = values.pop(0)
            continue
        at, size = values.pop(0), values.pop(0)
        if size:
            out[name] = raw[at:at + size]
    if 'keep' in out:   # the table counts the memory Android's kernel uses; its own bytes are the ones it was given with
        kept = boot_parts(gzip.decompress(out['keep']))[1]
        out['android'] = out['android'][:len(kept) if not any(kept[:64]) else len(unpacked_kernel(kept))]
        out['ramdisk'], out['page'] = ramdisk, page
    if 'about' in out:
        out['about'] = json.loads(out['about'])
    return out


def android_boot(image):
    """The boot image Android had, from an image make() wrote."""
    parts = read(image)
    if not parts or 'keep' not in parts:
        raise Bad('there is no Android in this image')
    original = bytearray(gzip.decompress(parts['keep']))
    page, kept, ramdisk, *_ = boot_parts(original)
    if not any(kept[:64]):
        original[len(page):len(page) + len(kept)] = parts['android']
    at = len(page) + up(len(kept), len(page))
    original[at:at + len(ramdisk)] = parts['ramdisk']
    return bytes(original)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('make')
    one.add_argument('output', type=Path)
    for name in ('stage', 'macos', 'android', 'installer', 'about'):
        one.add_argument('--' + name, type=Path, required=name in ('stage', 'macos'))
    for name in ('show', 'android'):
        one = commands.add_parser(name)
        one.add_argument('image', type=Path)
        if name == 'android':
            one.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'make':
            data = {name: getattr(args, name).read_bytes() if getattr(args, name) else None
                    for name in ('stage', 'macos', 'android', 'installer', 'about')}
            data['about'] = json.loads(data['about']) if data['about'] else None
            args.output.write_bytes(make(**data))
        elif args.command == 'android':
            args.output.write_bytes(android_boot(args.image.read_bytes()))
        if args.command != 'android':
            parts = read((args.output if args.command == 'make' else args.image).read_bytes())
            if not parts:
                raise Bad('this image has no start menu')
            for name, value in sorted(parts.items()):
                print(name, len(value) if isinstance(value, bytes) else value)
    except Bad as error:
        raise SystemExit(f'start_image.py: {error}') from error


if __name__ == '__main__':
    main()
