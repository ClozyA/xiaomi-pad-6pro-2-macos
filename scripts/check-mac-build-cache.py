#!/usr/bin/env python3
"""Host regression tests for local UniXNU cache imports. No Xcode or network required."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import mac_build_cache as cache


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.donor = self.base / "previous build"
        self.root = self.base / "new build"
        for tree in (self.root, self.donor):
            (tree / "build").mkdir(parents=True)
        self.binary = self.donor / "build/test.a"
        self.meta = self.binary.with_suffix(".a.json")
        self.local = self.root / "build/test.a"
        self.info = self.local.with_suffix(".a.json")
        self.payload = b"original archive"
        self.binary.write_bytes(self.payload)
        self.key = {"target": "macos27", "inputs": {"source": "one"}}
        self.save()
        env = patch.dict(os.environ, LIUQIN_CACHE_TREE=str(self.donor))
        env.start()
        self.addCleanup(env.stop)

    def save(self, field="identity"):
        self.meta.write_text(json.dumps({field: self.key, "build": "private/path",
                                         "sha256": hashlib.sha256(self.payload).hexdigest()}))

    def restore(self, field="identity", key=None):
        return cache.restore(self.root, self.local, self.info, field,
                             self.key if key is None else key, field)

    def test_hit_is_independent(self):
        for field in ("identity", "inputs"):
            self.save(field)
            self.assertTrue(self.restore(field))
            self.assertFalse(self.binary.samefile(self.local))
            self.assertEqual(self.local.read_bytes(), self.payload)
            self.assertEqual(set(json.loads(self.info.read_text())), {field, "sha256"})
            self.local.write_bytes(b"changed")
            self.assertEqual(self.binary.read_bytes(), self.payload)

    def test_empty_reference_directory(self):
        self.local.parent.rmdir()
        self.save("inputs")
        self.assertTrue(self.restore("inputs"))
        self.assertEqual(self.local.read_bytes(), self.payload)
        self.assertEqual(json.loads(self.info.read_text())["inputs"], self.key)

    def test_misses_preserve_local_files(self):
        self.local.write_bytes(b"keep")
        self.info.write_bytes(b"keep")
        self.assertFalse(self.restore(key={**self.key, "target": "ios27"}))
        self.assertFalse(self.restore(key={**self.key, "inputs": {"source": "two"}}))
        self.assertFalse(self.restore("inputs"))
        self.save("inputs")
        self.assertFalse(self.restore("inputs", {**self.key, "sdk": "new"}))
        self.binary.write_bytes(b"damaged")
        self.assertFalse(self.restore("inputs"))
        for value in (b"{", b"null", b"[]", b"\xff"):
            self.meta.write_bytes(value)
            self.assertFalse(self.restore())
        self.meta.unlink()
        self.assertFalse(self.restore())
        self.assertEqual(self.local.read_bytes(), b"keep")
        self.assertEqual(self.info.read_bytes(), b"keep")
        self.assertEqual(set(self.local.parent.iterdir()), {self.local, self.info})

    def test_no_source_or_same_tree(self):
        for donor in ("", str(self.root), str(self.base / "missing")):
            with patch.dict(os.environ, LIUQIN_CACHE_TREE=donor):
                self.assertFalse(self.restore())
        self.assertFalse(self.local.exists())

    def test_unsafe_source(self):
        if os.name == "nt":
            self.skipTest("symlink creation can require Windows developer mode")
        outside = self.base / "other.a"
        self.binary.rename(outside)
        self.binary.symlink_to(outside)
        self.assertFalse(self.restore())
        self.assertFalse(self.local.exists())

    def test_check_private_bytes(self):
        def changed(source, dest):
            dest.write_bytes(b"concurrent change")
        with patch.object(cache, "copy_private", changed):
            self.assertFalse(self.restore())
        self.assertFalse(self.local.exists())

    def test_regular_copy_fallback(self):
        with patch.object(cache.sys, "platform", "darwin"), patch.object(
                cache.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
            self.assertTrue(self.restore())
        self.assertEqual(self.local.read_bytes(), self.payload)
        self.assertFalse(self.local.samefile(self.binary))

    @unittest.skipUnless(shutil.which("bash") and os.name != "nt", "requires POSIX Bash")
    def test_workspace_selection(self):
        source = Path(__file__).with_name("build-mac.sh").read_text()
        function = source[source.index("build_cache() {"):source.index("\npackage() {")]
        script = function + '''
set -eu
git() { printf '%s\\n' "$COMMON"; }
LIUQIN_CACHE_TREE=old
build_cache
printf '%s' "${LIUQIN_CACHE_TREE-disabled}"
'''
        env = dict(os.environ, DEVICE=str(self.root / "source"), PROJ=str(self.root),
                   WORK=str(self.root / "UniXNU/out/test"), COMMON=str(self.donor / "source/.git"),
                   LIUQIN_CACHE_FROM="", CI="")
        for overrides, expected in [
                ({}, self.donor / "UniXNU/out/test/tree"),
                ({"LIUQIN_CACHE_FROM": str(self.base)}, self.base / "UniXNU/out/test/tree"),
                ({"LIUQIN_CACHE_FROM": "off"}, "disabled"),
                ({"CI": "true"}, "disabled"),
                ({"COMMON": str(self.root / "source/.git")}, "")]:
            output = subprocess.check_output(["bash", "-c", script], env={**env, **overrides}, text=True)
            self.assertEqual(output, str(expected))


if __name__ == "__main__":
    unittest.main()
