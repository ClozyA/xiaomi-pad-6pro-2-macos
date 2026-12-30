#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Sync a GitHub release (metadata + assets) to a CNB (cnb.cool) repository."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.cnb.cool"


def api_request(
    method: str,
    url: str,
    token: str,
    payload: dict | None = None,
) -> tuple[int, bytes]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def ensure_release(
    repo: str,
    token: str,
    tag: str,
    name: str,
    body: str,
    prerelease: bool,
    make_latest: bool,
) -> str:
    tag_q = urllib.parse.quote(tag, safe="")
    get_url = f"{API_BASE}/{repo}/-/releases/tags/{tag_q}"
    status, raw = api_request("GET", get_url, token)
    if status == 200:
        rel = json.loads(raw.decode("utf-8"))
        release_id = str(rel["id"])
        print(f"Found existing CNB release for tag {tag}: id={release_id}")
        patch_url = f"{API_BASE}/{repo}/-/releases/{release_id}"
        p_status, p_raw = api_request(
            "PATCH",
            patch_url,
            token,
            {
                "name": name or tag,
                "body": body,
                "prerelease": prerelease,
                "make_latest": "true" if make_latest else "false",
            },
        )
        if p_status not in (200, 201, 204):
            print(f"warning: PATCH release returned {p_status}: {p_raw.decode('utf-8', 'replace')}", file=sys.stderr)
        return release_id

    if status != 404:
        raise RuntimeError(f"GET {get_url} failed ({status}): {raw.decode('utf-8', 'replace')}")

    create_url = f"{API_BASE}/{repo}/-/releases"
    c_status, c_raw = api_request(
        "POST",
        create_url,
        token,
        {
            "tag_name": tag,
            "name": name or tag,
            "body": body,
            "draft": False,
            "prerelease": prerelease,
            "make_latest": "true" if make_latest else "false",
        },
    )
    if c_status not in (200, 201):
        raise RuntimeError(f"POST {create_url} failed ({c_status}): {c_raw.decode('utf-8', 'replace')}")
    rel = json.loads(c_raw.decode("utf-8"))
    release_id = str(rel["id"])
    print(f"Created CNB release for tag {tag}: id={release_id}")
    return release_id


def upload_asset(repo: str, token: str, release_id: str, file_path: pathlib.Path) -> None:
    size = file_path.stat().st_size
    req_url = f"{API_BASE}/{repo}/-/releases/{release_id}/asset-upload-url"
    status, raw = api_request(
        "POST",
        req_url,
        token,
        {
            "asset_name": file_path.name,
            "size": size,
            "overwrite": True,
        },
    )
    if status not in (200, 201):
        raise RuntimeError(
            f"asset-upload-url for {file_path.name} failed ({status}): {raw.decode('utf-8', 'replace')}"
        )
    info = json.loads(raw.decode("utf-8"))
    upload_url = info["upload_url"]
    verify_url = info["verify_url"]
    if verify_url.startswith("/"):
        verify_url = API_BASE + verify_url

    print(f"Uploading {file_path.name} ({size} bytes) to CNB...")
    with file_path.open("rb") as fh:
        put_req = urllib.request.Request(
            upload_url,
            data=fh,
            headers={
                "Content-Type": "application/octet-stream",
                "Content-Length": str(size),
            },
            method="PUT",
        )
        with urllib.request.urlopen(put_req, timeout=600) as put_resp:
            if put_resp.status not in (200, 201, 204):
                raise RuntimeError(f"PUT upload failed for {file_path.name}: HTTP {put_resp.status}")

    v_status, v_raw = api_request("POST", verify_url, token)
    if v_status not in (200, 201, 204):
        raise RuntimeError(
            f"verify_url for {file_path.name} failed ({v_status}): {v_raw.decode('utf-8', 'replace')}"
        )
    print(f"Uploaded and verified {file_path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync a release and its assets to CNB.")
    parser.add_argument("--repo", required=True, help="CNB repo slug, e.g. ClozyAA/xiaomi-pad-6pro-2-macos")
    parser.add_argument("--tag", required=True, help="Release tag name")
    parser.add_argument("--name", default="", help="Release title")
    parser.add_argument("--body-file", type=pathlib.Path, help="Path to release notes file")
    parser.add_argument("--prerelease", action="store_true", help="Mark release as prerelease")
    parser.add_argument("--not-latest", action="store_true", help="Do not mark release as latest")
    parser.add_argument("--assets-dir", type=pathlib.Path, help="Directory of release assets to upload")
    args = parser.parse_args()

    token = os.environ.get("CNB_TOKEN", "").strip()
    if not token:
        print("error: CNB_TOKEN environment variable is required", file=sys.stderr)
        return 1

    body = args.body_file.read_text(encoding="utf-8") if args.body_file and args.body_file.exists() else ""
    release_id = ensure_release(
        repo=args.repo,
        token=token,
        tag=args.tag,
        name=args.name,
        body=body,
        prerelease=args.prerelease,
        make_latest=not args.not_latest,
    )

    if args.assets_dir and args.assets_dir.is_dir():
        for asset in sorted(args.assets_dir.iterdir()):
            if asset.is_file():
                upload_asset(args.repo, token, release_id, asset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
