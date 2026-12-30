#!/usr/bin/env python3
"""Run the actual GOP sampler and shell reader without a device."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = struct.Struct("<4101Q")
HEADER = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "LegacyDisplayTiming.h"
static struct lq_gop_recorder recorder;
static struct lq_gop_sample a, b;
int main(void) {
    assert(sizeof a == 4101 * 8);
    lq_gop_record(&recorder, 0, 10);
    assert(!recorder.sample.written);
    assert(lq_gop_read(&recorder, &a, 11));
    // Begin the measured interval just before ring wrap.
    for (unsigned i = 0; i < 4095; ++i) lq_gop_record(&recorder, 0, 12 + i);
    assert(lq_gop_read(&recorder, &a, 5000));
    for (unsigned i = 0; i < 101; ++i) {
        uint64_t t = 5100 + 8333 * i;
        lq_gop_record(&recorder, 0, t);
        lq_gop_record(&recorder, 1, t + 1000); // offer, ignored
        lq_gop_record(&recorder, 2, t + (i % 2 ? 3000 : 2000));
    }
    lq_gop_record(&recorder, 2, 1100000);
    assert(lq_gop_read(&recorder, &b, 1200000));
    assert(b.session == a.session && b.written - a.written == 203 && b.lost == 0);
    assert(fwrite(&a, sizeof a, 1, stdout) == 1 && fwrite(&b, sizeof b, 1, stdout) == 1);
    recorder.busy = 1;
    lq_gop_record(&recorder, 2, 1200005);
    assert(!lq_gop_read(&recorder, &a, 1200007));
    recorder.busy = 0;
    lq_gop_record(&recorder, 0, 1000);
    assert(lq_gop_read(&recorder, &a, 1200020) && a.lost == 2 && a.written == b.written);
    uint64_t end = a.now_us + LQ_GOP_WINDOW_US;
    lq_gop_record(&recorder, 0, end);
    assert(recorder.sample.written == a.written);
    assert(lq_gop_read(&recorder, &b, end + 1) && b.session != a.session && b.written == 0);
    for (unsigned i = 0; i < LQ_GOP_EVENTS; ++i) assert(!b.events[i]);
    return 0;
}
"""


def check(tmp):
    for name, body in {
        "sysctl": ('test "$*" = "-b kern.unixnu_gop_times" || exit 1\n'
                   'if test -e seen; then cat second; else touch seen; cat first; fi'),
        "sleep": 'test "$1" = 5',
        "ioreg": """echo '    "refresh-hz" = 120'
echo '    "private" = 234567'
echo '    "dp-frames" = 13'""",
    }.items():
        script = tmp / name
        script.write_text("#!/bin/sh\n" + body + "\n")
        script.chmod(0o700)
    env = dict(os.environ, PATH=str(tmp) + os.pathsep + os.environ["PATH"])
    reader = ROOT / "scripts/show-frame-times.sh"

    def run(one, two, ok=True):
        (tmp / "seen").unlink(missing_ok=True)
        (tmp / "first").write_bytes(one)
        (tmp / "second").write_bytes(two)
        r = subprocess.run(["sh", reader], cwd=tmp, capture_output=True, env=env, text=True, timeout=8)
        assert (r.returncode == 0) == ok, (r.returncode, r.stdout, r.stderr)
        assert "234567" not in r.stdout and "refresh-hz=120 dp-frames=13" in r.stdout
        if not ok:
            assert "sample rejected" in r.stderr and "p95=" not in r.stdout
        return r.stdout

    exe = tmp / "test"
    for compiler, lang in [("cc", "c"), ("c++", "c++")]:
        subprocess.run([compiler, "-x", lang, "-std=c11" if lang == "c" else "-std=c++17",
                        "-Wall", "-Wextra", "-Werror", "-O1", "-fsanitize=address,undefined",
                        "-I", ROOT / "package", "-", "-o", exe], input=HEADER, text=True, check=True)
        data = subprocess.check_output([exe])
        first, last = data[:SAMPLE.size], data[SAMPLE.size:]
        stats = run(first, last)
        assert "validated events=101 intervals=100 p50=8.333ms p95=8.333ms" in stats, stats
        assert "transfer events=102 intervals=101 p50=9.333ms p95=9.333ms" in stats, stats
        assert "p99=9.333ms max=259.600ms >=100ms=1" in stats, stats
    empty = list(SAMPLE.unpack(first))
    empty[1] += 1
    assert run(first, SAMPLE.pack(*empty)).count("events=0 intervals=0") == 2
    run(first, last[:-8], False)
    run(first, b"", False)
    run(last, first, False)
    for field, value in [(0, 2), (2, 88), (3, 8192), (4, 1), (5, 1), (-1, 1)]:
        broken = list(SAMPLE.unpack(last))
        broken[field] = value
        run(first, SAMPLE.pack(*broken), False)


with tempfile.TemporaryDirectory() as directory:
    check(Path(directory))
print("PASS: GOP capture, wrap, nearest-rank intervals, idle, dropped and invalid samples")
