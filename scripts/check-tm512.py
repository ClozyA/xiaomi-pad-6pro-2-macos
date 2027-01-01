# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Test TM512 UI and the real partition code on a sparse in-memory disk."""

import io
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
order = ["0", "0.2.6-clozya", "0.4.1", "0.4.2-pre.1", "0.4.2-pre.2", "0.4.2-pre.10", "0.4.2", "0.4.3", "0.4.10"]
for a, before in enumerate(order):
    for b, after in enumerate(order):
        assert (m["number_of"](before) < m["number_of"](after)) == (a < b), (before, after)
assert m["number_of"]("0.2.6-clozya") == m["number_of"]("0.2.6")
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
        with patch.dict(i.check_release.__globals__, MIRROR_LATEST=mirror, RELEASE=release, LATEST=latest), test.assertRaises(m["Refused"]):
            i.check_release("0")
        with patch.dict(i.newer.__globals__, MIRROR_LATEST=mirror, RELEASE=release, LATEST=latest), test.assertRaises(m["Refused"]):
            i.newer()
    fetch.assert_not_called()

with patch.dict(os.environ):
    os.environ.pop("INSTALLER_WISH", None)
    for line, expected in (("quiet liuqin.wish=update-pre", "update-pre"), ("liuqin.wish=update", "update"),
                           ("liuqin.wish=update-pre.1", ""), ("liuqin.wish=update liuqin.wish=update-pre", ""),
                           ("xliuqin.wish=update-pre", ""), ("quiet", "")):
        with patch.object(Path, "read_text", return_value=line):
            assert m["wished"]() == expected
    os.environ["INSTALLER_WISH"] = ""
    with patch.object(Path, "read_text", return_value="liuqin.wish=update-pre"):
        assert not m["wished"]()
for tag in ("0.4.2-pre.0", "0.4.2-pre.01", "0.4.2-rc.1", "0.4.2-pre.4294967296", "4294967296.0.1",
            "0.4.2-pre.1/other", "0.4.2-pre.1\0", "0.4.2-test", "0.04.2", "v0.4.2", None, 5):
    assert not m["release_tag"](tag), tag
assert m["release_tag"]("0.4.2-pre.4294967295")
print("PASS: one-shot update channels and strict online tags")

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
    import hashlib
    import http.server
    import json
    import threading

    hits, blob = [], os.urandom(65536)
    digest = hashlib.sha256(blob).hexdigest()
    meta = dict(version="0.3.2", size=len(blob), sha256=digest)
    latest = "latest/download/"
    pinned = "download/0.3.2/installer.img"

    # Exercise preview discovery on all portable hosts, including failure before a download.
    preview = "0.4.2-pre.10"
    old = dict(meta, version="0.4.1", models=dict(memory=[12], touch=[1]))
    current = dict(old, version=preview)
    assets = [dict(name="installer.json", size=100, state="uploaded"),
              dict(name="installer.img", size=len(blob), state="uploaded", digest="sha256:" + digest)]
    release = dict(tag_name=preview, draft=False, prerelease=True, assets=assets)
    listing = [dict(release, tag_name="0.4.2-pre.2"), release, dict(release, tag_name="9.0.0-pre.1", draft=True),
               dict(release, tag_name="9.0.1", prerelease=True), dict(release, tag_name="9.0.2-pre.1", prerelease=False),
               dict(release, tag_name="9.0.3-pre.1", assets=assets[:1]),
               dict(release, tag_name="9.0.4-pre.1", assets=[assets[0], dict(assets[1], state="open")]),
               dict(release, tag_name="9.0.5-pre.1", assets=[assets[0], dict(assets[1], size=0)])]
    api = m["RELEASE"].removesuffix("/latest") + "?per_page=100"
    pinned_url = m["MIRROR_LATEST"].removesuffix("latest/download/") + "download/" + preview + "/"
    responses = {api: listing, m["MIRROR_LATEST"] + "installer.json": old, pinned_url + "installer.json": current}

    def reply(url, **headers):
        if url not in responses:
            raise OSError("offline")
        response = io.BytesIO(json.dumps(responses[url]).encode())
        response.status = 200
        return response

    with patch.object(m["net"], "fetch", side_effect=reply) as get:
        beta = m["Installer"](None, tab, None, previews=True)
        assert beta.check_release("0.4.2-pre.2") == current
        assert beta.files["installer.img"] == pinned_url + "installer.img"
        assert [c.args[0] for c in get.call_args_list] == [m["MIRROR_LATEST"] + "installer.json", api, pinned_url + "installer.json"]
        for invalid in (dict(current, version="0.4.2-pre.9"), dict(current, size=len(blob) + 1),
                        dict(current, sha256="0" * 64), dict(current, models=dict(memory=[8], touch=[0, 1])),
                        dict(current, models=dict(memory=[12], touch=[0]))):
            responses[pinned_url + "installer.json"] = invalid
            assert beta.check_release("0.4.2-pre.2") == old and not beta.files and not beta.places
        responses.clear()
        with test.assertRaises(OSError):
            beta.check_release("0.4.1")
        assert not beta.files and not beta.places and not beta.version
        responses[m["MIRROR_LATEST"] + "installer.json"] = old
        assert beta.check_release("0.4.0") == old
        get.reset_mock()
        with test.assertRaises(m["apple"].Invalid):
            i.manifest("cnb", preview)
        get.assert_not_called()
    print("PASS: preview discovery, asset, version, size, digest and model gates, stable fallback and offline failure")

    class MirrorAndGitHub(http.server.BaseHTTPRequestHandler):
        manifest = json.dumps(meta).encode()
        offline = False
        fault = ""

        def do_GET(self):
            name = self.path.strip("/")
            hits.append((name, self.headers.get("Range")))
            status, span = 200, None
            if name == "cnb/" + latest + "installer.json":
                data = self.manifest
            elif name.startswith("cnb/download/"):
                assert name == "cnb/" + pinned
                first = int((self.headers.get("Range") or "bytes=0-")[6:-1])
                data = blob
                if self.fault == "unavailable":
                    return self.send_error(503)
                if self.fault == "digest":
                    data = bytes(len(blob))
                elif first and self.fault != "restart":
                    status, data = 206, blob[first:]
                    if self.fault == "overflow":
                        data += b"x"
                    start = first + (self.fault == "start")
                    end = len(blob) - 1 - (self.fault == "end")
                    total = len(blob) + (self.fault == "total")
                    if self.fault != "missing":
                        span = f"bytes {start}-{end}/{total}"
            elif self.offline:
                return self.send_error(503)
            elif name in ("api/latest", "api/tags/0.3.2"):
                assets = [dict(name=n, url=base + "assets/" + n) for n in ("installer.json", "installer.img")]
                data = json.dumps(dict(tag_name=meta["version"], assets=assets)).encode()
            elif name == "assets/installer.json":
                data = json.dumps(meta).encode()
            elif name == "assets/installer.img":
                data = blob
            else:
                return self.send_error(404)
            self.send_response(status)
            if span:
                self.send_header("Content-Range", span)
            if self.fault != "overflow":
                self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MirrorAndGitHub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_port}/"
        setup = checks["setup"]
        with patch.dict(setup.__dict__, MIRROR_LATEST=base + "cnb/" + latest,
                        RELEASE=base + "api/latest", LATEST=base + "site/" + latest):
            inst = setup.Installer(None, None, None)
            path = Path(folder) / "cnb.img"
            work = NS(report=lambda *a, **k: None)
            server = MirrorAndGitHub
            # An accidental pre-release on Latest must fall back to the stable channel.
            server.manifest = json.dumps(dict(meta, version="0.4.2-pre.1")).encode()
            assert inst.check_release("0.3.1") == meta and inst.files["installer.img"] == base + "assets/installer.img"
            # Confirm the stable update is pinned both with a current and a stale mirror.
            for offered in ("0.4.2", "0.4.3"):
                meta["version"] = offered
                server.manifest = json.dumps(dict(meta, version="0.4.1")).encode()
                assert inst.check_release("0.4.2-pre.1") == meta and inst.version == offered
                assert inst.files["installer.img"] == base + "assets/installer.img"
                server.manifest = json.dumps(meta).encode()
                assert inst.check_release("0.4.2-pre.1") == meta and inst.version == offered
                assert inst.files["installer.img"] == base + "cnb/download/" + offered + "/installer.img"
            meta["version"] = "0.3.2"
            print("PASS: pre.N ordering, stable-only updates, same-base and later stable releases")
            for bad in (b"<html>", b"{", b"[]", b'{"version":"0.3.2"}',
                        json.dumps(dict(meta, sha256="bad")).encode(), json.dumps(dict(meta, size=-1)).encode()):
                server.manifest = bad
                inst.places["installer.img"] = "stale"
                assert inst.check_release("0") == meta and not inst.places
                assert inst.files["installer.img"] == base + "assets/installer.img"
            old = dict(meta, version="0.3.0")
            server.manifest = json.dumps(old).encode()
            assert inst.check_release("0.3.1") == meta
            server.offline = True
            assert inst.check_release("0.3.0") == old and not inst.files
            server.offline = False
            server.manifest = json.dumps(meta).encode()
            hits.clear()
            assert inst.check_release("0") == meta and len(hits) == 1
            for fault in ("start", "end", "total", "missing", "overflow"):
                server.fault = fault
                path.write_bytes(blob[:99])
                with test.assertRaises(setup.apple.Invalid):
                    inst.download("installer.img", path, len(blob), work)
                assert path.read_bytes() == blob[:99]
            for fault in ("", "restart", "digest", "total"):
                server.fault = fault
                inst.check_release("0")
                hits.clear()
                path.write_bytes(blob[:99] if fault != "digest" else b"")
                inst.image(path, len(blob), digest, work)
                assert path.read_bytes() == blob
                assert hits[0] == ("cnb/" + pinned, None if fault == "digest" else "bytes=99-")
                if fault in ("digest", "total"):
                    assert hits[1:] == [("api/tags/0.3.2", None), ("assets/installer.json", None), ("assets/installer.img", None)]
                else:
                    assert len(hits) == 1
            hits.clear()
            inst.image(path, len(blob), digest, work)
            assert not hits
            inst.check_release("0")
            server.fault = "unavailable"
            path.unlink()
            with patch.object(setup.apple.time, "sleep"):
                inst.image(path, len(blob), digest, work)
            assert path.read_bytes() == blob and hits[-1] == ("assets/installer.img", None)
            inst.check_release("0")
            hits.clear()
            path.write_bytes(bytes(len(blob)))
            inst.image(path, len(blob), digest, work)
            assert hits[0] == ("api/tags/0.3.2", None) and path.read_bytes() == blob
            inst.check_release("0")
            server.fault = "digest"
            path.unlink()
            meta["version"] = "0.3.3"
            with test.assertRaises(setup.apple.Invalid):
                inst.image(path, len(blob), digest, work)
            assert not path.exists() and not inst.files and not inst.places
            print("PASS: pinned releases, stale or damaged mirrors, strict resume and completed images")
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
