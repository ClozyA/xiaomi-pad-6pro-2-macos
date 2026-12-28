#!/usr/bin/env python3
"""Host check of drivers/LiuqinWifi/control/nw-control.patch: AirDrop's flood of wireless events must not end the supplicant's session,
and the system must be shown as many networks as the supplicant.

Compiles Ath12kWifi's src/nw_control.c with and without the patch, on its own shim, with a socket whose reader has stopped reading. Give the
Ath12kWifi tree of scripts/liuqin_wifi_sources.py (default: .cache/liuqin-wifi/Ath12kWifi, prepared by a driver build)."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'drivers/LiuqinWifi/control/nw-control.patch'
SHARED = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / '.cache/liuqin-wifi/Ath12kWifi'

TEST = r"""
#include <stdio.h>
#include <stdlib.h>
#include "lx_plat.h"
#include "nw_control_endpoint.h"
static u64 ticks;
static u64 now(void) {return ticks;}
static void sleep_ms(unsigned ms) {ticks += ms;}
static void nothing(void) {}
static void halt(void) {abort();}
static void line(int level, const char *text) {(void)level; (void)text;}
static void *get(size_t n) {return malloc(n);}
static const struct lx_platform platform = {.now_ms = now, .sleep_ms = sleep_ms, .poll = nothing, .alloc = get, .free = free,
	.halt = halt, .log = line};
static unsigned closed, sent;
static bool blocked;
static int send_message(void *c, uint64_t id, const void *b, size_t n) {
	(void)c; (void)id; (void)b; (void)n;
	if (blocked) return NW_CONTROL_SEND_AGAIN;
	sent++; return NW_CONTROL_SEND_OK;
}
static void wake(void *c) {(void)c;}
static void on_open(void *c, uint64_t id) {(void)c; (void)id;}
static void on_close(void *c, uint64_t id) {(void)c; (void)id; closed++;}
static int request(void *c, uint64_t id, const struct nw_control_view *v, struct nw_control_builder *r) {
	(void)c; (void)id; (void)v; nw_control_reply_state(r, 7, NW_CONTROL_OK); return NW_CONTROL_OK;
}
static void drain(void) {for (unsigned i = 0; i < 100 && nw_wifi_control_pending(); i++) {nw_wifi_control_poll(); lx_pump();}}
static size_t message(uint8_t *bytes, unsigned operation, uint64_t session) {
	static const uint8_t frame[1400];
	struct nw_control_builder b;
	if (nw_control_begin(&b, bytes, 4096, NW_CONTROL_EVENT, operation, 0, session, 7, 0) ||
	    nw_control_put(&b, operation == NW_CONTROL_RX_EAPOL ? NW_CONTROL_ATTR_EAPOL : NW_CONTROL_ATTR_FRAME, frame, sizeof frame)) abort();
	return b.length;
}
int main(void) {
	lx_plat = &platform; lx_irq_polling(0);
	struct nw_control_transport transport = {.send = send_message, .wake = wake};
	struct nw_control_dispatch dispatch = {.opened = on_open, .closed = on_close, .request = request};
	uint64_t session; uint8_t bytes[4096]; struct nw_control_stats stats;
	if (nw_wifi_control_transport_set(&transport) || nw_wifi_control_bind(&dispatch) || nw_wifi_control_attach(&session)) abort();
	blocked = true;
	size_t n = message(bytes, NW_CONTROL_WIRELESS_EVENT, session);
	for (int i = 0; i < 2000; i++) {nw_wifi_control_publish(session, bytes, n); if (i % 10 == 0) drain();}
	drain(); nw_wifi_control_stats_get(&stats);
	printf("flood: closed %u waiting %u without room %llu\n", closed, stats.tx_items, (unsigned long long)stats.tx_full);
	if (closed) return 0;
	unsigned waiting = stats.tx_items;
	blocked = false; nw_wifi_control_writable(session); drain(); nw_wifi_control_stats_get(&stats);
	printf("reads again: sent %u of %u, waiting %u\n", sent, waiting, stats.tx_items);
	n = message(bytes, NW_CONTROL_RX_EAPOL, session);
	printf("key frame after the flood: %d\n", nw_wifi_control_publish(session, bytes, n)); drain();
	blocked = true;
	for (int i = 0; i < 2000 && !closed; i++) {nw_wifi_control_publish(session, bytes, n); drain();}
	printf("key frames without room: closed %u\n", closed);
	return 0;
}
"""


def run(tree, folder, source):
    (folder / 'test.c').write_text(TEST)
    includes = [x for d in ('shim/include', 'include', 'out/pinned', 'src') for x in ('-I', str(tree / d))]
    program = folder / 'test'
    subprocess.run(['clang', '-std=gnu11', '-O1', '-g', '-w', '-pthread', '-fsanitize=address,undefined', *includes, str(folder / 'test.c'),
                    str(source), str(tree / 'src/nw_control_wire.c'), str(tree / 'shim/src/lx_rt.c'), '-o', str(program)], check=True)
    return subprocess.run([str(program)], capture_output=True, text=True, timeout=30, check=True, env={'ASAN_OPTIONS': 'detect_leaks=0'}).stdout


def wanted(text):
    return set(re.findall(r'case (NL80211_CMD_\w+):', text))


def main():
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        before = run(SHARED, folder, SHARED / 'src/nw_control.c')
        for file in ('nw_control.c', 'nw_cfg80211_encoding.c', 'nw_mainline.c'):
            (folder / file).write_text((SHARED / 'src' / file).read_text())
        subprocess.run(['patch', '-s', '-p1', '-F', '0', '-i', str(PATCH)], cwd=folder, check=True)
        after = run(SHARED, folder, folder / 'nw_control.c')
        sent = wanted((folder / 'nw_cfg80211_encoding.c').read_text())
        shown = re.findall(r'^#define UI_BSS_MAX (\d+)$', (folder / 'nw_mainline.c').read_text(), re.M)
    given = re.findall(r'if \(count == (\d+) \|\| memory', (SHARED / 'src/nw_cfg80211_control.c').read_text())
    read = wanted((SHARED / 'userspace/nw_wireless_event.c').read_text())
    checks = {
        'without the patch the flood ends the session': 'flood: closed 1' in before,
        'with it the session stays': 'flood: closed 0 waiting 128' in after,
        'the waiting messages arrive when it reads again': 'sent 128 of 128, waiting 0' in after,
        'a key frame gets through after the flood': 'key frame after the flood: 0' in after,
        'a key frame that finds no room still ends the session': 'key frames without room: closed 1' in after,
        f'the kernel sends exactly the {len(read)} commands the supplicant reads': bool(read) and sent == read,
        f'the system is shown as many networks as the supplicant is given ({given})': len(given) == 1 and shown == given,
    }
    for text, ok in checks.items():
        print('ok  ' if ok else 'FAIL', text)
    if not all(checks.values()):
        raise SystemExit(f'without the patch:\n{before}\nwith it:\n{after}\nsent {sorted(sent)}\nread {sorted(read)}')


if __name__ == '__main__':
    main()
