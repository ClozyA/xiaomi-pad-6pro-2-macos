# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Test TM512 UI and the real partition code on a sparse in-memory disk."""

import os
import runpy
import shutil
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

from tm512 import variant

ROOT = Path(__file__).resolve().parents[1]
if not __debug__:
    raise SystemExit("Test requires assertions")
from types import SimpleNamespace as NS

if os.name == "nt":
    sys.modules["fcntl"] = types.ModuleType("fcntl")
work = tempfile.TemporaryDirectory()
temp = Path(work.name)
shutil.copytree(ROOT / "installer/tablet", temp / "installer/tablet")
(temp / "scripts").mkdir()
shutil.copyfile(ROOT / "scripts/start_image.py", temp / "scripts/start_image.py")
names = (
    "installer/tablet/disk.py",
    "installer/tablet/setup.py",
    "scripts/check-installer.py",
)
for name, data in variant(
    {n: (ROOT / n).read_bytes().replace(b"\r\n", b"\n") for n in names}
).items():
    (temp / name).write_bytes(data)
ROOT = temp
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


check(i.home)
i.asked()
i.pack = NS(version="0.1.7", system={"image_bytes": 17603493888})
i.unfinished = lambda: None
i.ready = lambda: None
check(i.home)
check(i.install)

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

    def seek(self, offset):
        self.at = offset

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
