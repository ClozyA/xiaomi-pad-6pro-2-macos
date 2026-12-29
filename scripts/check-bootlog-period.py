#!/usr/bin/env python3
"""Check BootLog's periodic UFS write policy without booting the device."""

import re
from pathlib import Path

source = (Path(__file__).resolve().parents[1] / "package/BootLog.c").read_text("utf-8")
source = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
for name, value in (("LogPeriodMs", 2000), ("LogSteadyUptimeS", 180),
                    ("LogSteadyPeriodMs", 15000)):
    if not re.search(rf"\b{name}\s*=\s*{value}\s*[,}}]", source):
        raise SystemExit(f"Expected {name} = {value}")

writer = re.search(r"^static void writer\([^)]*\)\s*\{.*?^}", source, re.M | re.S)
if not writer:
    raise SystemExit("Cannot locate writer()")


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
