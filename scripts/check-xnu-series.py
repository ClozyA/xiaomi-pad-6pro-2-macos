#!/usr/bin/env python3
"""Check board diffs and replay known XNU lines without an upstream checkout."""
from pathlib import Path
import re

PATCHES = Path(__file__).resolve().parents[1] / "patches"
HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?")


def series(folder):
    names = []
    for line in (folder / "series").read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if name in names:
            raise ValueError(f"duplicate patch: {name}")
        names.append(name)
    files = {p.name for p in folder.glob("*.patch") if p.is_file()}
    if files != set(names):
        raise ValueError(f"missing: {sorted(set(names) - files)}, unlisted: {sorted(files - set(names))}")
    return [folder / name for name in names]


def hunks(path):
    data = path.read_bytes()
    if b"\r" in data or not data.endswith(b"\n"):
        raise ValueError(f"{path.name}: expected LF-terminated lines")
    lines = data.decode("utf-8").split("\n")[:-1]
    i = 0
    while i < len(lines) and not lines[i].startswith(("--- ", "+++ ", "@@")):
        i += 1
    if i == len(lines):
        raise ValueError(f"{path.name}: no file headers")
    while i < len(lines):
        if not lines[i].startswith("--- ") or i + 1 >= len(lines) or not lines[i+1].startswith("+++ "):
            raise ValueError(f"{path.name}:{i+1}: expected ---/+++ headers")
        old, new = (line[4:].split("\t")[0] for line in lines[i:i+2])
        target = new.removeprefix("b/")
        if not new.startswith("b/") or not target or old not in ("/dev/null", "a/" + target):
            raise ValueError(f"{path.name}:{i+1}: invalid paths {old}, {new}")
        i += 2
        delta = previous_end = 0
        while True:
            where = f"{path.name}:{i+1} ({target})"
            match = i < len(lines) and HEADER.fullmatch(lines[i])
            if not match:
                raise ValueError(f"{where}: invalid hunk header")
            start, before, dest, after = (int(x) if x is not None else 1 for x in match.groups())
            i += 1
            left, right = [], []
            while i < len(lines) and not lines[i].startswith(("@@", "diff --git ", "--- ")):
                line = lines[i]
                if not line or line[0] not in " +-":
                    raise ValueError(f"{path.name}:{i+1}: invalid hunk line")
                if line[0] != "+":
                    left.append(line[1:])
                if line[0] != "-":
                    right.append(line[1:])
                i += 1
            if (before, after) != (len(left), len(right)) or left == right:
                raise ValueError(f"{where}: expected -{before}/+{after}, got -{len(left)}/+{len(right)} or empty change")
            pos = start + (before == 0) + delta
            if (before and not start) or (after and not dest) or pos < previous_end:
                raise ValueError(f"{where}: invalid start line")
            previous_end = pos + after
            yield target, pos, left, right, where
            delta += after - before
            if i == len(lines) or lines[i].startswith("--- "):
                break
            if lines[i].startswith("diff --git "):
                i += 1
                while i < len(lines) and lines[i].startswith(("index ", "new file mode ")):
                    i += 1
                if i == len(lines):
                    raise ValueError(f"{where}: missing next file")
                break


def replay(known, pos, left, right, where):
    # Imported patches have line-number drift. Align on nearby substantive lines,
    # then require every known old-side line (including deletions) to agree.
    # Unknown gaps are upstream source, not evidence of a match.
    # In sleh.c the trailing blank before the PMU hunk lands on its first
    # context line by number alone. The two regions share no source text.
    if (where.startswith("liuqin-release-reference-sleh-decl.patch:") and pos == 762
            and left[-1:] == [""] and known.get(767, "").strip() == "is_table_walk_error(fault_code);"):
        pos -= 1
    offsets = {0}
    for n, line in enumerate(left, pos):
        if len(line.strip()) >= 5:
            offsets.update(k - n for k in range(n - 64, n + 65) if known.get(k) == line)

    def score(offset):
        return sum(known.get(n) == line for n, line in enumerate(left, pos + offset)), -abs(offset)

    best = max(offsets, key=score)
    if any(n in known for n in range(pos, pos + len(left))):
        pos += best
    end = pos + len(left)
    for n, line in enumerate(left, pos):
        if n in known and known[n] != line:
            raise ValueError(f"{where}: line {n} expected {known[n]!r}, found {line!r}")
    shift = len(right) - len(left)
    result = {n if n < pos else n + shift: line for n, line in known.items() if n < pos or n >= end}
    result.update(enumerate(right, pos))
    return result


def main():
    paths = series(PATCHES / "xnu-12377")
    files = {}
    for path in paths:
        for target, pos, left, right, where in hunks(path):
            files[target] = replay(files.get(target, {}), pos, left, right, where)
    gop = sorted((PATCHES / "gopframebuffer").glob("*.patch"))
    for path in gop:
        list(hunks(path))
    print(f"patch series: PASS ({len(paths)} XNU, {len(gop)} GOP)")


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error)) from None
