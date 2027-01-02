#!/usr/bin/env python3
"""Run repository-only host regressions with Python 3.13 on Linux or Windows."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

# Each name belongs to exactly one group. MinGW runs the same models without sanitizers.
PORTABLE = {
    "Python": ("bootlog-period", "build-args", "input-boost", "installer-ci", "installer-recovery", "installer-verify", "low-memory", "mac-build-cache", "pack-range", "tm512", "xnu-series"),
    "CC": ("gpu-hfi", "gpu-levels", "location-fallback", "sched-topology", "status", "thermal-map", "touch-charger", "usb-log", "wifi-scan"),
    "CXX": ("backlight-curve", "copy-wait", "cpufreq-idle", "diagnostics", "gpu-feedback", "gpu-sched-stats", "gpu-watchdog", "metal-driver", "refresh", "screen-off-policy", "sheng-dp-pipe-host", "telemetry-sync", "touch-doze", "usb-dock", "usb-host", "wifi-sleep"),
    "CC + CXX": ("audio-safety", "heat-limit", "l3-sleep-power", "power-mode", "sleep-diagnostics", "sheng-dp-host"),
    "C / C++ host models": (
        "charge-auth", "cpu-log", "login-first", "login-log", "memory-speed",
        "wifi-address", "wifi-published-address", "wifi-reorder",
    ),
    "C / C++ simulations": (
        "audio-volume", "battery-reserve", "crash-report-log", "sleep", "wifi-recovery",
        "fairplay-identity-host", "start-menu", "start-touch", "boot-screen", "keyboard",
    ),
}
LINUX = {"POSIX shell and sanitizers": ("frame-times",)}
EXTERNAL = {
    "audio-latency": "macOS xcrun, CoreFoundation, IOKit and CoreAudio",
    "audio-storage": "macOS xcrun, CoreFoundation, IOKit and CoreAudio",
    "gpu-core": "POSIX mmap, UniXNU GPU core (--unixnu), C and C++23",
    "installer": "UniXNU RamBlock, clang++, libssl-dev, mtools and dosfstools",
    "installer-vm": "AArch64 QEMU, UniXNU, installer image, UI and font",
    "liuqin": "prepared uefi-sheng overlay, generated DTB and fdtget",
    "securetoken": "UniXNU AppleKeyStoreState sources, C++20 and OpenSSL",
    "start-stage": "qemu-system-aarch64, clang, ld.lld, llvm-objcopy and dtc",
    "update-flow": "macOS MiPadTools test binary, QEMU and start-stage tools",
    "wifi-awdl-host": "Ath12kWifi/include/nw_abi.h via WifiAwdlCore.h",
    "wifi-control": "Ath12kWifi sources and shim, patch and clang",
}


def check_inventory():
    names = [name for groups in (PORTABLE, LINUX) for group in groups.values() for name in group]
    names.extend(EXTERNAL)
    actual = {p.stem.removeprefix("check-") for p in SCRIPTS.glob("check-*.py")}
    for problem, items in (("unclassified", actual - set(names)), ("missing", set(names) - actual),
                           ("duplicate", {name for name in names if names.count(name) > 1})):
        if items:
            raise SystemExit(f"{problem} checks: {', '.join(sorted(items))}")


def environment(folder):
    env = dict(os.environ, PYTHONUTF8="1")
    env.pop("PYTHONOPTIMIZE", None)
    for key, default in (("CC", "gcc"), ("CXX", "g++")):
        compiler = shutil.which(env.get(key) or default)
        if not compiler:
            raise SystemExit(f"Missing {key}: {env.get(key) or default}")
        env[key] = compiler
        if os.name == "nt":
            env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]
        else:
            # Some tests pass only the compiler executable, ignoring CFLAGS.
            env["HOST_" + key] = compiler
            wrapper = folder / key
            wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(compiler)} -fsanitize=address,undefined "$@"\n')
            wrapper.chmod(0o755)
            env[key] = str(wrapper)
    if os.name != "nt":
        for tool in ("cc", "c++", "clang", "clang++"):
            if not shutil.which(tool):
                raise SystemExit(f"Missing {tool}")
        env["UBSAN_OPTIONS"] = "halt_on_error=1"
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="validate and list checks without running them")
    args = parser.parse_args()
    check_inventory()
    if not (sys.platform.startswith("linux") or os.name == "nt"):
        parser.error("supported hosts: Linux and Windows MinGW")
    groups = list(PORTABLE.items())
    skipped = EXTERNAL.copy()
    if os.name == "nt":
        for group, names in LINUX.items():
            skipped.update(dict.fromkeys(names, f"Linux only ({group}, requires ASan/UBSan)"))
    else:
        groups.extend(LINUX.items())
    for name, reason in sorted(skipped.items()):
        print(f"SKIP check-{name}.py: {reason}")

    failed = []
    total = 0
    with tempfile.TemporaryDirectory(prefix="host-checks-") as directory:
        env = None if args.list else environment(Path(directory))
        for group, names in groups:
            for name in names:
                script = f"check-{name}.py"
                total += 1
                print(f"{'LIST' if args.list else 'RUN'} {script} [{group}]", flush=True)
                if args.list:
                    continue
                # ctypes loads the charger model into Python. Its own UBSan flags
                # work without injecting an ASan runtime into the interpreter.
                child = env
                if name == "charge-auth" and "HOST_CC" in env:
                    child = dict(env, CC=env["HOST_CC"])
                result = subprocess.run([sys.executable, "-B", SCRIPTS / script], cwd=ROOT, env=child)
                if result.returncode:
                    failed.append(script)
                    print(f"FAIL {script} (exit {result.returncode})")
                else:
                    print(f"PASS {script}")
    print(f"{total - len(failed)} {'selected' if args.list else 'passed'}, {len(skipped)} skipped, {len(failed)} failed")
    if failed:
        raise SystemExit("Failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
