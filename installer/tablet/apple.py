# SPDX-License-Identifier: GPL-2.0-only
# Copyright (c) 2026 yzddmr6
# Origin: https://github.com/yzddmr6/onepluspad-2pro-macos, tools/apple_aea.py; the format and the key derivation follow
# blacktop/ipsw pkg/aea (MIT). Changed for this tablet: the archive is decrypted while it is read from Apple's server.
"""Apple's system images: read from Apple's own server over HTTPS, authenticated and unpacked on the way."""
import base64
import ctypes
import hashlib
import hmac
import http.client
import json
import re
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor

RETRIES = 40


class Invalid(ValueError):
    pass


def official(url):
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ''
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443) or \
            not host.endswith(('.apple.com', '.cdn-apple.com')):
        raise Invalid(f'not an Apple address: {url}')
    return url


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        official(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def persistent(get, stop=None, attempts=None):
    """get() again while the network fails; a refusal by the server counts at once."""
    attempts = attempts or RETRIES
    for attempt in range(1, attempts + 1):
        try:
            return get()
        except (OSError, http.client.HTTPException) as error:
            refused = isinstance(error, urllib.error.HTTPError) and error.code < 500
            if attempt == attempts or refused or (stop and stop.is_set()):
                raise OSError(f'{type(error).__name__}: {error}') from error
            time.sleep(min(15, 1 + attempt))


def check_range(reply, first, last, total=None):
    """An Apple slice may be inside a larger file whose length is unknown."""
    if hasattr(reply.headers, 'get_all') and len(reply.headers.get_all('Content-Range', [])) != 1:
        raise Invalid('expected exactly one Content-Range')
    span = re.fullmatch(r'bytes ([0-9]+)-([0-9]+)/([0-9]+)', reply.headers.get('Content-Range', ''))
    if (reply.status != 206 or not span or int(span[1]) != first or int(span[2]) != last
            or int(span[3]) <= last or (total is not None and int(span[3]) != total)):
        raise Invalid('the server did not send the part that was asked for')


class Remote:
    """Bytes START..START+SIZE of a file on Apple's server, read in order, a few pieces ahead at a time."""
    PIECE = 4 << 20

    def __init__(self, url, start, size, ahead=6, check=None, progress=None):
        self.url, self.start, self.size = (check or official)(url), start, size
        self.open = urllib.request.build_opener(Redirect()).open
        self.at = self.asked = 0
        self.pieces, self.buffer = deque(), b''
        self.pool, self.ahead = ThreadPoolExecutor(ahead), ahead
        self.progress_lock = threading.Lock()
        self.stop, self.progress = threading.Event(), progress or (lambda count: None)

    def _get(self, at, count):
        got = bytearray()

        def attempt():
            first = self.start + at + len(got)
            request = urllib.request.Request(self.url, headers={'Range': f'bytes={first}-{self.start + at + count - 1}', 'Accept-Encoding': 'identity'})
            with self.open(request, timeout=30) as reply:
                check_range(reply, first, self.start + at + count - 1)
                while len(got) < count:
                    if self.stop.is_set():
                        raise OSError('stopped')
                    data = reply.read(min(1 << 18, count - len(got)))
                    if not data:
                        raise OSError('the connection ended early')
                    got.extend(data)
                    # Pieces arrive concurrently. Publish each increment and its new total together.
                    with self.progress_lock:
                        self.progress(len(data))
        persistent(attempt, self.stop)
        return bytes(got)

    def read(self, count):
        out = []
        while count:
            if not self.buffer:
                while len(self.pieces) < self.ahead and self.asked < self.size:
                    size = min(self.PIECE, self.size - self.asked)
                    self.pieces.append(self.pool.submit(self._get, self.asked, size))
                    self.asked += size
                if not self.pieces:
                    break
                self.buffer = memoryview(self.pieces.popleft().result())
            part = self.buffer[:count]
            self.buffer = self.buffer[len(part):]
            out.append(part)
            count -= len(part)
            self.at += len(part)
        return b''.join(out)

    def close(self):
        self.stop.set()
        self.pool.shutdown(wait=False, cancel_futures=True)


# RFC 9180, base mode: DHKEM(P-256, HKDF-SHA256), HKDF-SHA256, AES-256-GCM.

def _extract(salt, ikm):
    return hmac.digest(salt, ikm, 'sha256')


def _expand(prk, info, length):
    out, block, counter = b'', b'', 1
    while len(out) < length:
        block = hmac.digest(prk, block + info + bytes([counter]), 'sha256')
        out += block
        counter += 1
    return out[:length]


def _hkdf(ikm, salt, info, length):
    return _expand(_extract(salt, ikm), info, length)


_KEM = b'KEM' + struct.pack('>H', 0x10)
_SUITE = b'HPKE' + struct.pack('>HHH', 0x10, 1, 2)


def _labeled_extract(suite, salt, label, ikm):
    return _extract(salt, b'HPKE-v1' + suite + label + ikm)


def _labeled_expand(suite, prk, label, info, length):
    return _expand(prk, struct.pack('>H', length) + b'HPKE-v1' + suite + label + info, length)


def hpke_open(private_key, enc, ciphertext):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ephemeral = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), enc)
    shared_dh = private_key.exchange(ec.ECDH(), ephemeral)
    recipient = private_key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = _labeled_expand(_KEM, _labeled_extract(_KEM, b'', b'eae_prk', shared_dh), b'shared_secret', enc + recipient, 32)
    context = b'\0' + _labeled_extract(_SUITE, b'', b'psk_id_hash', b'') + _labeled_extract(_SUITE, b'', b'info_hash', b'')
    secret = _labeled_extract(_SUITE, shared, b'secret', b'')
    key, nonce = _labeled_expand(_SUITE, secret, b'key', context, 32), _labeled_expand(_SUITE, secret, b'base_nonce', context, 12)
    return AESGCM(key).decrypt(nonce, ciphertext, b'')


def _ctr(key, iv, data):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    return Cipher(algorithms.AES(key), modes.CTR(iv)).decryptor().update(data)


def _mac(key, data, salt=b''):
    mac = hmac.new(key, salt, hashlib.sha256)
    mac.update(data)
    mac.update(struct.pack('<Q', len(salt)))
    return mac.digest()


class Lzfse:
    def __init__(self):
        lib = ctypes.CDLL('liblzfse.so.1')
        self.decode = lib.lzfse_decode_buffer
        self.decode.restype = ctypes.c_size_t
        self.decode.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p]
        lib.lzfse_decode_scratch_size.restype = ctypes.c_size_t
        self.scratch, self.local = lib.lzfse_decode_scratch_size(), threading.local()

    def __call__(self, data, size):
        local = self.local
        if getattr(local, 'size', 0) < size + 1:
            local.out, local.size = ctypes.create_string_buffer(size + 1), size + 1
            local.scratch = ctypes.create_string_buffer(self.scratch)
        if self.decode(local.out, size + 1, data, len(data), local.scratch) != size:
            raise Invalid('a compressed part has the wrong size')
        return ctypes.string_at(local.out, size)


def kernelcache(remote_bytes, size):
    """The kernel collection inside an IM4P (its payload is one LZFSE stream)."""
    at, end = remote_bytes.find(b'bvx2'), remote_bytes.rfind(b'bvx$')
    if remote_bytes[:1] != b'0' or b'IM4P' not in remote_bytes[:64] or not 0 < at < end:
        raise Invalid('not a kernel of an IPSW')
    return Lzfse()(remote_bytes[at:end + 4], size)


def ready():
    """Everything this needs from elsewhere, tried before anything is written."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    try:
        hpke_open(key, point, bytes(48))
    except Exception as error:
        if type(error).__name__ != 'InvalidTag':
            raise
    if len(_ctr(bytes(32), bytes(16), bytes(16))) != 16:
        raise Invalid('the decryption does not work')
    Lzfse()


class Archive:
    """Read a profile 1 archive in order. Save state between clusters to resume with a new archive."""

    def __init__(self, stream, total, key=None, workers=4):
        self.stream, self.total = stream, total
        magic, self.profile, size = struct.unpack('<4sII', stream.read(12))
        if magic != b'AEA1' or self.profile & 0xffffff != 1 or size > 1 << 20:
            raise Invalid('not an Apple Encrypted Archive of the known kind')
        auth = stream.read(size)
        key = key or self._key(auth)
        salt = stream.read(32)
        self.main = _hkdf(key, salt, b'AEA_AMK' + struct.pack('<I', self.profile), 32)
        root_mac, root_data, self.mac = stream.read(32), stream.read(48), stream.read(32)
        rk = _hkdf(self.main, b'', b'AEA_RHEK', 80)
        mac = hmac.new(rk[:32], self.mac, hashlib.sha256)
        mac.update(auth + root_data + struct.pack('<Q', 32 + len(auth)))
        if not hmac.compare_digest(mac.digest(), root_mac):
            raise Invalid('the archive cannot be opened with this key')
        self.size, encrypted, self.segment, self.per, self.kind, checksum = struct.unpack_from('<QQIIBB', _ctr(rk[32:64], rk[64:80], root_data))
        if encrypted != total or checksum not in (0, 1, 2) or self.kind not in b'-e' or not 0 < self.segment <= 1 << 28 or not 0 < self.per <= 1 << 18:
            raise Invalid('unsupported archive layout')
        self.entry, self.checksum = 8 + (0, 8, 32)[checksum], checksum
        self.cluster = self.done = 0
        self.at = 12 + len(auth) + 32 + 32 + 48 + 32
        self.lzfse, self.pool, self.workers = Lzfse(), ThreadPoolExecutor(workers), workers

    @staticmethod
    def _key(auth):
        from cryptography.hazmat.primitives import serialization
        values, at = {}, 0
        while at < len(auth):
            length = struct.unpack_from('<I', auth, at)[0]
            if length < 5 or at + length > len(auth):
                raise Invalid('damaged archive description')
            name, _, value = auth[at + 4:at + length].partition(b'\0')
            values[name.decode()] = value
            at += length
        url = official(values['com.apple.wkms.fcs-key-url'].decode())
        opener = urllib.request.build_opener(Redirect()).open

        def get():
            with opener(urllib.request.Request(url, headers={'Accept-Encoding': 'identity'}), timeout=60) as reply:
                return reply.read(1 << 16)
        key = serialization.load_pem_private_key(persistent(get), None)
        response = json.loads(values['com.apple.wkms.fcs-response'])
        return hpke_open(key, base64.b64decode(response['enc-request']), base64.b64decode(response['wrapped-key']))

    @property
    def state(self):
        return dict(cluster=self.cluster, done=self.done, at=self.at, mac=self.mac.hex())

    def go_on(self, state, stream):
        """Continue at STATE; STREAM starts at state['at'] of the archive."""
        self.cluster, self.done, self.at, self.mac, self.stream = state['cluster'], state['done'], state['at'], bytes.fromhex(state['mac']), stream

    def _segment(self, prk, index, data, size, mac, checksum, after):
        k = _expand(prk, b'AEA_SK' + struct.pack('<I', index), 80)
        if not hmac.compare_digest(_mac(k[:32], data), mac):
            raise Invalid('a part of the archive is damaged')
        plain = _ctr(k[32:64], k[64:80], data)
        if len(data) != size:
            if self.kind != ord('e'):
                raise Invalid('a part of the archive has the wrong size')
            plain = self.lzfse(plain, size)
        if self.checksum == 2 and hashlib.sha256(plain).digest() != checksum:
            raise Invalid('a part of the archive has the wrong checksum')
        return after(plain)

    def clusters(self, after):
        """For every cluster: run after(offset, plain bytes) for its segments on the pool, wait for them, then yield."""
        while self.done < self.size:
            ck = _hkdf(self.main, b'', b'AEA_CK' + struct.pack('<I', self.cluster), 32)
            material = _hkdf(ck, b'', b'AEA_CHEK', 80)
            headers, macs = self.stream.read(self.entry * self.per), self.stream.read(32 + 32 * self.per)
            if len(macs) != 32 + 32 * self.per or not hmac.compare_digest(_mac(material[:32], headers, macs), self.mac):
                raise Invalid('the archive is damaged or cut off')
            self.at += len(headers) + len(macs)
            headers, prk = _ctr(material[32:64], material[64:80], headers), _extract(b'', ck)
            jobs, offset = deque(), self.done
            try:
                for index in range(self.per):
                    size, packed = struct.unpack_from('<II', headers, index * self.entry)
                    if size != min(self.segment, self.size - offset) or packed > self.segment or bool(size) != bool(packed):
                        raise Invalid('a part of the archive has the wrong size')
                    if not size:
                        continue
                    data = self.stream.read(packed)
                    if len(data) != packed:
                        raise Invalid('the archive is cut off')
                    self.at += packed
                    jobs.append(self.pool.submit(self._segment, prk, index, data, size, macs[32 + 32 * index:64 + 32 * index],
                                                 headers[index * self.entry + 8:(index + 1) * self.entry], lambda plain, at=offset: after(at, plain)))
                    offset += size
                    while len(jobs) > 3 * self.workers:
                        jobs.popleft().result()
                while jobs:
                    jobs.popleft().result()
            except BaseException:
                # No segment may outlive the stream or the partition fd. Joining the
                # pool also covers an interrupted result() on an already popped job.
                self.pool.shutdown(wait=True, cancel_futures=True)
                raise
            self.mac, self.done = macs[:32], offset
            self.cluster += 1
            yield
        rest = self.stream.read(self.total - self.at)
        if not hmac.compare_digest(hmac.digest(_hkdf(self.main, b'', b'AEA_PAK', 80)[:32], rest, 'sha256'), self.mac):
            raise Invalid('the end of the archive is damaged')
