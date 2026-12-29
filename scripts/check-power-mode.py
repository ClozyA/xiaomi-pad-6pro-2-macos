#!/usr/bin/env python3
"""Host checks for thermal pressure, power policy defaults and effective caps."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "package"
WINDOWS = os.name == "nt"
CC = os.getenv("CC", "gcc" if WINDOWS else "cc")
CXX = os.getenv("CXX", "g++" if WINDOWS else "c++")
FLAGS = ["-I", str(PACKAGE), "-Wno-attributes"]
if not WINDOWS:
    FLAGS.append("-fsanitize=address,undefined")

THERMAL = r"""
#include <assert.h>
#include "ThermalLevel.h"

int main(void) {
    struct thermal_level_state s;
    thermal_level_init(&s);
    int32_t groups[THERMAL_GROUPS] = {0};
    groups[THERMAL_GROUP_CPU_D0] = 96000;
    groups[THERMAL_GROUP_GPU] = 111000;
    assert(thermal_level_step(&s, groups, 0, 0) == 0);
    assert(s.stale == 1 && s.rounds == 1);
    assert(thermal_level_step(&s, groups, 1, 1) == 3);
    assert(s.crossed[0] == 2 && s.crossed[3] == 3);
    for (unsigned n = 0; n < THERMAL_LEVEL_STALE_ROUNDS; ++n)
        assert(thermal_level_step(&s, groups, 1, 1) == 3);
    assert(s.stale == 2 && s.rounds == 2 + THERMAL_LEVEL_STALE_ROUNDS);
    assert(s.level == 3 && s.crossed[0] == 2 && s.crossed[3] == 3);
    for (unsigned i = 0; i < THERMAL_LEVEL_INPUTS; ++i) assert(s.mc[i] == THERMAL_NONE);
    groups[THERMAL_GROUP_CPU_D0] = groups[THERMAL_GROUP_GPU] = 40000;
    assert(thermal_level_step(&s, groups, 1, 1) == 3 && s.stale == 3);
    assert(thermal_level_step(&s, groups, 1, 2) == 0);
    assert(s.same_samples == 0 && s.highest == 3 && s.changes == 2);
    return 0;
}
"""

SETTINGS = r"""
#include <assert.h>
#include "ShengPowerPolicy.h"
int main(void) {
    assert(SHENG_PM_SETTINGS_DEFAULT == 0x0f);
    assert(sheng_pm_settings_mask == SHENG_PM_SETTINGS_DEFAULT);
    assert(sheng_power_read_settings() == SHENG_PM_SETTINGS_DEFAULT);
    return 0;
}
"""

MODES = r"""
static void checkLimits(bool capped) {
    for (unsigned i = 0; i < 4; ++i)
        assert(native_heat_limit_pm[i] == (capped ? heat_limit_saver(i) : HEAT_FULL));
}

int main() {
    checkLimits(false);
    sheng_power_policy_set_mode(1, 1);
    assert(sheng_sched_low_power == 1 && sheng_power_mode == 1);
    checkLimits(true);
    sheng_power_policy_set_mode(0, 1);
    assert(sheng_sched_low_power == 0 && sheng_power_mode == 0);
    checkLimits(false);

    gHeatThermalPm[1] = 500;
    applyEffectiveHeatLimits();
    sheng_power_policy_set_mode(1, 0);
    assert(native_heat_limit_pm[1] == 500);
    sheng_power_policy_set_mode(2, 0);
    assert(sheng_sched_low_power == 0 && sheng_power_mode == 2);
    assert(native_heat_limit_pm[1] == 500 && gHeatThermalPm[1] == 500);

    heatFailSafe();
    checkLimits(true);
    sheng_power_policy_set_mode(1, 1);
    checkLimits(true);
    sheng_power_policy_set_mode(0, 1);
    checkLimits(true);
}
"""


def mode_source():
    """Compile the actual policy functions without IOKit or a running heat thread."""
    probe = (PACKAGE / "ThermalProbe.cpp").read_text(encoding="utf-8")
    display = (ROOT / "scripts/build-liuqin-gop-display-27.py").read_text(encoding="utf-8")
    assert "extern volatile uint32_t sheng_sched_low_power __attribute__((weak_import));" in probe
    assert '__attribute__((weak, visibility("hidden"))) volatile uint32_t sheng_sched_low_power = 0;' in display

    def function(name):
        return re.search(r'^(?:extern "C" )?void ' + name + r'\([^;{}]*\) \{.*?^\}',
                         probe, re.M | re.S)[0]

    thread = function("heatThread")
    store = "__atomic_store_n(&gHeatThermalPm[i], limit[i].pm, __ATOMIC_RELEASE)"
    assert thread.index(store) < thread.index("applyEffectiveHeatLimits();")
    assert "native_heat_limit_pm" not in thread
    globals_ = re.findall(r"^volatile uint32_t (?:sheng_power_mode|native_heat_limit_pm|gHeatThermalPm|gHeatApplySeq)\b.*;",
                          probe, re.M)
    return "\n".join(['#include "HeatLimit.h"', '#include <cassert>', '#define IOLog(...) ((void)0)',
                      'volatile uint32_t sheng_sched_low_power;', *globals_,
                      function("applyEffectiveHeatLimits"), function("sheng_power_policy_set_mode"),
                      function("heatFailSafe"), MODES])


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def test(tmp, name, source, *extra, cpp=False):
    path = tmp / (name + (".cpp" if cpp else ".c"))
    path.write_text(source, encoding="utf-8")
    binary = tmp / (name + (".exe" if WINDOWS else ""))
    run(CXX if cpp else CC, "-std=c++17" if cpp else "-std=c11", *FLAGS, path, *extra, "-o", binary)
    run(binary)


def main():
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        test(tmp, "pressure", THERMAL)
        generator = ROOT / "scripts/gen-liuqin-weak-defaults.py"
        policy = PACKAGE / "ShengPowerPolicy.h"
        defaults = tmp / "defaults.c"
        run(sys.executable, generator, defaults, policy)
        test(tmp, "settings", SETTINGS, defaults)

        # Keep the real package headers, stubbing only BootDiagExport's XNU includes.
        combined = tmp / "combined.c"
        run(sys.executable, generator, combined, PACKAGE / "BootDiagExport.c", policy)
        text = combined.read_text(encoding="utf-8")
        assert text.count("sheng_pm_settings_mask = SHENG_PM_SETTINGS_DEFAULT;") == 1
        for include in re.findall(r"^#include <((?:sys|IOKit|pexpert)/[\w.]+)>", text, re.M):
            stub = tmp / include
            stub.parent.mkdir(exist_ok=True)
            stub.touch()
        run(CC, "-std=c11", *FLAGS, "-I", tmp, "-c", combined, "-o", tmp / "combined.o")
        test(tmp, "modes", mode_source(), cpp=True)
    print("Power mode checks passed")


if __name__ == "__main__":
    main()
