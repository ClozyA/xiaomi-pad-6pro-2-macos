#!/usr/bin/env python3
"""Host checks of userland/metal's parts that need neither Metal nor a GPU: which waits go between encoders, when command buffers end, who hears
of an event, the variants of a pipeline, and how the conformance program (tests/conformance) judges and runs its cases. With clang++ the shaders
of that program are checked, too. The backend's own test is userland/metal/tests/backend/run.py, which builds Mesa."""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1] / 'userland/metal/tests'
driver = TESTS.parent / 'driver'
for file, symbol in [('Pipeline.mm', 'MTLForwardProgressUsage'), ('TransferCommon.inc', 'MTLTensorPlaneType')]:
    source = (driver / file).read_text()
    typed = source.split('#if __MAC_OS_X_VERSION_MAX_ALLOWED >= 270300', 1)[1].split('#else', 1)[0]
    assert symbol in typed and symbol not in source.replace(typed, '')
texture = (driver / 'Texture.mm').read_text()
assert texture.count('- (float)minLOD {') == 1
# Objective-C++ needs the Apple SDK. Check the lock order and the bind failure path here.
find = texture.split('- (bool)findMemory {', 1)[1].split('- (bool)isMemoryless', 1)[0]
view, root = find.split('return true;', 1)
assert view.index('if (![_parent findMemory]) return false;') < view.index('os_unfair_lock_lock(')
assert (view.index('os_unfair_lock_lock(&_parent->_lock)') < view.index('memory = _parent->_memory;')
        < view.index('os_unfair_lock_unlock(&_parent->_lock)') < view.index('os_unfair_lock_lock(&_lock)')
        < view.index('_memory = memory;') < view.index('os_unfair_lock_unlock(&_lock)'))
assert ('found = [self bindAtOffset:0]; if (!found) { _memory = _device.noMemory; '
        '[_device giveMemoryless:memory]; }') in ' '.join(root.split())
assert root.index('os_unfair_lock_lock(&_lock)') < root.index('takeMemoryless:') < root.index('giveMemoryless:') < root.index('os_unfair_lock_unlock(&_lock)')
PROGRAMS = {
    'range checks': ['range_check.cpp'],
    'heap placement': ['heap_placement.cpp'],
    'argument layout': ['argument_layout.cpp'],
    'texture layout': ['texture_layout.cpp'],
    'sampler cache': ['sampler_cache.cpp'],
    'submission': ['submission.cpp'],
    'completion': ['completion.cpp'],
    'submission batch': ['submission_batch.cpp'],
    'batch surfaces': ['batch_surfaces.cpp'],
    'surface usage': ['surface_usage.cpp'],
    'hazards': ['hazards.cpp'],
    'retirement': ['retirement.cpp'],
    'notifications': ['notifications.cpp'],
    'transfer queue': ['transfer_queue.cpp'],
    'pipeline variants': ['pipeline_variants.cpp'],
    'coded variants': ['coded_variants.cpp'],
    'function stages': ['function_stage.cpp'],
    'conformance, expectations': ['conformance/host/test_expect.cpp'],
    'conformance, runner': ['conformance/host/test_runner.cpp', 'conformance/Runner.cpp'],
}

flags = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all']
if os.name == 'nt':
    # MinGW lacks fork/poll and the sanitizer runtimes. subprocess supplies the deadlock timeout.
    del PROGRAMS['conformance, runner']
    print('SKIP metal conformance runner (POSIX), ASan/UBSan')
    flags = []

with tempfile.TemporaryDirectory(prefix='liuqin-metal-') as directory:
    def check(item):
        name, sources = item
        program = Path(directory) / name.replace(' ', '-')
        options = ['-Dalarm(seconds)=((void)0)'] if os.name == 'nt' and name in ('retirement', 'notifications') else flags
        if name == 'range checks':
            options = [*options, '-fno-exceptions']
        built = subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++20', '-Wall', '-Wextra', '-Werror', '-pthread',
                                *options, '-I', str(TESTS.parents[2] / 'drivers/LiuqinGpu/core'),
                                *(str(TESTS / source) for source in sources), '-o', str(program)], capture_output=True, text=True)
        ran = built if built.returncode else subprocess.run([str(program)], capture_output=True, text=True, timeout=60 if os.name == "nt" else 120)
        return name, ran

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(check, PROGRAMS.items()))
if shutil.which('clang++'):
    results.append(('conformance, shaders', subprocess.run([sys.executable, '-B', str(TESTS / 'conformance/host/check_shaders.py'), 'clang++'],
                                                           capture_output=True, text=True)))
for name, ran in results:
    print(f'metal {name}: ' + ('ok' if not ran.returncode else 'FAILED\n' + (ran.stdout + ran.stderr)[-3000:]))
sys.exit(any(ran.returncode for _, ran in results))
