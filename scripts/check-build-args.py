"""Check release and debug kernel defaults without running the macOS build."""

import re
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_release(source, args):
    tokens = args.split() if isinstance(args, str) else args
    if any(a.partition("=")[0] == "usb-dp" for a in tokens):
        raise SystemExit(f"{source}: unexpected DisplayPort experiment")
    for flag in ("usb=4", "exec-log=1"):
        if flag in args:
            raise SystemExit(f"{source}: unexpected debug default {flag}")


def body(script, name):
    # Top-level functions in build-mac.sh end with an unindented brace.
    match = re.search(rf"^{name}\(\) \{{[^\n]*\n(.*?)^}}$", script, re.M | re.S)
    if not match:
        raise SystemExit(f"Cannot locate {name}()")
    return re.sub(r"(?m)[ \t]*#.*$", "", match[1].replace("\\\n", ""))


def debug_args(boot):
    # Execute the actual boot() with an isolated seed and stop at the package call.
    # UniXNU replaces board defaults, but retains every explicit --kernel-arg.
    bash = shutil.which("bash")
    if not bash:
        for part in ("debug_usb=usb=4", "debug_log=exec-log=1", '${debug_usb:+"$debug_usb"} ${debug_log:+"$debug_log"} "$@"'):
            if part not in boot:
                raise SystemExit(f"boot(): missing {part}")
        print("SKIP: execute debug argument checks (Bash unavailable)")
        return
    harness = r'''set -euo pipefail
SEED=dummy CHIP=dummy OUT=.
die() { echo "$@" >&2; exit 1; }
package() { shift 2; printf '%s\n' "$@"; exit 0; }
boot() {
''' + boot + '''
}
boot test "$@"
'''
    cases = [
        ([], ["usb=4", "exec-log=1"]),
        (["usb=1"], ["exec-log=1", "usb=1"]),
        (["exec-log=0"], ["usb=4", "exec-log=0"]),
        (["usb-dp=detect"], ["usb=4", "exec-log=1", "usb-dp=detect"]),
        (["usb-dp=mirror", "usb=1"], ["exec-log=1", "usb-dp=mirror", "usb=1"]),
        (["vsync=120"], ["usb=4", "exec-log=1", "vsync=120"]),
    ]
    for mode in ("detect", "aux", "pattern", "mirror"):
        args = ["usb=1", "exec-log=0", f"usb-dp={mode}"]
        cases.append((args, args))
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "dummy").write_text("test", encoding="ascii")
        for options, expected in cases:
            actual = subprocess.check_output([bash, "-c", harness, "check-boot", *options], cwd=folder, text=True).splitlines()
            if actual != expected:
                raise SystemExit(f"boot({options}): expected {expected}, got {actual}")


def main():
    board = tomllib.loads((ROOT / "board.toml").read_text(encoding="utf-8"))
    args = board["payload"]["kernel_args"]
    if [a for a in args if a.partition("=")[0] == "usb"] != ["usb=1"] or any(
            a.partition("=")[0] in ("usb-host", "usb-back") for a in args):
        raise SystemExit("board.toml: expected automatic usb=1 without forced roles")
    check_release("board.toml", args)
    for token in ("vsync=60", "vsync-fixed=1", "dpu-scanout=0"):
        if [a for a in args if a.partition("=")[0] == token.partition("=")[0]] != [token]:
            raise SystemExit(f"board.toml: expected exactly one {token}")
    if any(a.partition("=")[0] in ("dpu", "panel-hz") for a in args):
        raise SystemExit("board.toml: unexpected panel override or DPU probe")
    policy = (ROOT / "package/BootWatchdogPolicy.c").read_text(encoding="utf-8")
    hide, = re.findall(r' vmm-hide=([^" ]+)', policy)
    if len(hide.encode("ascii")) > 255 or not {"Weather", "WeatherWidget", "locationd"} <= set(hide.split(",")):
        raise SystemExit("vmm-hide: missing Weather/location processes or exceeds the kernel's 255 bytes")
    print(f"PASS: vmm-hide includes Weather, WeatherWidget and locationd ({len(hide)}/255 bytes)")

    script = (ROOT / "scripts/build-mac.sh").read_text(encoding="utf-8")
    check_release("package()", body(script, "package"))
    pack = body(script, "pack")
    check_release("pack()", pack)
    if 'for arg in "$@"; do args+=(--kernel-arg "$arg"); done' not in body(script, "package"):
        raise SystemExit("package(): kernel overrides no longer forwarded")
    if re.search(r'\b(?:vsync(?:-fixed)?|panel-hz|dpu(?:-scanout)?)=', pack + body(script, "package") + body(script, "boot")):
        raise SystemExit("build-mac.sh must inherit display defaults")
    if not re.search(r"(?m)^[ \t]*package[ \t]+\S", pack):
        raise SystemExit("pack(): missing package call")
    boot = body(script, "boot")
    debug_args(boot)
    print("PASS: pack inherits usb=1; boot supplies overridable debug defaults")


if __name__ == "__main__":
    main()
