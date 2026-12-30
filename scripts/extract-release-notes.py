#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Extract Markdown release notes for a version from CHANGELOG.md with git/input fallbacks."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys


def strip_v(ver: str) -> str:
    return ver[1:] if ver.startswith(("v", "V")) else ver


def extract_section(changelog_text: str, version: str) -> str:
    """Return the body of the `## <version>` section from CHANGELOG.md, or '' if absent."""
    target = strip_v(version.strip())
    if not target:
        return ""
    lines = changelog_text.splitlines()
    collecting = False
    collected: list[str] = []
    heading_re = re.compile(r"^##\s+(.+?)\s*$")
    for line in lines:
        m = heading_re.match(line)
        if m:
            if collecting:
                break
            raw_title = m.group(1).strip()
            # Accept "## 0.2.7-clozya", "## v0.2.7-clozya", or "## 0.2.7-clozya (2026-12-30)"
            token = raw_title.split()[0].strip("[]()")
            if strip_v(token) == target:
                collecting = True
            continue
        if collecting:
            collected.append(line)
    return "\n".join(collected).strip()


def git_commit_bullets(repo_dir: pathlib.Path, current_version: str, limit: int = 20) -> str:
    """Collect recent non-merge commit subjects since the previous tag."""
    try:
        tags_out = subprocess.check_output(
            ["git", "-C", str(repo_dir), "tag", "--sort=-creatordate"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        tags = [t.strip() for t in tags_out.splitlines() if t.strip() and t.strip() != current_version]
        rev_range = f"{tags[0]}..HEAD" if tags else "HEAD"
        log_out = subprocess.check_output(
            ["git", "-C", str(repo_dir), "log", rev_range, "--no-merges", f"-n{limit}", "--pretty=format:- %s"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return log_out
    except (OSError, subprocess.CalledProcessError):
        return ""


def summarize(markdown_notes: str, fallback: str, max_len: int = 180) -> str:
    """Produce a concise 1-2 line summary for the tablet installer screen."""
    bullets: list[str] = []
    for raw in markdown_notes.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        line = re.sub(r"`([^`]+)`", r"\1", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        if line:
            bullets.append(line)
        if len(bullets) >= 3:
            break
    text = "；".join(bullets) if bullets else fallback.strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip("；;，, ") + "…"
    return text or "TM512 installer build"


def resolve_notes(
    changelog_path: pathlib.Path | None,
    version: str,
    fallback_changes: str,
    repo_dir: pathlib.Path | None,
) -> tuple[str, str]:
    section = ""
    if changelog_path and changelog_path.is_file():
        section = extract_section(changelog_path.read_text(encoding="utf-8"), version)

    fb = fallback_changes.strip()
    if section:
        notes = section
        if fb and fb not in section and fb != "TM512 installer build":
            notes = f"{fb}\n\n{section}"
    else:
        parts: list[str] = []
        if fb:
            parts.append(fb)
        if repo_dir is not None:
            commits = git_commit_bullets(repo_dir, version)
            if commits:
                parts.append(commits)
        notes = "\n\n".join(parts).strip() or "TM512 installer build"

    summary = summarize(notes, fb or "TM512 installer build")
    return notes, summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract release notes for GitHub, CNB, and installer.json.")
    parser.add_argument("--version", required=True, help="Release version / tag, e.g. 0.2.7-clozya")
    parser.add_argument("--changelog", type=pathlib.Path, default=pathlib.Path("CHANGELOG.md"))
    parser.add_argument("--fallback-changes", default="", help="Optional short changes input")
    parser.add_argument("--repo", type=pathlib.Path, default=pathlib.Path("."), help="Git repo for commit fallback")
    parser.add_argument("--out-notes", type=pathlib.Path, help="Write full Markdown notes to this file")
    parser.add_argument("--out-summary", type=pathlib.Path, help="Write short summary to this file")
    parser.add_argument("--inject-json", type=pathlib.Path, help="Inject `notes` field into installer.json")
    args = parser.parse_args()

    notes, summary = resolve_notes(args.changelog, args.version, args.fallback_changes, args.repo)

    if args.out_notes:
        args.out_notes.parent.mkdir(parents=True, exist_ok=True)
        args.out_notes.write_text(notes + "\n", encoding="utf-8")
    if args.out_summary:
        args.out_summary.parent.mkdir(parents=True, exist_ok=True)
        args.out_summary.write_text(summary, encoding="utf-8")
    if args.inject_json:
        meta = json.loads(args.inject_json.read_text(encoding="utf-8"))
        meta["notes"] = notes
        if not meta.get("changes"):
            meta["changes"] = summary
        args.inject_json.write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    if not args.out_notes and not args.out_summary and not args.inject_json:
        print(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
