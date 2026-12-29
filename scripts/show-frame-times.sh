#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause-Patent
# On liuqin, run from Terminal or SSH during a repeatable animation.
# sysctl and ioreg sample the two ends only. No logs, images or process names.
set -eu
export LC_ALL=C
seconds=${1:-5}
case "$seconds" in
    [1-9]|10) ;;
    *) echo "Usage: sh show-frame-times.sh [1-10]" >&2; exit 2 ;;
esac

# Optional context, with newer driver properties only when present.
status() {
    ioreg -r -d 1 -c LiuqinStatus -l -w 0 2>/dev/null | awk -v label="$1" '
        $2 == "=" && $3 ~ /^[0-9]+$/ &&
        $1 ~ /^"(refresh-hz|boot-scan-hz|tm-dsi-state|launch-cpu|launch-gpu|cpu-limit-pct|cpu-temp-mc|gpu-temp-mc|gpu-busy-pct|usb-role|usb-devices|dp-output-state|dp-frames)"$/ {
            gsub(/"/, "", $1)
            values = values " " $1 "=" $3
        }
        END { if (values != "") print label values }'
}

snapshot() {
    sysctl -b kern.unixnu_gop_times | od -An -v -tu8
}
status start
echo "Sampling GOP events for $seconds s" >&2
{
    snapshot
    echo ENDPOINT
    sleep "$seconds"
    snapshot
} | awk '
    function fail(message) {
        print "GOP sample rejected: " message > "/dev/stderr"
        exit 1
    }
    function report(k, name,   n, i, j, step, v) {
        n = count[k] + 0
        printf "%s events=%d", name, seen[k]
        if (!n) { print " intervals=0"; return }
        # Shell sort. Keep long intervals, including possible idle time.
        for (step = int(n / 2); step; step = int(step / 2))
            for (i = step + 1; i <= n; ++i) {
                v = gap[k, i]
                for (j = i; j > step && gap[k, j-step] > v; j -= step)
                    gap[k, j] = gap[k, j-step]
                gap[k, j] = v
            }
        printf " intervals=%d p50=%.3fms p95=%.3fms p99=%.3fms max=%.3fms >=100ms=%d\n",
               n, gap[k, int((50*n+99)/100)] / 1000, gap[k, int((95*n+99)/100)] / 1000,
               gap[k, int((99*n+99)/100)] / 1000, gap[k,n] / 1000, longGap[k]
    }
    BEGIN { cap = 4096; point = 0 }
    /^ENDPOINT$/ { point++; next }
    { for (i = 1; i <= NF; ++i) {
        if ($i !~ /^[0-9]+$/) invalid = 1
        a[point, ++size[point]] = $i + 0
    } }
    END {
        if (invalid || point != 1 || size[0] != cap+5 || size[1] != cap+5 ||
            a[0,1] != 1 || a[1,1] != 1) fail("missing or incompatible kernel data")
        if (a[0,3] != a[1,3] || a[1,2] <= a[0,2]) fail("capture expired or clock reset")
        if (a[0,5] != a[1,5]) fail("concurrent callback lost, repeat the run")
        start = a[0,4]
        stop = a[1,4]
        if (stop < start || stop-start > cap) fail("ring overwritten, use a shorter window")
        for (i = start; i < stop; ++i) {
            event = a[1, 6 + (i % cap)]
            k = event % 2
            now = int(event / 2)
            if (now < a[0,2] || now > a[1,2] || now < previous[k]) fail("invalid timestamp order")
            if (seen[k]++) {
                elapsed = now - previous[k]
                gap[k, ++count[k]] = elapsed
                if (elapsed >= 100000) ++longGap[k]
            }
            previous[k] = now
        }
        printf "window=%.3fs\n", (a[1,2] - a[0,2]) / 1000000
        report(0, "validated")
        report(1, "transfer")
    }'
status end
