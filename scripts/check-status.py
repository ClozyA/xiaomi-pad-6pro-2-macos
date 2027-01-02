#!/usr/bin/env python3
"""Host checks of the menu bar app's readings: package/LiuqinStatus.h, and that status/profile.json5 names only what a driver publishes."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = r"""
#include <stdio.h>
#include "LiuqinStatus.h"
#include "NextStart.h"
static int failed, checks;
#define CHECK(x) do { ++checks; if (!(x)) { ++failed; printf("FAIL: line %d: %s\n", __LINE__, #x); } } while (0)
/* The power chip's memory, which can break off: the write number `last` and all after it are lost. */
static unsigned char cells[2];
static int writes, last;
static int get(void *c, unsigned char cell, unsigned char *value) { (void)c; *value = cells[cell - NS_CELL]; return 0; }
static int put(void *c, unsigned char cell, unsigned char value) { (void)c; if (++writes < last) cells[cell - NS_CELL] = value; return 0; }
static int broken(void *c, unsigned char cell, unsigned char *value) { (void)c; (void)cell; (void)value; return 1; }
static void next_start(void) {
    const struct ns_cells c = {get, put, 0}, deaf = {broken, put, 0};
    last = 99;
    CHECK(ns_get(&c) == NS_NONE && ns_take(&c) == NS_NONE);
    CHECK(!ns_set(&c, NS_SETUP) && cells[0] == 3 && cells[1] == 0xfc && ns_get(&c) == NS_SETUP);
    CHECK(!ns_set(&c, NS_SETUP) && ns_take(&c) == NS_SETUP && !cells[0] && !cells[1] && ns_take(&c) == NS_NONE);
    CHECK(!ns_set(&c, NS_SETUP_PRE) && cells[0] == 0x53 && cells[1] == 0xac);
    CHECK(ns_take(&c) == NS_SETUP_PRE && ns_take(&c) == NS_NONE && !cells[0] && !cells[1]);
    CHECK(!ns_set(&c, NS_TM120) && ns_take(&c) == NS_NONE && ns_get(&c) == NS_TM120);
    CHECK(!ns_set(&c, NS_NONE));
    CHECK(ns_set(&c, 4) == -1 && ns_set(&c, 0xff) == -1 && !cells[0] && !cells[1]);
    /* somebody else's bytes are no request and stay as they are */
    static const unsigned char other[][2] = {{3, 3}, {0x53, 0xfc}, {3, 0xac}, {0xff, 0xff}, {7, 0xf8}, {0, 1}, {1, 0}, {0xff, 0}};
    for (unsigned i = 0; i < sizeof other / 2; ++i) {
        cells[0] = other[i][0]; cells[1] = other[i][1];
        CHECK(ns_get(&c) == -1 && ns_set(&c, NS_SETUP_PRE) == -1 && ns_set(&c, NS_SETUP) == -1 && ns_set(&c, NS_NONE) == -1 && ns_take(&c) == NS_NONE);
        CHECK(cells[0] == other[i][0] && cells[1] == other[i][1]);
    }
    /* cut short anywhere: the old request, the new one or none, and the next try works */
    const int choices[] = {NS_NONE, 1, 2, NS_SETUP, NS_SETUP_PRE, NS_TM120};
    for (unsigned i = 0; i < sizeof choices / sizeof *choices; ++i)
        for (unsigned j = 0; j < sizeof choices / sizeof *choices; ++j)
            for (last = 1; last < 4; ++last) {
                const int from = choices[i], to = choices[j];
                cells[0] = (unsigned char)from; cells[1] = from ? (unsigned char)~from : 0; writes = 0;
                ns_set(&c, to);
                const int got = ns_get(&c), keep = last;
                CHECK(got == from || got == to || got == NS_NONE);
                last = 99;
                CHECK(!ns_set(&c, NS_SETUP) && ns_take(&c) == NS_SETUP);
                last = keep;
            }
    cells[0] = 3; cells[1] = 0xfc; last = 0;   /* one that cannot be taken back is not followed */
    CHECK(ns_take(&c) == NS_NONE);
    CHECK(ns_get(&deaf) == -2 && ns_take(&deaf) == NS_NONE && ns_set(&deaf, NS_SETUP) == -2);
}
int main(void) {
    next_start();
    /* start 11, music playing: 4.8 V x 1.6 A in, 383 mA out of the battery at 4.172 V */
    struct lq_power p = lq_power_flow(1, 4800, 1603, 4172, -383);
    CHECK(p.in_mw == 7694 && p.battery_mw == -1597 && p.load_mw == 9291);
    p = lq_power_flow(1, 9000, 3000, 4300, 5000);   /* charging: what does not go into the cells runs the tablet */
    CHECK(p.in_mw == 27000 && p.battery_mw == 21500 && p.load_mw == 5500);
    p = lq_power_flow(0, 4800, 1603, 4000, -1000);  /* unplugged: a stale reading of the port counts for nothing */
    CHECK(p.in_mw == 0 && p.battery_mw == -4000 && p.load_mw == 4000);
    p = lq_power_flow(1, 0, 0, 4000, 500);          /* charging, port not read: no load rather than a negative one */
    CHECK(p.in_mw == 0 && p.load_mw == 0);
    CHECK(lq_power_flow(1, 20000, 6000, 4400, 12000).in_mw == 120000);

    CHECK(lq_mean_mhz(0, 3187ull * 1000000000, 0, 1000000000) == 3187);
    CHECK(lq_mean_mhz(5, 5 + 300ull * 500000000 + 1300ull * 500000000, 7, 1000000007) == 800);
    CHECK(lq_mean_mhz(10, 10, 20, 20) == 0);        /* two looks within one window */
    CHECK(lq_mean_mhz(10, 5, 20, 30) == 0);

    CHECK(lq_restart_target("fastboot") == 1 && lq_restart_target("none") == 0 && lq_restart_target("update") == 2);
    CHECK(lq_restart_target("update-pre") == 3 && lq_restart_target("update-pre.1") == -1);
    CHECK(lq_restart_target("android") == -1 && lq_restart_target("") == -1 && lq_restart_target(0) == -1);
    CHECK(lq_restart_target("fastboot2") == -1 && lq_restart_target("fast") == -1);
    if (!failed) printf("%d", checks);
    return failed != 0;
}
"""
# Where each class of the profile is, and how its keys look in the source.
SOURCES = {'LiuqinStatus': 'package/LiuqinStatus.cpp', 'ShengBacklight': 'package/AppleARMBacklight.cpp',
           'ShengWifiInterface': None}

with tempfile.TemporaryDirectory() as folder:
    windows = os.name == 'nt'
    compiler = os.environ.get('CC') or ('gcc' if windows else 'cc')
    sanitizers = [] if windows else ['-fsanitize=address,undefined']
    source, binary = Path(folder, 'main.c'), Path(folder, 't.exe' if windows else 't')
    source.write_text(MAIN)
    subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', *sanitizers, '-I',
                    str(ROOT / 'package'), str(source), '-o', str(binary)], check=True)
    done = subprocess.run([str(binary)], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(done.stdout)
    checks = int(done.stdout)

profile = (ROOT / 'status/profile.json5').read_text()
if 'fangjiejiee/xiaomi-pad-6pro-2-macos' in profile or 'github: "ClozyA/xiaomi-pad-6pro-2-macos"' not in profile:
    raise SystemExit('FAIL: TM512 must use its own release repository')
if 'mirror_manifest: "https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos/-/releases/latest/download/installer.json"' not in profile:
    raise SystemExit('FAIL: MiPadTools CNB mirror_manifest is missing')
patches = sorted((ROOT / 'status').glob('*.patch'))
if [p.name[:5] for p in patches] != [f'{i:04d}-' for i in range(1, 15)] or [p.name for p in patches[-5:]] != [
        '0010-never-collapse.patch', '0011-keep-in-bar-switch.patch', '0012-sleep-report.patch', '0013-prerelease.patch',
        '0014-update-channel.patch']:
    raise SystemExit('FAIL: unexpected MiPadTools patch sequence')
preview = (ROOT / 'status/0013-prerelease.patch').read_text()
for step in ('erhai_version_is_stable(ver.UTF8String)', 'erhai_version_is_stable(tag.UTF8String)',
             'dict[@"prerelease"]', '"0.4.2-pre.10"'):
    assert step in preview, step
channel = patches[-1].read_text()
for step in ('@"ReceivePrereleases", YES', '接收测试版', 'useInstallerChannelIncludingPrereleases:',
             'generation != strongSelf->_generation', 'hasInstaller(dict)', '@"update-pre"', 'installerTarget'):
    assert step in channel, step
refresh = (ROOT / 'status/0009-refresh.patch').read_text()
assert 'if (!ErhaiBootRequest(_profile.bootSwitch, @"refresh-keep", NO, &keepError))' in refresh
assert 'NSLog(@"MiPadTools: refresh-keep failed: %@", keepError)' in refresh
mirror = (ROOT / 'status/0008-cnb-update-mirror.patch').read_text()
for step in ('erhai_version_compare_strings(tag.UTF8String, strongSelf->_currentVersion.UTF8String',
             'if (valid && cmp > 0)', 'fetchGitHubReleasesWithFallback:valid ? synthetic : nil',
             'handleReleasesJSON:json ?: fallback'):
    if step not in mirror:
        raise SystemExit(f'FAIL: missing mirror confirmation step {step}')
if 'upgrade: "docs/INSTALL.md#更新"' not in profile:
    raise SystemExit('FAIL: upgrade instructions path is missing')
directory = re.search(r'directory: "/Library/(Application Support/[\w-]+)"', profile)
if not directory or directory[1] != 'Application Support/xiaomi-pad-6pro-2-macos':
    raise SystemExit('FAIL: build-wifi-userspace.py needs the original VERSION directory')
targets = re.search(r'boot_switch:\s*\{.*?targets:\s*\[(.*?)\]', profile, re.S)
if not targets or re.findall(r"""\bid\s*:\s*["']([^"']+)["']""", targets[1]) != ['fastboot', 'update', 'update-pre']:
    raise SystemExit('FAIL: MiPadTools must offer Fastboot and both Update targets')
sleep = (ROOT / 'status/0012-sleep-report.patch').read_text()
publisher = (ROOT / 'package/LiuqinStatus.cpp').read_text()
for key in ("sleep-report", "wait-ms", "sample-ms", "wake", "state", "ma", "used-uah", "low-reserve"):
    assert f'@"{key}"' in sleep and f'"{key}"' in publisher, key
assert 'case 4:' in sleep and 'if (!_sleepItem.hidden)' in sleep
checks += 13
named = re.findall(r'\{ iokit: "(\w+)", key: "([^"]+)"', profile)
named += [('LiuqinStatus', re.search(rf'\b{k}: "([^"]+)"', profile)[1]) for k in ('request', 'pending')]
for name, key in named:
    text = (ROOT / SOURCES[name]).read_text()
    if not re.search(rf'class {name} : public IOService', text):
        raise SystemExit(f'FAIL: no class {name} in {SOURCES[name]}')
    for part in key.replace('{i}', '%u').split('/'):
        if f'"{part}"' not in text:
            raise SystemExit(f'FAIL: {SOURCES[name]} does not publish {key}')
        checks += 1
# What the app may ask for, and the names the driver knows.
known = re.search(r'names\[\d\] = \{(.+?)\}', (ROOT / 'package/LiuqinStatus.h').read_text())[1]
for name in re.findall(r'\{ id: "([\w-]+)"|cancel_value: "(\w+)"', profile):
    if f'"{"".join(name)}"' not in known:
        raise SystemExit(f'FAIL: LiuqinStatus does not know the restart to {name}')
    checks += 1
# An active but idle GPU must report zero without polling the diagnostic dump.
if not re.search(r'^\s*gpu_load: \{ iokit: "LiuqinStatus", key: "gpu-busy-pct" \},', profile, re.M):
    raise SystemExit('FAIL: gpu_load must read gpu-busy-pct from LiuqinStatus')
status = (ROOT / SOURCES['LiuqinStatus']).read_text()
if not re.search(r'^\s*if \(native_gpu_dcvs\[0\]\) number\("gpu-busy-pct", native_gpu_dcvs\[4\]\);', status, re.M):
    raise SystemExit('FAIL: LiuqinStatus must publish native_gpu_dcvs[4] while DCVS is active')
checks += 1
if not any('ShengWifiInterface' in p.read_text() for p in (ROOT / 'package').glob('*.cpp')):
    raise SystemExit('FAIL: no class ShengWifiInterface')
print(f'status readings: PASS ({checks} checks)')
