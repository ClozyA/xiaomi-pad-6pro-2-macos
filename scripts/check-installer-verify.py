#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Exercise the installer verifier CLI on synthetic boot images with real firmware."""

import gzip
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import start_image

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.2.3-test"
TOUCH = "usr/lib/firmware/novatek/liuqin/novatek_nt36532_m81_fw_tm.bin"
TM = (ROOT / "firmware/novatek/novatek_nt36532_m81_fw_tm.bin").read_bytes()
CSOT = (ROOT / "firmware/novatek/novatek_nt36532_m81_fw_csot.bin").read_bytes()
BOARD = tomllib.loads((ROOT / "board.toml").read_text(encoding="utf-8"))
MINIMUM = next(arg for arg in BOARD["payload"]["kernel_args"] if arg.startswith("gpu-dcvs-min="))
ARGS = f"touch-fw=1 gpu-turnip=1 usb=1 vsync=60 vsync-fixed=1 dpu-scanout=0 {MINIMUM}"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pad(data, alignment):
    return data + bytes(-len(data) % alignment)


def packed(files):
    out = bytearray()
    for ino, (name, data) in enumerate([*files.items(), ("TRAILER!!!", b"")], 1):
        path = name.encode() + b"\0"
        mode = 0 if name == "TRAILER!!!" else 0o100644
        fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0)
        out.extend(pad(b"070701" + b"".join(b"%08X" % n for n in fields) + path, 4))
        out.extend(pad(data, 4))
    return subprocess.run(["zstd", "-qc"], input=out, stdout=subprocess.PIPE, check=True).stdout


def dtb(panel):
    value = f"novatek/liuqin/novatek_nt36532_m81_fw_{panel}.bin".encode() + b"\0"
    nodes = struct.pack(">5I", 1, 0, 3, len(value), 0) + pad(value, 4) + struct.pack(">II", 2, 9)
    strings = b"firmware-name\0"
    offset = 56 + len(nodes)
    return struct.pack(">10I", 0xd00dfeed, offset + len(strings), 56, offset, 40, 17, 16, 0,
                       len(strings), len(nodes)) + bytes(16) + nodes + strings


def pack_files(panel="csot", stage=TM):
    return {"touch-0.bin": CSOT, "touch-1.bin": TM, "installer.dtb": dtb(panel), "start.bin": b"menu" + stage, "linux.gz": gzip.compress(b"linux"),
            "front.bin": b"front", "tail.dtb": dtb("tm"), "page.bin": bytes(4096),
            "payload.zst": b"payload", "manifest.bin": b"manifest"}


def image(*, boot=4, tree="csot", panel="csot", stage=TM, firmware=None, args=ARGS,
          disk=None, corrupt=None, environment=None, omit=None, missing=None, board=None):
    env = {TOUCH: TM, TOUCH.replace("_tm.", "_csot."): CSOT} if firmware is None else dict(firmware)
    env["init"] = (ROOT / "installer/init").read_bytes()
    for name in ("installer/apfs.ko", "scripts/start_image.py"):
        env["opt/installer/" + name] = (ROOT / name).read_bytes()
    for name in sorted(p.name for p in (ROOT / "installer/tablet").glob("*.py")):
        source = (ROOT / "installer/tablet" / name).read_bytes().replace(b"\r\n", b"\n")
        if name == "disk.py" and disk:
            source = source.replace(b"124212218", disk)
        env["opt/installer/installer/tablet/" + name] = source
    first = packed(env)
    files = pack_files(panel, stage)
    info = dict(version=VERSION, memory=12, board=board or BOARD["board"]["description"], kernel_args=args,
                environment=dict(initrd=len(first), initrd_sha256=sha(first)),
                files={name: sha(data) for name, data in files.items()})
    if environment:
        info["environment"].update(environment)
    if omit:
        del info["files"][omit]
    if missing:
        del files[missing]
    if corrupt:
        files[corrupt] += b"!"
    files["pack.json"] = json.dumps(info).encode()
    both = first + packed({"pack/" + name: data for name, data in files.items()})
    kernel, tail = gzip.compress(b"kernel"), dtb(tree)
    head = bytearray(4096)
    struct.pack_into("<8sI", head, 0, b"ANDROID!", len(kernel))
    struct.pack_into("<I", head, 40, boot)
    if boot == 4:
        struct.pack_into("<III", head, 12, len(both), 0, 1584)
    else:
        struct.pack_into("<I", head, 16, len(both))
        struct.pack_into("<I", head, 36, 4096)
        struct.pack_into("<II", head, 1644, 1660, len(tail))
    return b"".join(pad(part, 4096) for part in (head, kernel, both, tail))


def main():
    with tempfile.TemporaryDirectory() as folder:
        img = Path(folder) / "installer.img"
        desc = img.with_suffix(".json")

        def check(error=None, *, metadata=None, version=VERSION, **changes):
            raw = image(**changes)
            img.write_bytes(raw)
            meta = dict(models=dict(memory=[12], touch=[0, 1]), size=len(raw), sha256=sha(raw), version=VERSION)
            desc.write_text(json.dumps(meta | (metadata or {})), encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", ROOT / "scripts/verify-installer-image.py",
                                     img, "--json", desc, "--version", version], capture_output=True, text=True)
            if error is None:
                result.check_returncode()
            elif result.returncode == 0 or error not in result.stderr:
                raise AssertionError(f"expected rejection for {error}, got {result.stdout} {result.stderr}")
            print("PASS", error or f"boot v{changes.get('boot', 4)}")

        check()
        check(boot=2)

        # Exercise the real --linux-of path and verify its output, including both
        # panels and a second RAM build, without a cross compiler or Apple files.
        base = Path(folder) / "base"
        base.mkdir()
        files = pack_files()
        files["linux.gz"] = start_image.boot_parts(img.read_bytes())[1]
        variant = base / "memory-8"
        variant.mkdir()
        for name in ("front.bin", "tail.dtb", "page.bin", "payload.zst"):
            files["memory-8/" + name] = b"8gb:" + files[name]
        for name, data in files.items():
            (base / name).write_bytes(data)
        info = dict(version=VERSION, memory=12, system={}, board=BOARD["board"]["description"], kernel_args=ARGS,
                    variants={"8": dict(board="liuqin 8GB/128GB", kernel_args=ARGS)},
                    files={name: sha(data) for name, data in files.items()})
        (base / "pack.json").write_text(json.dumps(info))
        out = Path(folder) / "rebuilt.img"
        subprocess.run([sys.executable, "-B", ROOT / "scripts/build-installer.py", "--linux-of", img,
                        "--work", Path(folder) / "work", "--level", "1", "--pack", base, out], check=True)
        subprocess.run([sys.executable, "-B", ROOT / "scripts/verify-installer-image.py", out, "--json"], check=True)
        sys.path.insert(0, str(ROOT / "installer/tablet"))
        import bootimage
        from disk import Refused
        from unittest import TestCase
        pack = bootimage.Pack(Path(folder) / "work/pack/pack")
        pack.ready()
        pack.choose(8)
        assert pack.part("payload.zst") == files["memory-8/payload.zst"]
        pack.choose(12)
        assert pack.part("payload.zst") == files["payload.zst"]
        for field, bad in (("board", "liuqin 12GB/256GB"), ("board", "other 12GB/512GB"),
                           ("kernel_args", "touch-fw=0"), ("kernel_args", "touch-fw=1 touch-fw=1")):
            old, pack.info[field] = pack.info[field], bad
            with TestCase().assertRaises(Refused):
                pack.ready()
            pack.info[field] = old
        print("PASS --linux-of with both panels and both memory sizes")
        for token in ("vsync=60", "vsync-fixed=1", "dpu-scanout=0"):
            for bad in ("", token + " " + token, token.split("=")[0] + "=2"):
                check(f"expected exactly one {token}", args=ARGS.replace(token, bad))
        for hz in (120, 144):
            check("expected exactly one vsync=60", args=ARGS.replace("vsync=60", f"vsync={hz}"))
        for arg in ("dpu=2", "panel-hz=144", "touch-doze=1", "tm-dsi=probe", "tm-dsi=120", "tm-dsi"):
            check(f"forbidden {arg}", args=ARGS + " " + arg)
        check("boot DTB", tree="tm")
        check("pack/installer.dtb: expected selectable", panel="tm")
        check("pack/start.bin: expected Tianma", stage=CSOT)
        for firmware in ({}, {"other": TM}, {TOUCH: b"wrong", "other": TM}, {TOUCH: TM + b"!"}):
            check(f"initrd_env: {TOUCH} missing or differs", firmware=firmware)
        check("installer.json models mismatch", metadata={"models": {"memory": [8], "touch": [1]}})
        check("initrd_env: CSOT firmware missing", firmware={TOUCH: TM, "other": CSOT})
        check("forbidden touch-fw=0", args=ARGS.replace("touch-fw=1", "touch-fw=0"))
        check("forbidden usb=4", args=ARGS + " usb=4")
        check("forbidden exec-log=1", args=ARGS + " exec-log=1")
        check("expected exactly one gpu-turnip=1", args=ARGS.replace("gpu-turnip=1", "gpu-turnip=10"))
        check(f"expected exactly one {MINIMUM}", args=ARGS + " gpu-dcvs-min=99")
        check("invalid pack.json board", board="liuqin 12GB/256GB")
        for name in pack_files():
            check(f"files missing {name}", omit=name)
            check(f"missing pack/{name}", missing=name)
            check(f"pack/{name} sha256 mismatch", corrupt=name)
        check("environment.initrd size mismatch", environment={"initrd": 1})
        check("environment.initrd_sha256 mismatch", environment={"initrd_sha256": "0" * 64})
        check("disk.py: missing or differs", disk=b"61734906")
        for key, value in (("sha256", "0" * 64), ("size", 1), ("version", "wrong")):
            check(f"installer.json {key} mismatch", metadata={key: value})
        check("pack.json version mismatch", version="wrong")


if __name__ == "__main__":
    main()
