#!/usr/bin/env python3
"""Check BootLog's diagnostic scans and periodic UFS write policy without booting the device."""

import re
from pathlib import Path

source = (Path(__file__).resolve().parents[1] / "package/BootLog.c").read_text("utf-8")
source = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
for name, value in (("LogPeriodMs", 2000), ("LogSteadyUptimeS", 180),
                    ("LogSteadyPeriodMs", 15000)):
    if not re.search(rf"\b{name}\s*=\s*{value}\s*[,}}]", source):
        raise SystemExit(f"Expected {name} = {value}")

compose = re.search(r"^static size_t compose\([^)]*\)\s*\{.*?^}", source, re.M | re.S)
if not compose:
    raise SystemExit("Cannot locate compose()")
for probe in ("boot_stuck", "boot_kcpu"):
    guard = re.search(
        rf"\bif\s*\(\s*log_diag_on\s*&&\s*&{probe}_scan\s*&&\s*&{probe}_rows\s*\)"
        r"\s*\{([^{}]*)}", compose.group())
    for suffix in ("scan", "rows"):
        call = rf"\b{probe}_{suffix}\s*\("
        if not guard or not re.search(call, guard[1]) or len(re.findall(call, compose.group())) != 1:
            raise SystemExit(f"Expected one diagnostic-only {probe}_{suffix} call in compose()")

writer = re.search(r"^static void writer\([^)]*\)\s*\{.*?^}", source, re.M | re.S)
if not writer:
    raise SystemExit("Cannot locate writer()")


diag_init = re.search(r"\blog_diag_on\s*=\s*diag\s*==\s*1\s*;", writer.group())
watch = re.search(r"\bif\s*\(\s*diag\s*==\s*1\s*\)\s*round_watch_start\s*\(\s*\)\s*;", writer.group())
if not diag_init or not watch or watch.start() < diag_init.end() or \
        len(re.findall(r"\bround_watch_start\s*\(", writer.group())) != 1:
    raise SystemExit("Expected one diagnostic-only round_watch_start() after log_diag_on initialization")


def check(label, expected):
    pattern = r"\s*".join(map(re.escape, expected.split()))
    if not re.search(pattern, writer.group()):
        raise SystemExit(f"Unexpected {label} in writer()")


check("boot argument or lower clamp", """
    uint32_t steady_ms = LogSteadyPeriodMs ;
    if ( PE_parse_boot_argn ( "log-steady-ms" , & steady_ms , sizeof steady_ms )
         && steady_ms < LogPeriodMs )
        steady_ms = LogPeriodMs ;
""")
check("steady-state guard or sleep interval", """
    uint32_t sleep_ms = LogPeriodMs ;
    if ( now > LogSteadyUptimeS && ! boot_log_panicked && ok && ! errors && diag != 1 &&
         ( ! autoreset || now + 35 < autoreset ) ) {
        sleep_ms = steady_ms ;
    }
    IOSleep ( sleep_ms ) ;
""")
print("BootLog period checks passed")
