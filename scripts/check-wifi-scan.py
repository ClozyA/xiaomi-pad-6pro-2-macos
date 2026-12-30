#!/usr/bin/env python3
"""Exercise the Apple80211 channel list, re-scan decisions and age on the host."""
import os
from pathlib import Path
import subprocess
import tempfile

SOURCE = r"""
#include "WifiScan.h"
#include "WifiScanPolicy.h"
#include "WifiScanResult.h"
#include <assert.h>

int main(void) {
    uint8_t request[0x214 + 4 * 12] = {0};
    request[0x200] = 2;
    request[0x210] = 4;
    const uint32_t channels[][3] = {{1,1,8}, {1,6,8}, {1,11,8}, {1,6,8}};
    memcpy(request + 0x214, channels, sizeof channels);
    struct sheng_wifi_scan_multiple scan;
    assert(!sheng_wifi_scan_multiple_parse(request, sizeof request, &scan) && scan.scan_type == 2);
    uint32_t mhz[SHENG_WIFI_SCAN_FREQUENCIES];
    assert(sheng_wifi_scan_frequencies(request, sizeof request, SHENG_WIFI_SCAN_MULTIPLE_CHANNEL_COUNT,
                                       SHENG_WIFI_SCAN_MULTIPLE_CHANNELS, mhz) == 3);
    assert(mhz[0] == 2412 && mhz[1] == 2437 && mhz[2] == 2462);
    struct sheng_wifi_air air = {0};
    assert(!sheng_wifi_scan_on_air(&air, ShengWifiLinkUp, 14999, true, mhz, 3, 20000));
    assert(sheng_wifi_scan_on_air(&air, ShengWifiLinkUp, 15000, true, mhz, 3, 20000));
    sheng_wifi_air_mark(&air, mhz, 3, 20000);
    assert(!sheng_wifi_scan_on_air(&air, ShengWifiLinkUp, 30000, true, mhz, 3, 39999));
    assert(sheng_wifi_scan_on_air(&air, ShengWifiLinkUp, 35000, true, mhz, 3, 40000));
    mhz[2] = 5180;
    assert(sheng_wifi_scan_on_air(&air, ShengWifiLinkUp, 30000, true, mhz, 3, 39999));
    struct sheng_wifi_scan_result r = {0};
    assert(offsetof(struct sheng_wifi_scan_result, timestamp) == 0x8d0);
    sheng_wifi_scan_result_stamp(&r, request, 2, 125, UINT64_C(5000000000), sizeof r);
    assert(r.age_ms == 125 && r.timestamp == UINT64_C(4875000000));
    assert(!sheng_wifi_held_stale(60000) && sheng_wifi_held_stale(60001));
}
"""

with tempfile.TemporaryDirectory() as directory:
    exe = Path(directory) / ('scan.exe' if os.name == 'nt' else 'scan')
    subprocess.run([os.environ.get('CC', 'gcc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-I', str(Path(__file__).resolve().parents[1] / 'package'), '-x', 'c', '-', '-o', str(exe)],
                   input=SOURCE, text=True, check=True)
    subprocess.run([exe], check=True, timeout=10)
