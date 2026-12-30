# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Test TM512 UI and the real partition code on a sparse in-memory disk."""

import os
import runpy
import sys
import tempfile
import tomllib
import types
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import liuqin_variant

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
        if title == "社区适配的版本":
            return "go"
        ids = {item["id"] for item in items}
        if i.pack is None:
            assert "online" in ids
        else:
            assert "online" not in ids
        assert "天马屏" in kw["note"] and "512 GB" in kw["note"]
        print("menu", [item["id"] for item in items])
        raise Done

    def ask(self, kind, **kw):
        assert kind == "share" and kw["value"] == 128 and kw["total"] == 463
        assert kw["least"] == 0 and kw["android_least"] == 16
        print("share default OK")
        raise Done


tab = NS(
    model=m["model"].Model(12 << 30, 124212218 * 4096, "dsi_display0=m81_36_02_0a"),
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


test = TestCase()
assert m["MIRROR_LATEST"] == "https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos/-/releases/latest/download/"
assert m["RELEASE"] == "https://api.github.com/repos/ClozyA/xiaomi-pad-6pro-2-macos/releases/latest"
assert m["LATEST"] == "https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/releases/latest/download/"
assert "fangjiejiee" not in m["RELEASE"] and "fangjiejiee" not in m["LATEST"]
with patch.object(m["net"], "fetch") as fetch:
    for mirror, release, latest in (
        ("", "", ""),
        ("", "http://localhost/api", ""),
        ("", "", "http://localhost/"),
    ):
        with patch.dict(i.open.__globals__, MIRROR_LATEST=mirror, RELEASE=release, LATEST=latest), test.assertRaises(m["Refused"]):
            i.open("installer.json")
        with patch.dict(i.newer.__globals__, MIRROR_LATEST=mirror, RELEASE=release, LATEST=latest), test.assertRaises(m["Refused"]):
            i.newer()
    fetch.assert_not_called()

check(i.home)
with patch.object(i, "newer") as newer:
    i.asked()
    newer.assert_called_once()
i.pack = NS(version="0.2.6", models=dict(memory=[12], touch=[0, 1]), choose=Mock(), system={"image_bytes": 17603493888})
i.unfinished = lambda: None
i.ready = lambda: None
check(i.home)
check(i.install)
tab.present.macos = b"installed"
tab.mounted_macos = lambda: True
check(i.home)

i.pack.choose.assert_called_once_with(12)
for memory, touch in (([8], [0, 1]), ([12], [0])):
    wrong = NS(models=dict(memory=memory, touch=touch))
    with test.assertRaises(m["Refused"]):
        m["Installer"](UI(), tab, wrong).update()
for ram, last in ((12, 124212218), (8, 30491642)):
    config = liuqin_variant.board_for(ROOT, ram)
    assert tomllib.loads(liuqin_variant.toml_text(config)) == config
    assert config["userdata"]["last_lba"] == last
    defaults = config["payload"]["kernel_args"]
    assert [a for a in defaults if a.startswith("touch-fw=")] == ["touch-fw=1"]
    assert sorted(a for a in defaults if a.partition("=")[0] in {"vsync", "vsync-fixed", "dpu-scanout"}) == [
        "dpu-scanout=0", "vsync-fixed=1", "vsync=60"]
print("PASS: TM512 targets ClozyA releases and refuses mismatched packs")

# Run the upstream partition round trips without allocating a 512 GB file.
import disk

checks = runpy.run_path(str(ROOT / "scripts/check-installer.py"))


class Sparse:
    def __init__(self):
        self.sectors = {}
        self.at = 0

    def __call__(self, path, mode):
        assert Path(path).name == "disk.img"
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


checks["tablets"]()
checks["accounts"]()
checks["crowded"]()
checks["passwords"]()

with tempfile.TemporaryDirectory() as folder:
    with patch.dict(checks["setup"].__dict__, MIRROR_LATEST=""):
        checks["releases"](Path(folder))
    # Verify CNB mirror priority and automatic fallback to GitHub.
    import http.server, json, threading
    mirror_hits, gh_hits, blob = [], [], os.urandom(64 * 1024)

    class MirrorAndGitHub(http.server.BaseHTTPRequestHandler):
        mirror_broken = False

        def do_GET(self):
            name = self.path.strip("/")
            place = f"http://127.0.0.1:{self.server.server_port}/"
            if name.startswith("cnb-"):
                mirror_hits.append(name)
                if self.mirror_broken:
                    return self.send_error(503)
                self.send_response(302)
                self.send_header("Location", place + "cdn-" + name[4:])
                self.end_headers()
            elif name.startswith("cdn-"):
                data = b'{"version": "0.2.6-clozya"}' if name.endswith(".json") else blob
                first = int((self.headers["Range"] or "bytes=0-")[6:-1])
                self.send_response(206 if first else 200)
                self.send_header("Content-Length", str(len(data) - first))
                self.end_headers()
                self.wfile.write(data[first:])
            elif name == "gh-api":
                gh_hits.append(name)
                payload = json.dumps({"assets": [{"name": "installer.json", "url": place + "cdn-installer.json"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            else:
                self.send_error(404)

        def log_message(self, *_):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MirrorAndGitHub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_port}/"
        with patch.dict(checks["setup"].__dict__, MIRROR_LATEST=base + "cnb-", RELEASE=base + "gh-api", LATEST=base + "gh-site-"):
            inst = checks["setup"].Installer(None, None, None)
            assert inst.web("installer.json", 128) == b'{"version": "0.2.6-clozya"}'
            assert mirror_hits == ["cnb-installer.json"] and not gh_hits
            out_file = Path(folder) / "cnb.img"
            inst.download("installer.img", out_file, len(blob), NS(report=lambda *a, **k: None))
            assert out_file.read_bytes() == blob and not gh_hits
            MirrorAndGitHub.mirror_broken = True
            assert inst.web("installer.json", 128) == b'{"version": "0.2.6-clozya"}'
            assert gh_hits == ["gh-api"]
        print("PASS: CNB mirror is preferred and falls back to GitHub on error")
    finally:
        srv.shutdown()
        srv.server_close()
    checks["pages"]()

drive = Sparse()
with (
    patch.object(disk, "open", drive, create=True),
    patch.dict(checks["partitions"].__globals__, {"open": drive}),
    patch.object(os, "fsync", lambda fd: None),
):
    checks["partitions"](Path("."))
    with tempfile.TemporaryDirectory() as folder:
        def write_at(fd, data, at):
            os.lseek(fd, at, os.SEEK_SET)
            return os.write(fd, data)

        # GPT stays in Sparse. The Android wipe targets are tiny files in this folder.
        with patch.object(os, "pwrite", write_at, create=True):
            checks["given_back"](Path(folder))
