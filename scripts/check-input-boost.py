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
for source, name, duration in ((cpu, "cpufreq", "boostAbs"), (gpu, "gpu-dcvs", "boost_abs")):
    start = source.index("unsigned inputWake = 1;")
    arg = source.index(f'PE_parse_boot_argn("{name}-input-wake", &inputWake, sizeof(inputWake));', start)
    launch = source.index('PE_parse_boot_argn("app-boost", &launch, sizeof(launch));', arg)
    source.index('nanoseconds_to_absolutetime(1200000000ull, &window);', launch)
    length = 150 if name == "cpufreq" else 80
    source.index(f'nanoseconds_to_absolutetime({length}000000ull, &pulse);', launch)
    source.index(f"gInputWake.configure(inputWake, {duration}, launch ? window : 0, pulse);", launch)
    assert "gInputWake.notify();" in source
    assert "if (sheng_power_read_mode() != SHENG_PM_LOW_POWER) gInputWake.launch();" in source

for file, counter in (("HidInputProbe.cpp", "__atomic_fetch_add(&native_hid_input_events[event]"),
                      ("LiuqinKeyboard.cpp", "__atomic_fetch_add(&native_keyboard_input_count")):
    producer = (ROOT / "package" / file).read_text(encoding="utf-8")
    start = producer.index(counter)
    if file.startswith("Hid"):
        start = producer.index("if (event == 6) {", start)
    for hook in ("sheng_cpufreq_input_wake", "sheng_gpu_dcvs_input_wake"):
        producer.index(f"if ({hook}) {hook}();", start)

print("CPU and GPU input boost defaults: 300 ms")
