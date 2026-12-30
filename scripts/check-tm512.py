# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Test TM512 UI and the real partition code on a sparse in-memory disk."""

import os
import runpy
import sys
import tomllib
import types
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import tm512

ROOT = Path(__file__).resolve().parents[1]
if not __debug__:
    raise SystemExit("Test requires assertions")
from types import SimpleNamespace as NS

if os.name == "nt":
    sys.modules["fcntl"] = types.ModuleType("fcntl")
m = runpy.run_path(str(ROOT / "installer/tablet/setup.py"))


class Done(Exception):
    pass


class UI:
    def choose(self, title, text, items, **kw):
        assert "online" not in {i["id"] for i in items}
        assert "TM512" in kw["note"]
        print("menu", [i["id"] for i in items])
        raise Done

    def ask(self, kind, **kw):
        assert kind == "share" and kw["value"] == 128 and kw["total"] == 463
        print("share default OK")
        raise Done


tab = NS(
    battery=lambda: None,
    present=NS(android=True, macos=None, about={}),
    storage=NS(macos=None, room=463),
)
i = m["Installer"](UI(), tab, None)


def check(fn):
    try:
        fn()
    except Done:
        return
    raise AssertionError


assert tm512.installer_files() == {
    "opt/installer/installer/tablet/" + name: (ROOT / "installer/tablet" / name)
    .read_bytes()
    .replace(b"\r\n", b"\n")
    for name in ("disk.py", "setup.py", "system.py")
}

test = TestCase()
assert m["RELEASE"] == m["LATEST"] == ""
with patch.object(m["net"], "fetch") as fetch:
    with test.assertRaises(m["Refused"]):
        i.newer()
    for release, latest in (("", ""), ("http://localhost/api", ""), ("", "http://localhost/")):
        with patch.dict(i.open.__globals__, RELEASE=release, LATEST=latest), test.assertRaises(m["Refused"]):
            i.open("installer.json")
    fetch.assert_not_called()

check(i.home)
i.asked()
i.pack = NS(version="0.1.7", system={"image_bytes": 17603493888})
i.unfinished = lambda: None
i.ready = lambda: None
check(i.home)
check(i.install)
tab.present.macos = b"installed"
tab.mounted_macos = lambda: True
check(i.home)

tab.memory = 12 * m["GIB"]
for board, args in (("liuqin 12GB/256GB", "touch-fw=1"), ("liuqin 12GB/512GB", "touch-fw=0"),
                    ("other 12GB/512GB", "touch-fw=1")):
    wrong = NS(info=dict(board=board, kernel_args=args))
    with test.assertRaisesRegex(m["Refused"], "TM512"):
        m["Installer"](UI(), tab, wrong).update()
with patch.object(m["apple"], "ready"), patch.object(m["payload"], "ready"), patch.object(m["shutil"], "which", return_value="zstd"):
    config = tomllib.loads((ROOT / "board.toml").read_text(encoding="utf-8"))
    defaults = config["payload"]["kernel_args"]
    assert sorted(a for a in defaults if a.partition("=")[0] in {"vsync", "vsync-fixed", "dpu-scanout"}) == [
        "dpu-scanout=0", "vsync-fixed=1", "vsync=60"]
    for board, args in (("Xiaomi Pad 6 Pro liuqin TM512 (12GB/512GB Tianma)", "debug=1 touch-fw=1"),
                        (config["board"]["description"], " ".join(config["payload"]["kernel_args"]))):
        pack = NS(info=dict(board=board, kernel_args=args), ready=Mock())
        m["Installer"](UI(), tab, pack).ready()
        pack.ready.assert_called_once_with()
print("PASS: TM512 refuses online updates and mismatched packs")

# Run the upstream partition round trips without allocating a 512 GB file.
import disk

checks = runpy.run_path(str(ROOT / "scripts/check-installer.py"))


class Sparse:
    def __init__(self):
        self.sectors = {}
        self.at = 0

    def __call__(self, path, mode):
        assert str(path) == "disk.img"
        if mode == "wb":
            self.sectors.clear()
        self.at = 0
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def fileno(self):
        return -1

    def flush(self):
        pass

    def truncate(self, size):
        self.size = size

    def seek(self, offset, whence=os.SEEK_SET):
        assert whence in (os.SEEK_SET, os.SEEK_END)
        self.at = offset + (self.size if whence == os.SEEK_END else 0)
        return self.at

    def write(self, data):
        assert self.at + len(data) <= self.size
        for value in data:
            self.sectors[self.at] = value
            self.at += 1
        return len(data)

    def read(self, n):
        self.at += n
        return bytes(self.sectors.get(at, 0) for at in range(self.at - n, self.at))


drive = Sparse()
with (
    patch.object(disk, "open", drive, create=True),
    patch.dict(checks["partitions"].__globals__, {"open": drive}),
    patch.object(os, "fsync", lambda fd: None),
):
    checks["partitions"](Path("."))
