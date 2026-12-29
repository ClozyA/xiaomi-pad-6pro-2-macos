#!/usr/bin/env python3
"""Exercise the GMU vote and HFI rings with a synchronous host firmware model."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

DRIVER = Path(__file__).resolve().parents[1] / 'drivers/LiuqinAdreno'
# The external firmware loader and power table builder are never called by a vote.
FIRMWARE = r"""
#include <stdlib.h>
typedef struct {uint32_t address, bytes, id;} AdrenoFirmwareRegion;
typedef struct {uint32_t address, bytes, region_identifier, payload_offset;} AdrenoFirmwareBlock;
enum {AdrenoFirmwareSuccess = 0};
#define AdrenoFirmwarePlanGmu(a,b,c,d,e,f,g) ((void)(c), abort(), 1)
"""
MAIN = r"""
#include <stdio.h>
#include <stdlib.h>
#include "PongAdrenoGmu.h"
#include "PongAdrenoRegisters.h"

PongPowerStatus PongAdrenoBuildPowerTables(const PongPowerInputs *in, unsigned level, PongPowerTables *out) {
    (void)in; (void)level; (void)out; abort();
}
#define CHECK(x) do { if (!(x)) {fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1);} } while (0)
static PongGpuGmuDevice dev;
static uint32_t storage[4096 + 1024];
static volatile uint32_t *cmd, *reply, *tx, *rx;
static unsigned elapsed, delay, sent, level;
static uint32_t wire, error_code;

static int ready(void *cookie) {(void)cookie; return 0;}
static int read32(void *cookie, unsigned window, size_t at, uint32_t *value) {
    (void)cookie;
    CHECK(window == PongGpuGmu);
    switch ((at + 0x68000) / 4) {
    case GEN7_GMU_CM3_FW_INIT_RESULT: *value = 0x100; return 0;
    case GEN7_GMU_HFI_CTRL_STATUS: *value = 1; return 0;
    default: abort();
    }
}
static void ack(uint32_t returned, uint32_t code) {
    unsigned w = reply[11];
    CHECK(((w + 4) % 1024) != reply[10]);
    rx[w] = (1u << 16) | (3u << 8) | 30u;
    rx[w+1] = returned;
    rx[w+2] = code;
    reply[11] = (w + 4) % 1024;
}
static int notify(void *cookie) {
    (void)cookie;
    unsigned r = cmd[10];
    CHECK(cmd[11] == (r + 4) % 1024);
    wire = tx[r];
    CHECK((wire & 0xfffff) == ((4u << 8) | 30u) && tx[r+1] == 1);
    level = tx[r+2];
    cmd[10] = cmd[11];
    ++sent;
    elapsed = 0;
    if (!delay) ack(wire, error_code);
    return 0;
}
static int wait_us(void *cookie, unsigned us) {
    (void)cookie;
    CHECK(us == 100);
    elapsed += us;
    if (elapsed == delay) ack(wire, error_code);
    return 0;
}
static void start(unsigned us) {
    volatile uint32_t *mem = (uint32_t *)(((uintptr_t)storage + 4095) & ~(uintptr_t)4095);
    dev = (PongGpuGmuDevice){.power_started=1, .io={.platform_ready=ready, .read32=read32, .wait_us=wait_us}};
    CHECK(PongAdrenoHfiInitializeStopped(&dev.hfi, mem, 16384, 0x10000, NULL, notify) == PongAdrenoHfiSuccess);
    cmd = mem + 6; reply = cmd + 12;
    tx = mem + 212; rx = tx + 1024;
    sent = error_code = 0;
    delay = us;
}
static PongGpuStatus vote(unsigned index) {return PongAdrenoGmuVotePerfLevel(&dev, index, 1);}
int main(void) {
    const unsigned times[] = {300, 2000, 5000};
    for (unsigned i = 0; i < 3; ++i) {
        start(times[i]);
        CHECK(vote(8) == PongGpuSuccess && elapsed == times[i] && !dev.hfi.pending_header);
    }
    start(5100);
    unsigned cur = 5;
    int vote_dirty = 0;
    if (vote(13) == PongGpuSuccess) { cur = 13; vote_dirty = 0; } else { vote_dirty = 1; }
    CHECK(cur == 5 && vote_dirty == 1 && elapsed == 5000 && dev.hfi.pending_header == wire);
    uint32_t old = wire;
    wait_us(NULL, 100); /* old ACK arrives between calls; hardware is now at 13 while cur == 5 */
    delay = 200;
    /* Next window wants 5 (== cur): vote_dirty forces re-sync instead of leaving hardware at 13. */
    CHECK(5 != cur || vote_dirty);
    if (vote(5) == PongGpuSuccess) { cur = 5; vote_dirty = 0; }
    CHECK(cur == 5 && !vote_dirty && sent == 2 && level == 5 && wire != old);
    CHECK(elapsed == 200 && !dev.hfi.pending_header && reply[10] == reply[11]);

    start(5100);
    CHECK(vote(13) == PongGpuTimeout && elapsed == 5000 && dev.hfi.pending_header == wire);
    old = wire;
    wait_us(NULL, 100); /* old ACK arrives between calls */
    delay = 200;
    CHECK(vote(1) == PongGpuSuccess && sent == 2 && level == 1 && wire != old);
    CHECK(elapsed == 200 && !dev.hfi.pending_header && reply[10] == reply[11]);

    start(6000);
    CHECK(vote(8) == PongGpuTimeout);
    old = wire;
    CHECK(vote(1) == PongGpuTimeout && sent == 1 && dev.hfi.pending_header == old);
    ack(wire + (1u << 20), 7);
    CHECK(vote(1) == PongGpuTimeout && dev.hfi.pending_header == wire && sent == 1);
    CHECK(dev.hfi.skipped == 1 && reply[10] == 4 && reply[11] == 4);
    ack(wire + (1u << 20), 0);
    ack(wire, 0);
    delay = 0;
    CHECK(vote(1) == PongGpuSuccess && dev.hfi.skipped == 2 && sent == 2 && !dev.hfi.pending_header);

    start(0);
    error_code = 7;
    CHECK(vote(8) == PongGpuFirmware && dev.hfi.poisoned && dev.hfi.pending_header == wire);
    CHECK(vote(1) == PongGpuPoisoned && sent == 1);
    start(6000);
    CHECK(vote(8) == PongGpuTimeout);
    ack(wire, 9);
    CHECK(vote(1) == PongGpuFirmware && sent == 1 && dev.hfi.poisoned && dev.hfi.pending_header == wire);
    start(6000);
    CHECK(vote(8) == PongGpuTimeout);
    ack(wire, 0);
    rx[0] -= 1u << 8; /* truncated ACK */
    CHECK(vote(1) == PongGpuIo && dev.hfi.poisoned && !reply[10] && dev.hfi.pending_header == wire);

    start(0);
    for (unsigned i = 0; i < 5000; ++i) {
        CHECK(vote(8) == PongGpuSuccess && !dev.hfi.pending_header);
        CHECK((wire >> 20) == i % 4095 + 1 && dev.hfi.sequence == (wire >> 20));
    }
    puts("PASS: GPU HFI deadlines, late/missing/stale ACKs, firmware errors, malformed ACK, 5000 votes");
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix='liuqin-gpu-hfi-') as directory:
    tmp = Path(directory)
    (tmp / 'AdrenoFirmware.h').write_text(FIRMWARE)
    (tmp / 'main.c').write_text(MAIN)
    sources = [tmp / 'main.c']
    for name in ('PongAdrenoHfi.c', 'PongAdrenoGmu.c'):
        # Adapt only the architecture check and barriers in temporary host copies.
        code = (DRIVER / name).read_text(encoding='utf-8')
        code = code.replace('!defined(__aarch64__) || ', '')
        for barrier in ('dmb oshld', 'dsb oshst', 'dmb osh'):
            code = code.replace(f'"{barrier}"', '""')
        (tmp / name).write_text(code, encoding='utf-8')
        sources.append(tmp / name)
    binary = tmp / ('main.exe' if os.name == 'nt' else 'main')
    cc = os.environ.get('CC', 'gcc' if os.name == 'nt' else 'cc')
    env = os.environ.copy()
    if os.name == 'nt' and (compiler := shutil.which(cc)):
        # Let cc1 find the DLLs shipped with this MinGW installation first.
        env['PATH'] = str(Path(compiler).parent) + os.pathsep + env['PATH']
    subprocess.run([cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-O1', '-I', DRIVER,
                    *sources, '-o', binary], check=True, env=env)
    subprocess.run([binary], check=True, env=env)

platform_src = (DRIVER / 'PongAdrenoPlatform.cpp').read_text(encoding='utf-8')
assert 'if (want != cur || vote_dirty)' in platform_src, 'PongAdrenoPlatform.cpp must re-sync after failed vote'
