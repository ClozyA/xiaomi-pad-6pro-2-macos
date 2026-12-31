#!/usr/bin/env python3
"""Check TM512 pack provenance and published installer manifests."""
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z._-]+)?')


def inputs_digest(tree):
    # Git object IDs include the content, independent of checkout EOL and generated files.
    inputs = hashlib.sha256()
    for entry in tree.split(b'\0'):
        if not entry:
            continue
        path = entry.split(b'\t', 1)[1]
        if path.startswith((b'docs/', b'reports/', b'userland/metal/tests/', b'scripts/check-')):
            continue
        if path in (b'AGENTS.md', b'CHANGELOG.md', b'README.md', b'porting.toml'):
            continue
        inputs.update(entry + b'\0')
    return inputs.hexdigest()


def provenance(pack, version):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT)

    manifest = pack.read_bytes()
    if json.loads(manifest).get('version') != version:
        raise ValueError('pack.json version mismatch')
    return dict(source_commit=git('rev-parse', 'HEAD').decode().strip(),
                unixnu_lock_sha256=hashlib.sha256(git('show', 'HEAD:unixnu.lock')).hexdigest(),
                inputs_sha256=inputs_digest(git('ls-tree', '-rz', 'HEAD')),
                pack_json_sha256=hashlib.sha256(manifest).hexdigest(),
                version=version)


def check_pack(stage, version, write):
    record = stage / 'pack-source.json'
    expected = provenance(stage / 'pack' / version / 'pack.json', version)
    if write:
        record.write_text(json.dumps(expected, indent=2) + '\n', encoding='utf-8')
    if not record.is_file():
        raise ValueError('missing pack-source.json; rebuild without pack_run_id')
    actual = json.loads(record.read_bytes())
    source = actual.get('source_commit')
    if not isinstance(source, str) or not re.fullmatch('[0-9a-f]{40}', source):
        raise ValueError('invalid pack source_commit')
    print(f'Pack source {source}, installer source {expected["source_commit"]}')
    for key, value in expected.items():
        if key != 'source_commit' and actual.get(key) != value:
            raise ValueError(f'pack {key} mismatch; rebuild without pack_run_id')


def identity(raw):
    data = json.loads(raw)
    version, size, sha = data['version'], data['size'], data['sha256']
    if not VERSION.fullmatch(version):
        raise ValueError('invalid installer version')
    if type(size) is not int or size <= 0 or not re.fullmatch('[0-9a-f]{64}', sha):
        raise ValueError('invalid installer size or SHA-256')
    return version, size, sha


def verify_releases(dist, version, summary):
    expected = identity((dist / 'installer.json').read_bytes())
    if expected[0] != version:
        raise ValueError('local installer version mismatch')
    bases = {
        'GitHub': f"https://github.com/{os.environ['GITHUB_REPOSITORY']}",
        'CNB': f"https://cnb.cool/{os.environ['CNB_REPO']}/-",
    }
    summary.write('### installer.json\n\n| Platform | Result | Version | Bytes | SHA-256 |\n'
                  '|---|---|---|---|---|\n')
    failed = []
    for platform, base in bases.items():
        url = f'{base}/releases/download/{version}/installer.json'
        result = 'FAIL'
        observed = None
        for delay in (0, 3, 10):
            if delay:
                time.sleep(delay)
            try:
                with urllib.request.urlopen(url, timeout=30) as response:
                    observed = identity(response.read(1024 * 1024))
                if observed == expected:
                    result = 'PASS'
                    break
                print(f'{platform}: installer.json differs from local build')
            except (OSError, HTTPException, ValueError, TypeError, KeyError) as exc:
                print(f'{platform}: {exc}')
        if result != 'PASS':
            failed.append(platform)
        v, size, sha = observed or ('-', '-', '-')
        summary.write(f'| {platform} | {result} | {v} | {size} | `{sha}` |\n')
    if failed:
        raise ValueError(f"installer.json verification failed: {', '.join(failed)}")


if __name__ == '__main__':
    action, directory, version = sys.argv[1:]
    if not VERSION.fullmatch(version):
        raise SystemExit('invalid installer version')
    if action == 'verify-releases':
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            verify_releases(Path(directory), version, summary)
    elif action in ('write-pack', 'verify-pack'):
        check_pack(Path(directory), version, action == 'write-pack')
    else:
        raise SystemExit('unknown action')
