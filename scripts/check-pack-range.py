#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Exercise the pack builder's IPSW reader without contacting Apple."""
import io
import os
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

if os.name == 'nt':
    sys.modules['fcntl'] = MagicMock()

Web = runpy.run_path(str(Path(__file__).with_name('make-installer-pack.py')))['Web']


def response(*chunks, status=206, span='bytes 3-6/7'):
    reply = MagicMock(status=status, headers={'Content-Range': span})
    reply.__enter__.return_value = reply
    reply.read.side_effect = chunks
    return reply


class PackRange(unittest.TestCase):
    def setUp(self):
        self.sleep = self.enterContext(patch('time.sleep'))
        self.open = self.enterContext(patch('urllib.request.urlopen'))
        self.open.return_value.__enter__.return_value.headers = {'Content-Length': '7'}
        self.web = Web('https://example.invalid/test.ipsw')
        self.web.seek(3)
        self.open.reset_mock()

    def test_bounded_read(self):
        reply = response()
        reply.read.side_effect = io.BytesIO(b'data-extra').read
        self.open.return_value = reply
        out = bytearray(b'......')
        self.assertEqual(self.web.readinto(out), 4)
        self.assertEqual(out, b'data..')
        reply.read.assert_called_once_with(4)
        self.assertEqual(self.web.tell(), 7)
        self.assertEqual(self.web.readinto(out), 0)
        self.open.assert_called_once()

    def test_reject_before_read(self):
        for reply in (response(status=200), response(span=None), response(span='bytes 2-5/7'),
                      response(span='bytes 3-5/7'), response(span='bytes 3-6/8')):
            with self.subTest(status=reply.status, headers=reply.headers):
                self.open.reset_mock()
                self.open.return_value = reply
                with self.assertRaises(ValueError):
                    self.web.readinto(bytearray(4))
                reply.read.assert_not_called()
                self.open.assert_called_once()
                self.assertEqual(self.web.tell(), 3)
        self.sleep.assert_not_called()

    def test_truncated(self):
        self.open.side_effect = [response(b'ab', b'') for _ in range(3)]
        with self.assertRaisesRegex(OSError, 'truncated'):
            self.web.readinto(bytearray(4))
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(1), call(2)])
        self.assertEqual(self.web.tell(), 3)

    def test_retry_from_original_offset(self):
        final = response(b'd', b'ata')
        self.open.side_effect = [response(b'x', ConnectionResetError()), response(b'yy', b''), final]
        self.assertEqual(self.web.read(4), b'data')
        self.assertEqual(self.web.tell(), 7)
        self.assertEqual(final.read.call_args_list, [call(4), call(3)])
        self.assertEqual(self.open.call_count, 3)
        for opened in self.open.call_args_list:
            request = opened.args[0]
            self.assertEqual(request.get_header('Range'), 'bytes=3-6')
            self.assertEqual(request.get_header('Accept-encoding'), 'identity')


if __name__ == '__main__':
    unittest.main(verbosity=2)
