#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Verify a final TM512 installer using only repository sources and zstd."""

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import start_image

ROOT = Path(__file__).resolve().parents[1]
PANEL = b"novatek/liuqin/novatek_nt36532_m81_fw_tm.bin"
ZSTD = bytes.fromhex("28b52ffd")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def archive(data, label):
    """Read regular files without extracting paths or following links."""
    files = {}
    seen = set()
    at = 0
    while True:
        header = data[at:at + 110]
        require(len(header) == 110 and header.startswith(b"070701"), f"{label}: invalid newc header at {at}")
        try:
            fields = [int(header[i:i + 8], 16) for i in range(6, 110, 8)]
        except ValueError:
            raise ValueError(f"{label}: invalid newc fields at {at}") from None
        size, length = fields[6], fields[11]
        at += 110
        raw = data[at:at + length]
        require(length > 1 and len(raw) == length and raw.endswith(b"\0") and b"\0" not in raw[:-1],
                f"{label}: invalid newc name")
        name = raw[:-1].decode()
        body = start_image.up(at + length, 4)
        at = start_image.up(body + size, 4)
        require(size >= 0 and at <= len(data), f"{label}: truncated {name}")
        if name == "TRAILER!!!":
            require(not size and not any(data[at:]), f"{label}: invalid newc trailer")
            return files
        require(name not in seen and (name == "." or not {"", ".", ".."}.intersection(name.split("/"))),
                f"{label}: duplicate or invalid path {name}")
        seen.add(name)
        if fields[1] & 0o170000 == 0o100000:
            files[name] = data[body:body + size]


def unpack(raw):
    require(len(raw) >= 4096, "truncated boot image header")
    version = struct.unpack_from("<I", raw, 40)[0]
    require(version in (2, 4), "expected boot image v2 or v4")
    page, kernel, both, tree, _ = start_image.boot_parts(raw)
    require(kernel and both.startswith(ZSTD), "missing kernel or zstd initrd_env")
    if version == 4:
        # v4 has no DTB size field. Our tree follows the page-aligned boot sections.
        signature = struct.unpack_from("<I", page, 1580)[0]
        offset = len(page) + sum(start_image.up(n, 4096) for n in (len(kernel), len(both), signature))
        tree = raw[offset:]
    # A magic sequence in compressed data need not be a frame boundary.
    split = both.find(ZSTD, 4)
    while split >= 0:
        first = subprocess.run(["zstd", "-dqc"], input=both[:split], capture_output=True)
        if first.returncode == 0:
            second = subprocess.run(["zstd", "-dqc"], input=both[split:], capture_output=True)
            require(second.returncode == 0, "invalid zstd initrd_pack")
            return tree, both[:split], first.stdout, second.stdout
        split = both.find(ZSTD, split + 1)
    raise ValueError("invalid initrd_env or missing zstd initrd_pack")


def check_storage(code):
    # Only run code already matched byte for byte to the checkout. Substitute
    # the decoded GPT, keeping Storage's real geometry checks and no disk I/O.
    scope = {}
    with patch.dict(sys.modules, {"fcntl": ModuleType("fcntl")}):
        exec(code, scope)
    first, last = 2758144, 124212218
    for start, end in ((first, last), (first + 1, last), (first, last - 1)):
        user = SimpleNamespace(name="userdata", first=start, last=end, index=34, kind=None, guid=None, flags=0)
        parts = [SimpleNamespace(name=name) for name in scope["BEFORE"]] + [user]
        table = SimpleNamespace(parts=parts, last_usable=end, part={"userdata": user}.get)
        scope["Table"] = lambda path: table
        try:
            scope["Storage"]("memory")
        except scope["Refused"] as error:
            require((start, end) != (first, last), f"disk.py rejected TM512: {error}")
        else:
            require((start, end) == (first, last), f"disk.py accepted invalid LBAs {start}..{end}")


def check_args(line):
    board = tomllib.loads((ROOT / "board.toml").read_text(encoding="utf-8"))
    minimum = [arg for arg in board["payload"]["kernel_args"] if arg.startswith("gpu-dcvs-min=")]
    require(len(minimum) == 1, "board.toml: expected one gpu-dcvs-min")
    require(isinstance(line, str), "invalid kernel_args")
    args = line.split()
    for token in ("touch-fw=0", "usb=4", "exec-log=1"):
        require(token not in args, f"kernel_args: forbidden {token}")
    for arg in args:
        require(arg.partition("=")[0] not in ("dpu", "panel-hz", "touch-doze", "tm-dsi"), f"kernel_args: forbidden {arg}")
    for token in ("touch-fw=1", "gpu-turnip=1", "usb=1", "vsync=60", "vsync-fixed=1", "dpu-scanout=0", *minimum):
        key = token.partition("=")[0]
        require([arg for arg in args if arg.partition("=")[0] == key] == [token],
                f"kernel_args: expected exactly one {token}")


def verify(raw, meta, version):
    if meta is not None:
        require(meta.get("size") == len(raw), "installer.json size mismatch")
        require(meta.get("sha256") == sha(raw), "installer.json sha256 mismatch")
    tree, compressed, env, package = unpack(raw)
    files = archive(package, "initrd_pack")
    info = json.loads(files["pack/pack.json"])
    actual = info["version"]
    require(isinstance(actual, str) and actual, "invalid pack.json version")
    if meta is not None:
        require(meta.get("version") == actual, "installer.json version mismatch")
    if version is not None:
        require(version == actual, "pack.json version mismatch with --version")
    board = info["board"]
    require(isinstance(board, str) and "liuqin" in board and "12GB/512GB" in board, "invalid pack.json board")
    require(info.get("memory") == 12, "invalid base memory")
    models = dict(memory=[12, *map(int, info.get("variants", {}))], touch=[0, 1])
    if meta is not None:
        require(meta.get("models") == models, "installer.json models mismatch")
    check_args(info["kernel_args"])
    environment = info["environment"]
    require(environment["initrd"] == len(compressed), "environment.initrd size mismatch")
    require(environment["initrd_sha256"] == sha(compressed), "environment.initrd_sha256 mismatch")
    hashes = info["files"]
    require(isinstance(hashes, dict), "invalid pack.json files")
    # Match the tablet's Pack.ready() before checking every declared digest.
    build = ("front.bin", "tail.dtb", "page.bin", "payload.zst")
    required = ["installer.dtb", "start.bin", "linux.gz", "manifest.bin", "touch-0.bin", "touch-1.bin", *build]
    for memory in info.get("variants", {}):
        require(memory == "8", "unexpected memory variant")
        variant = info["variants"][memory]
        require("liuqin" in variant["board"] and "8GB/128GB" in variant["board"], "invalid variant board")
        check_args(variant["kernel_args"])
        required.extend(f"memory-{memory}/{name}" for name in build)
    for name in required:
        require(name in hashes, f"pack.json files missing {name}")
    for name, digest in hashes.items():
        path = "pack/" + name
        require(path in files, f"missing {path}")
        require(sha(files[path]) == digest, f"{path} sha256 mismatch")
    for label, data in (("boot DTB", tree), ("pack/installer.dtb", files["pack/installer.dtb"])):
        # The live init script replaces the CSOT file on Tianma. The installed DTB is patched per panel.
        require(data.count(PANEL.replace(b"_tm.", b"_csot.") + b"\0") == 1 and PANEL not in data,
                f"{label}: expected selectable CSOT firmware path")
    firmware = ROOT / "firmware/novatek"
    tm = (firmware / "novatek_nt36532_m81_fw_tm.bin").read_bytes()
    csot = (firmware / "novatek_nt36532_m81_fw_csot.bin").read_bytes()
    stage = files["pack/start.bin"]
    require(tm in stage and csot not in stage, "pack/start.bin: expected Tianma firmware only")
    sources = archive(env, "initrd_env")
    touch = "usr/lib/firmware/" + PANEL.decode()
    require(sources.get(touch) == tm, f"initrd_env: {touch} missing or differs from repository")
    require(sources.get(touch.replace("_tm.", "_csot.")) == csot, "initrd_env: CSOT firmware missing or differs")
    require(files["pack/touch-0.bin"] == csot and files["pack/touch-1.bin"] == tm, "incorrect panel firmware")
    for name in ("installer/apfs.ko", "scripts/start_image.py"):
        require(sources.get("opt/installer/" + name) == (ROOT / name).read_bytes(), f"{name}: missing or differs")
    require(sources.get("init") == (ROOT / "installer/init").read_bytes(), "init script mismatch")
    for name in sorted(p.name for p in (ROOT / "installer/tablet").glob("*.py")):
        path = "opt/installer/installer/tablet/" + name
        expected = (ROOT / "installer/tablet" / name).read_bytes().replace(b"\r\n", b"\n")
        require(sources.get(path) == expected, f"{path}: missing or differs from repository")
        code = compile(sources[path], path, "exec")
        if name == "disk.py":
            check_storage(code)
    print(f"Verified TM512 {actual}: {info['kernel_args']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer_img", type=Path)
    parser.add_argument("--json", type=Path, nargs="?", const=True, metavar="INSTALLER_JSON")
    parser.add_argument("--version")
    args = parser.parse_args()
    try:
        path = args.installer_img.with_suffix(".json") if args.json is True else args.json
        meta = None
        if path:
            meta = json.loads(path.read_bytes())
            require(isinstance(meta, dict), "expected installer.json object")
        verify(args.installer_img.read_bytes(), meta, args.version)
    except KeyError as error:
        parser.error(f"missing file or field: {error}")
    except (OSError, ValueError, TypeError, SyntaxError, struct.error, start_image.Bad) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
