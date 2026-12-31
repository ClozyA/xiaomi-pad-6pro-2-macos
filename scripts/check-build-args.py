"""Check release and debug kernel defaults without running the macOS build."""

import re
import shutil
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_release(source, args):
    if "touch-doze" in (args if isinstance(args, str) else " ".join(args)):
        raise SystemExit(f"{source}: touch-doze must remain opt-in")
    if "thermal-ms=" in str(args) or "diag=1" in str(args):
        raise SystemExit(f"{source}: unexpected thermal diagnostics")
    for flag in ("usb=4", "exec-log=1"):
        if flag in args:
            raise SystemExit(f"{source}: unexpected debug default {flag}")


def body(script, name):
    # Top-level functions in build-mac.sh end with an unindented brace.
    match = re.search(rf"^{name}\(\) \{{[^\n]*\n(.*?)^}}$", script, re.M | re.S)
    if not match:
        raise SystemExit(f"Cannot locate {name}()")
    return re.sub(r"(?m)[ \t]*#.*$", "", match[1].replace("\\\n", ""))


def check_debug_args(boot, pack):
    # Run only the argument selection and package calls. No image or build tools are needed.
    selection = boot[boot.index("  local arg has_usb="):]
    selection = selection[:selection.index("\n", selection.index("  package "))]
    release, = re.findall(r"(?m)^  package .+$", pack)
    if release.strip() != 'package "$P/seed/seed.dbr" 0000000000000002':
        raise SystemExit("pack(): unexpected release arguments")

    required = ('local arg has_usb=0 has_log=0', 'for arg in "$@"; do', 'case "$arg" in',
                'usb=*) has_usb=1 ;;', 'exec-log=*) has_log=1 ;;',
                '(( has_usb )) || set -- usb=4 "$@"', '(( has_log )) || set -- "$@" exec-log=1')
    if not all(line in selection for line in required) or not selection.endswith(' "$@"'):
        raise SystemExit("boot(): expected conditional debug defaults and argument forwarding")

    bash = shutil.which("bash")
    cases = [
        ([], ["usb=4", "exec-log=1"]),
        (["usb=1"], ["usb=1", "exec-log=1"]),
        (["exec-log=0"], ["usb=4", "exec-log=0"]),
        (["usb=1", "exec-log=0"], ["usb=1", "exec-log=0"]),
        (["usb-host=1", "tag=two words", "no-exec-log=0"],
         ["usb=4", "usb-host=1", "tag=two words", "no-exec-log=0", "exec-log=1"]),
    ]
    for args, expected in cases:
        keys = {arg.partition("=")[0] for arg in args if "=" in arg}
        actual = args.copy()
        if "usb" not in keys:
            actual.insert(0, "usb=4")
        if "exec-log" not in keys:
            actual.append("exec-log=1")
        if actual != expected:
            raise SystemExit(f"debug arguments: {actual} != {expected}")
    if not bash:
        print("SKIP: Bash unavailable, checked Python cases and shell source")
        return

    harness = r"""
set -eu
SEED=seed CHIP=/dev/null P=pack
package() { shift 2; for arg in "$@"; do printf '%s\n' "$arg"; done; }
"""
    for code, args, expected in [(selection, a, e) for a, e in cases] + [(release, [], [])]:
        script = harness + "run() {\n" + code + '\n}\nrun "$@"\n'
        result = subprocess.run([bash, "-c", script, "test", *args], check=True, capture_output=True, text=True)
        if result.stdout.splitlines() != expected:
            raise SystemExit(f"package arguments for {args}: {result.stdout!r}, expected {expected}")
    print("PASS: Bash debug overrides and release package call")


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
    if any(a.partition("=")[0] in ("dpu", "panel-hz", "tm-dsi") for a in args):
        raise SystemExit("board.toml: unexpected panel override or DPU probe")
    policy = (ROOT / "package/BootWatchdogPolicy.c").read_text(encoding="utf-8")
    if "thermal=1 thermal-level=1" not in policy or "thermal-ms=" in policy or "diag=1" in policy:
        raise SystemExit("macOS must retain protection without a default diagnostic sampler")
    hide, = re.findall(r' vmm-hide=([^" ]+)', policy)
    if len(hide.encode("ascii")) > 255 or not {"Weather", "WeatherWidget", "locationd", "AppleIDSettings"} <= set(hide.split(",")):
        raise SystemExit("vmm-hide: missing Weather/location processes or exceeds the kernel's 255 bytes")
    print(f"PASS: vmm-hide includes Weather, WeatherWidget, locationd and AppleIDSettings ({len(hide)}/255 bytes)")

    script = (ROOT / "scripts/build-mac.sh").read_text(encoding="utf-8")
    check_release("package()", body(script, "package"))
    pack = body(script, "pack")
    check_release("pack()", pack)
    if 'for arg in "$@"; do args+=(--kernel-arg "$arg"); done' not in body(script, "package"):
        raise SystemExit("package(): kernel overrides no longer forwarded")
    if re.search(r'\b(?:vsync(?:-fixed)?|panel-hz|dpu(?:-scanout)?)=', pack + body(script, "package") + body(script, "boot")):
        raise SystemExit("build-mac.sh must inherit display defaults")
    check_debug_args(body(script, "boot"), pack)
    print("PASS: pack inherits usb=1; boot supplies overridable debug defaults")


if __name__ == "__main__":
    main()
