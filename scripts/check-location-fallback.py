#!/usr/bin/env python3
"""Exercise the location policy and the addon report without an Apple SDK."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import runpy
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

import liuqin_location as location

SCRIPTS = Path(__file__).resolve().parent
LABEL = 'org.unixnu.location-fallback'
PROGRAM = 'unixnu-location-fallback'


def addon(folder, page):
    shared = folder / 'shared'
    wifi = shared / 'out/wpa-macos'
    (wifi / 'bin').mkdir(parents=True)
    (wifi / 'bin/wpa_supplicant').touch()
    (wifi / 'report.json').write_text('{}')
    out = folder / 'addon'
    binary = out / 'bin' / PROGRAM
    plist = out / 'daemons/LaunchDaemons' / f'{LABEL}.plist'
    commands = []

    def tool(argv, *, check, **kwargs):
        assert check
        if argv[-1] == binary:
            commands.append(argv)
            if argv[0] == 'xcrun':
                binary.write_bytes(b'host stub')
        return subprocess.CompletedProcess(argv, 0, stderr='CDHash=' + 'a' * 40)

    script = SCRIPTS / 'build-wifi-userspace.py'
    with (patch('liuqin_wifi_sources.prepare_shared', return_value=shared),
          patch('liuqin_wifi_sources.run_shared'), patch('liuqin_osk.stage'),
          patch.dict(os.environ, LIUQIN_STATUS_APP='', LIUQIN_TURNIP_METAL=''),
          patch.object(sys, 'argv', [str(script), str(out), 'macos27', '--page-size', page]),
          patch.object(subprocess, 'run', tool)):
        runpy.run_path(str(script))
    build, sign, verify = commands
    assert build[:6] == ['xcrun', '--sdk', 'macosx', 'clang', '-target', 'arm64e-apple-macos27.0']
    assert {'-Wall', '-Wextra', '-Werror', '-O2', '-fobjc-arc', '-fblocks', 'CoreLocation', 'Foundation',
            location.SOURCE / f'{PROGRAM}.m'} <= set(build)
    assert sign[:8] == ['codesign', '--force', '--sign', '-', '--pagesize', page, '--identifier', LABEL]
    assert plistlib.loads(sign[sign.index('--entitlements') + 1].read_bytes()) == {
        'com.apple.locationd.simulation': True, 'com.apple.locationd.preauthorized': True}
    assert verify == ['codesign', '--verify', '--strict', binary]
    assert plistlib.loads(plist.read_bytes()) == dict(
        Label=LABEL, ProgramArguments=[f'/private/var/ngpu/bin/{PROGRAM}'], RunAtLoad=True, KeepAlive=True,
        ThrottleInterval=5, UserName='root', ProcessType='Background', LowPriorityIO=True)
    report = json.loads((out / 'report.json').read_text())
    assert report['daemons_prefix'] == 'Library'
    for path in (binary, plist):
        assert report['files'][str(path.relative_to(out))] == hashlib.sha256(path.read_bytes()).hexdigest()


MODEL = r"""
#include <assert.h>
#include "LocationFallbackPolicy.h"

int main(void)
{
    assert(locationEnabled(true, false, false, false));  // No preferences yet.
    assert(locationEnabled(false, true, false, false));  // Coordinates only.
    assert(locationEnabled(false, true, true, true));
    assert(!locationEnabled(false, true, true, false));  // Explicit off or invalid type.
    assert(!locationEnabled(false, false, false, false)); // Read/parse failure.
    LocationConfig d = locationConfig(true, NAN, NAN, NAN, NAN, NAN);
    assert(d.enabled && d.latitude == 39.9042 && d.longitude == 116.4074);
    assert(d.accuracy == 100 && d.timeout == 8 && d.refresh == 60);
    assert(!locationChanged(d, locationConfig(true, 90.01, -180.01, 0, -1, 0)));
    assert(!locationChanged(d, locationConfig(true, -91, 181, INFINITY, INFINITY, INFINITY)));
    LocationConfig c = locationConfig(false, -90, 180, 0.5, 0.1, 86400);
    assert(!c.enabled && c.latitude == -90 && c.longitude == 180);
    assert(c.accuracy == 0.5 && c.timeout == 0.1 && c.refresh == 86400);
    assert(locationChanged(c, d));
    assert(locationDelay(LocationOff, d) == 0 && locationDelay(LocationReal, d) == 1800);
    assert(locationDelay(LocationProbe, c) == 0.1 && locationDelay(LocationFixed, c) == 86400);
    assert(realFix(90, -180, 0, 0, false));
    assert(!realFix(0, 0, -1, 0, false) && !realFix(0, 0, 1, 16, false));
    assert(!realFix(NAN, 0, 1, 0, false) && !realFix(0, 181, 1, 0, false));
    assert(!realFix(39.9042, 116.4074, 100, 0, true));
    for (int s = LocationOff; s <= LocationFixed; ++s) {
        assert(locationNext(s, Reload, true) == LocationProbe);
        assert(locationNext(s, Reload, false) == LocationOff);
        assert(locationNext(s, Timer, false) == LocationOff);
    }
    assert(locationNext(LocationProbe, Failure, true) == LocationFixed);
    assert(locationNext(LocationProbe, Timer, true) == LocationFixed);
    assert(locationNext(LocationProbe, Fix, true) == LocationReal);
    assert(locationNext(LocationReal, Timer, true) == LocationProbe);
    assert(locationNext(LocationFixed, Timer, true) == LocationFixed);
    assert(locationNext(LocationFixed, Fix, true) == LocationFixed);
    return 0;
}
"""


def main():
    source = (location.SOURCE / f'{PROGRAM}.m').read_text()
    policy = (location.SOURCE / 'LocationFallbackPolicy.h').read_text()
    for token in ('Enabled', 'Latitude', 'Longitude', 'HorizontalAccuracy', 'ProbeTimeoutSeconds',
                  'RefreshIntervalSeconds', f'/Library/Preferences/{LABEL}.plist', 'DISPATCH_SOURCE_TYPE_VNODE',
                  'SIGHUP', 'SIGTERM', 'SIGINT', '[NSDate date]', 'manager != probe', 'realFix(',
                  'instancesRespondToSelector:', 'NSFileReadNoSuchFileError', 'locationEnabled(',
                  'locationNext(', 'isSimulationRunningSynchronouslyWithTimeout:', 'appendSimulatedLocation:',
                  'startLocationSimulation', 'stopLocationSimulation', 'clearSimulatedLocations', '[simulation flush]'):
        assert token in source, token
    for token in ('39.9042', '116.4074', '100.0', '8.0', '60.0', 'fabs(lat) <= 90', 'fabs(lon) <= 180',
                  'accuracy > 0', 'accuracy >= 0', '!simulated', 'event == Fix ? LocationReal : LocationFixed'):
        assert token in policy, token
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        for page in ('4096', '16384'):
            addon(folder / page, page)
        cc = next((path for c in (os.getenv('CC'), 'gcc', 'cc', 'clang') if c and (path := shutil.which(c))), None)
        if not cc:
            print('SKIP C model (no compiler), location contracts and addon passed')
            return
        if os.name == 'nt':
            os.environ['PATH'] = str(Path(cc).parent) + os.pathsep + os.environ['PATH']
        test = folder / 'model.c'
        test.write_text(MODEL)
        exe = folder / 'model.exe'
        subprocess.run([cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-I', location.SOURCE,
                        test, '-o', exe, '-lm'], check=True)
        subprocess.run([exe], check=True)
    print('Location fallback policy and addon passed')


if __name__ == '__main__':
    main()
