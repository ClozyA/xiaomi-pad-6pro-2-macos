#!/usr/bin/env python3
"""Offline regressions for pack reuse and dual release verification."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import installer_ci as ci


class InstallerCI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.version = '0.3.0'

    def test_inputs(self):
        def changed(path):
            entry = b'100644 blob %s\t' + path + b'\0'
            return ci.inputs_digest(entry % b'aaa') != ci.inputs_digest(entry % b'bbb')

        for path in (b'CHANGELOG.md', b'userland/metal/tests/test.cpp'):
            self.assertFalse(changed(path), path)
        for path in (b'patches/xnu/1.patch', b'drivers/gpu.c', b'userland/metal/driver/a.cpp',
                     b'scripts/build-mac.sh', b'configs/liuqin_macos_defconfig', b'unixnu.lock'):
            self.assertTrue(changed(path), path)

    def test_pack(self):
        pack = self.root / 'pack' / self.version / 'pack.json'
        pack.parent.mkdir(parents=True)
        pack.write_text(json.dumps(dict(version=self.version)))

        def verify():
            ci.check_pack(self.root, self.version, False)

        with self.assertRaisesRegex(ValueError, 'missing'):
            verify()
        ci.check_pack(self.root, self.version, True)
        record = self.root / 'pack-source.json'
        source = json.loads(record.read_bytes())
        source['source_commit'] = 'a' * 40
        record.write_text(json.dumps(source))
        verify()
        for key in source:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                record.write_text(json.dumps({**source, key: 'invalid'}))
                verify()
        record.write_text(json.dumps(source))
        pack.write_text(json.dumps(dict(version=self.version, files={})))
        with self.assertRaisesRegex(ValueError, 'pack_json_sha256'):
            verify()
        pack.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'version mismatch'):
            verify()

    @patch.dict(os.environ, GITHUB_REPOSITORY='a/b', CNB_REPO='c/d')
    @patch('installer_ci.time.sleep')
    def test_releases(self, sleep):
        local = dict(version=self.version, size=123, sha256='a' * 64)
        raw = json.dumps(local).encode()
        (self.root / 'installer.json').write_bytes(raw)

        def verify():
            ci.verify_releases(self.root, self.version, summary)

        summary = io.StringIO()
        with patch('urllib.request.urlopen', side_effect=[OSError(), io.BytesIO(raw), io.BytesIO(raw)]) as fetch:
            verify()
            self.assertEqual(summary.getvalue().count('PASS'), 2)
            self.assertEqual(fetch.call_args.args[0], 'https://cnb.cool/c/d/-/releases/download/0.3.0/installer.json')
        for change in [dict(size=124), dict(version='0.3.1'), dict(sha256='b' * 64), dict(size=0)]:
            summary = io.StringIO()
            def download(url, timeout):
                return io.BytesIO(json.dumps({**local, **change}).encode() if 'github.com' in url else raw)
            with self.subTest(change=change), patch('urllib.request.urlopen', download):
                with self.assertRaisesRegex(ValueError, 'GitHub'):
                    verify()
                self.assertIn('GitHub | FAIL', summary.getvalue())
                self.assertIn('CNB | PASS', summary.getvalue())


if __name__ == '__main__':
    unittest.main()
