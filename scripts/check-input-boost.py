#!/usr/bin/env python3
"""Check input boost defaults and boot argument overrides."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(source, function, variable, argument):
    code = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
    body = re.search(rf"\b{function}\s*\([^)]*\)\s*\{{(.*?)^\}}", code, re.M | re.S)
    assert body, f"Missing {function} definition"
    override = re.search(
        rf'\bPE_parse_boot_argn\s*\(\s*"{argument}"\s*,\s*&{variable}\s*,'
        rf'\s*sizeof\s*\(\s*{variable}\s*\)\s*\)\s*;',
        body[1],
    )
    assert override, f"Missing {argument} override"
    defaults = re.findall(rf"\b{variable}\s*=\s*([^,;]+)", body[1][:override.start()])
    assert [v.strip() for v in defaults] == ["300"], f"{function}: expected {variable} = 300"


cpu = (ROOT / "package/CpuFreqProbe.cpp").read_text(encoding="utf-8")
gpu = (ROOT / "drivers/LiuqinAdreno/PongAdrenoPlatform.cpp").read_text(encoding="utf-8")
check(cpu, "sheng_cpufreq_probe", "boostMs", "cpufreq-boost-ms")
check(gpu, "gpu_dcvs_loop", "boost_ms", "gpu-dcvs-boost-ms")
assert re.search(
    r"^//.*`cpufreq-boost-ms=<ms>` \(default 300, 0 = off\)", cpu, re.M
), "Update the CPU boost default in the header comment"
print("CPU and GPU input boost defaults: 300 ms")
