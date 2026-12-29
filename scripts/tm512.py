# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Repack the pinned 0.1.7 release locally. See docs/TM512.md."""

import argparse
import hashlib
import json
import struct
import subprocess
import tempfile
from pathlib import Path as P

import start_image as si

ROOT = P(__file__).resolve().parents[1]
if not __debug__:
    raise RuntimeError("TM512 requires assertions enabled")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def zstd(data, *args):
    return subprocess.run(
        ["zstd", "-qc", *args], input=data, capture_output=True, check=True
    ).stdout


def entries(data):
    i = 0
    while i < len(data):
        assert data[i : i + 6] == b"070701"
        a = i
        size = int(data[i + 54 : i + 62], 16)
        n = int(data[i + 94 : i + 102], 16)
        name = data[i + 110 : i + 109 + n].decode()
        i = (i + 110 + n + 3) & ~3
        yield name, a, i, data[i : i + size]
        i = (i + size + 3) & ~3
    assert name == "TRAILER!!!"


def edit(data, changes):
    out = bytearray()
    for n, a, i, b in entries(data):
        b = changes.pop(n, b)
        out.extend(
            data[a : a + 54]
            + b"%08X" % len(b)
            + data[a + 62 : i]
            + b
            + bytes(-len(b) % 4)
        )
    assert not changes
    return bytes(out)


def unpack(raw):
    p, k, b, t, _ = si.boot_parts(raw)
    split = b.find(bytes.fromhex("28b52ffd"), 1)
    while split > 0:
        try:
            x = zstd(b[:split], "-d")
            break
        except subprocess.CalledProcessError:
            split = b.find(bytes.fromhex("28b52ffd"), split + 1)
    assert split > 0
    return p, k, b[:split], t, x, zstd(b[split:], "-d")


def files(data):
    return {n: b for n, a, i, b in entries(data)}


def fw(name):
    return (ROOT / f"firmware/novatek/novatek_nt36532_m81_fw_{name}.bin").read_bytes()


cs, tm = fw("csot"), fw("tm")
assert sha(tm) == "3d9737da5e0fc3ea64e340c495067d4d6dcbd5ca2a2351fe955ec88fab35da1e"


def panel(tree):
    old = b"novatek/liuqin/novatek_nt36532_m81_fw_csot.bin\0"
    new = old.replace(b"csot", b"tm")
    i = tree.index(old)
    assert tree.count(old) == 1 and struct.unpack_from(">II", tree, i - 12) == (
        3,
        len(old),
    )
    assert (len(old) + 3) // 4 == (len(new) + 3) // 4
    data = bytearray(tree)
    struct.pack_into(">I", data, i - 8, len(new))
    data[i : i + len(old)] = new.ljust(len(old), b"\0")
    return bytes(data)


def variant(sources):
    """Apply the 0.1.7 changes in isolation, never to the checkout."""
    with tempfile.TemporaryDirectory() as folder:
        root = P(folder)
        for name, data in sources.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        patch = (ROOT / "scripts/tm512.patch").read_bytes().replace(b"\r\n", b"\n")
        subprocess.run(
            ["git", "apply", *("--include=" + n for n in sources), "-"],
            cwd=root,
            input=patch,
            check=True,
        )
        return {
            name: (root / name).read_bytes().replace(b"\r\n", b"\n") for name in sources
        }


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=P)
    parser.add_argument(
        "kernel", type=P, help="Uncompressed kernelcache matching the pack"
    )
    parser.add_argument("output", type=P)
    args = parser.parse_args()
    raw = args.installer.read_bytes()
    assert (
        sha(raw) == "e57333ea9df575922e7e0fdbd32bee7e646c2f23baf12a49920da04c2b7cce79"
    )
    p, k, first, t, x, y = unpack(raw)
    f = files(y)
    j = json.loads(f["pack/pack.json"])
    env = j["environment"]
    assert sha(first) == env["initrd_sha256"] and len(first) == env["initrd"]
    assert all(sha(f["pack/" + n]) == h for n, h in j["files"].items())
    base = "--patch-from=" + str(args.kernel.resolve())
    assert sha(args.kernel.read_bytes()) == j["kernelcache"]["sha256"]
    v = zstd(f["pack/payload.zst"], "-d", "--long=31", base)
    assert sha(v) == j["payload_sha256"]
    assert v.count(b"touch-fw=0") == 2 and tm in v
    v = v.replace(b"touch-fw=0", b"touch-fw=1")
    j["kernel_args"] = j["kernel_args"].replace("touch-fw=0", "touch-fw=1")
    j["board"] = "Xiaomi Pad 6 Pro liuqin TM512 (12GB/512GB Tianma)"
    j["payload_sha256"] = sha(v)
    patch = zstd(v, "-15", "--long=31", base, "--stream-size=" + str(len(v)))
    assert zstd(patch, "-d", "--long=31", base) == v
    stage = f["pack/start.bin"]
    assert stage.count(cs) == 1 and len(cs) == len(tm)
    changes = {
        "start.bin": stage.replace(cs, tm),
        "payload.zst": patch,
        "installer.dtb": panel(f["pack/installer.dtb"]),
    }
    j["files"].update({n: sha(b) for n, b in changes.items()})
    source = files(x)
    prefix = "opt/installer/"
    names = ("installer/tablet/disk.py", "installer/tablet/setup.py")
    changeset = {name: source[prefix + name] for name in names}
    updated = variant(changeset)
    mods = {prefix + name: updated[name] for name in names}
    first = zstd(edit(x, mods.copy()), "-17", "-T4")
    env.update(initrd=len(first), initrd_sha256=sha(first))
    changes["pack.json"] = (json.dumps(j, indent=1, sort_keys=True) + "\n").encode()
    both = first + zstd(
        edit(y, {"pack/" + n: b for n, b in changes.items()}), "-17", "-T4"
    )
    h = bytearray(p)
    struct.pack_into("<I", h, 16, len(both))
    out = b"".join(bytes(b) + bytes(-len(b) % 4096) for b in (h, k, both, panel(t)))
    args.output.mkdir(parents=True, exist_ok=False)
    verify(out, j, v, tm, mods)
    (args.output / "installer.img").write_bytes(out)
    desc = {
        "version": j["version"],
        "variant": "TM512-r1",
        "size": len(out),
        "sha256": sha(out),
        "hardware_tested": False,
    }
    (args.output / "installer.json").write_text(json.dumps(desc, indent=2))
    print(desc)


def verify(out, expected, volume, firmware, mods):
    _, _, first, tree, x, y = unpack(out)
    f = files(y)
    info = json.loads(f["pack/pack.json"])
    assert info == expected
    assert sha(first) == info["environment"]["initrd_sha256"]
    for name, digest in info["files"].items():
        assert sha(f["pack/" + name]) == digest, name
    for dtb in (tree, f["pack/installer.dtb"]):
        assert b"m81_fw_tm.bin" in dtb and b"m81_fw_csot.bin" not in dtb
    assert firmware in f["pack/start.bin"] and cs not in f["pack/start.bin"]
    assert volume.count(b"touch-fw=1") == 2 and firmware in volume
    installer = files(x)
    assert firmware in installer.values()
    for name, data in mods.items():
        assert installer[name] == data
        compile(data, name, "exec")


if __name__ == "__main__":
    build()
