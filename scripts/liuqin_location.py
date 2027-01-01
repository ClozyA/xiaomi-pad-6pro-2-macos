"""Stage the system location fallback in the macOS desktop addon."""
from pathlib import Path
import plistlib
import shutil
import subprocess

from liuqin_osk import rights, sign

SOURCE = Path(__file__).resolve().parents[1] / 'userland/location'
LABEL = 'org.unixnu.location-fallback'
JOB_RIGHTS = {'com.apple.locationd.simulation': True, 'com.apple.locationd.preauthorized': True}


def stage(work, binaries, library, page_size, target='arm64e-apple-macos27.0'):
    binary = Path(binaries) / 'unixnu-location-fallback'
    binary.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['xcrun', '--sdk', 'macosx', 'clang', '-target', target, '-Wall', '-Wextra', '-Werror', '-O2',
                    '-fobjc-arc', '-fblocks', '-Wl,-fatal_warnings', SOURCE / f'{binary.name}.m',
                    '-framework', 'Foundation', '-framework', 'CoreLocation', '-o', binary], check=True)
    binary.chmod(0o755)
    sign(binary, page_size, rights(work, 'location', JOB_RIGHTS), '--identifier', LABEL)
    plist = SOURCE / f'{LABEL}.plist'
    job = plistlib.loads(plist.read_bytes())
    if job['Label'] != LABEL or job['ProgramArguments'] != [f'/private/var/ngpu/bin/{binary.name}']:
        raise SystemExit(f'{plist}: unexpected label or program')
    jobs = Path(library) / 'LaunchDaemons'
    jobs.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(plist, jobs / plist.name)
    (jobs / plist.name).chmod(0o644)
