#!/usr/bin/env python3
"""Host checks of drivers/LiuqinWifi/ath11k/recovery: what is read out of a dead firmware's memory dump (PongCrashText.h), and in which
order PongRecovery.c switches the radio off and on, on stand-ins for ath11k and the MHI host."""
import os
import subprocess
from host_flags import ASAN
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECOVERY = ROOT / 'drivers/LiuqinWifi/ath11k/recovery'

# Of ath11k, MHI and the Linux interfaces only what PongRecovery.c touches. Every call of ath11k's is written down in `calls`.
STANDIN = r"""
#pragma once
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8; typedef uint32_t u32; typedef uint64_t u64;
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define GFP_KERNEL 0
static inline void *kzalloc(size_t n, int f) {(void)f; return calloc(1, n);}
#define kfree free
extern unsigned long jiffies;
#define msecs_to_jiffies(m) ((unsigned long)(m))
#define jiffies_to_msecs(j) ((unsigned)(j))
#define time_before(a, b) ((long)((a) - (b)) < 0)
struct completion {unsigned done;};
struct wait_queue {unsigned woken;};
#define complete(c) ((c)->done++)
#define complete_all(c) ((c)->done += 1000)
#define wake_up(w) ((w)->woken++)
struct mutex {int held;};
static inline void mutex_lock(struct mutex *m) {if (m->held++) abort();}
static inline void mutex_unlock(struct mutex *m) {if (--m->held) abort();}
void lx_log(int level, const char *format, ...);
struct mhi_buf {void *buf; const char *name; uint64_t dma_addr; size_t len;};
struct image_info {struct mhi_buf *mhi_buf; void *bhi_vec; u32 entries;};
struct mhi_controller {struct image_info *rddm_image; u32 timeout_ms, serial_number;};
int mhi_download_rddm_image(struct mhi_controller *, bool);
enum {ATH11K_FLAG_CRASH_FLUSH, ATH11K_FLAG_RECOVERY, ATH11K_FLAG_REGISTERED};
enum ath11k_state {ATH11K_STATE_OFF, ATH11K_STATE_ON, ATH11K_STATE_RESTARTING, ATH11K_STATE_RESTARTED, ATH11K_STATE_WEDGED};
enum {ATH11K_WMI_FW_HANG_ASSERT_TYPE = 1, ATH11K_WMI_FW_HANG_DELAY = 0};
struct ath11k {
	struct {struct completion started, completed, on_channel;} scan;
	struct completion peer_assoc_done, peer_delete_done, install_key_done, vdev_setup_done, vdev_delete_done, bss_survey_done;
	struct {struct wait_queue tx_empty_waitq;} dp;
	struct wait_queue txmgmt_empty_waitq;
	struct mutex conf_mutex;
	int state;
};
struct ath11k_pci {struct mhi_controller *mhi_ctrl;};
struct ath11k_base {
	unsigned long dev_flags;
	int num_radios;
	struct {struct ath11k *ar;} pdevs[1];
	struct {struct wait_queue tx_credits_wq;} wmi_ab;
	struct wait_queue peer_mapping_wq;
	struct ath11k_pci pci;
};
static inline struct ath11k_pci *ath11k_pci_priv(struct ath11k_base *ab) {return &ab->pci;}
#define set_bit(b, w) (*(w) |= 1ul << (b))
#define clear_bit(b, w) (*(w) &= ~(1ul << (b)))
#define test_bit(b, w) (!!(*(w) & 1ul << (b)))
void ath11k_core_pre_reconfigure_recovery(struct ath11k_base *);
void ath11k_hif_irq_disable(struct ath11k_base *);
void ath11k_hif_ce_irq_disable(struct ath11k_base *);
void ath11k_ce_stop_shadow_timers(struct ath11k_base *);
void ath11k_dp_stop_shadow_timers(struct ath11k_base *);
void ath11k_hif_power_down(struct ath11k_base *, bool);
int ath11k_hif_power_up(struct ath11k_base *);
int ath11k_wmi_force_fw_hang_cmd(struct ath11k *, u32, u32);
"""

MAIN = r"""
#include "PongRecovery.c"

unsigned long jiffies = 1000;
static unsigned checks;
static char calls[512], logged[4096];
static void check(bool ok, const char *what)
{
	++checks;
	if (!ok) {fprintf(stderr, "FAIL: %s\ncalls: %s\nlog:\n%s", what, calls, logged); exit(1);}
}
static void call(const char *name) {strcat(calls, name); strcat(calls, " ");}
void lx_log(int level, const char *format, ...)
{
	va_list a; char line[400];
	(void)level; va_start(a, format); vsnprintf(line, sizeof line, format, a); va_end(a);
	if (strlen(line) >= 256) {fprintf(stderr, "FAIL: a line too long for the log\n"); exit(1);}
	strcat(logged, line); strcat(logged, "\n");
}
static int dump_result, up_result;
int mhi_download_rddm_image(struct mhi_controller *mhi, bool panic) {(void)panic; call("dump"); jiffies += mhi->timeout_ms < 5000 ? 100 : 20000; return dump_result;}
void ath11k_core_pre_reconfigure_recovery(struct ath11k_base *ab) {(void)ab; call("clear");}
void ath11k_hif_irq_disable(struct ath11k_base *ab) {(void)ab; call("irq");}
void ath11k_hif_ce_irq_disable(struct ath11k_base *ab) {(void)ab; call("ceirq");}
void ath11k_ce_stop_shadow_timers(struct ath11k_base *ab) {(void)ab; call("cetimers");}
void ath11k_dp_stop_shadow_timers(struct ath11k_base *ab) {(void)ab; call("dptimers");}
void ath11k_hif_power_down(struct ath11k_base *ab, bool suspend) {(void)ab; call(suspend ? "suspend" : "down");}
int ath11k_hif_power_up(struct ath11k_base *ab) {(void)ab; call("up"); jiffies += 400; return up_result;}
int ath11k_wmi_force_fw_hang_cmd(struct ath11k *ar, u32 type, u32 delay) {(void)ar; call(type == 1 && !delay ? "assert" : "?"); return 0;}

/* Three segments of 5000 bytes, so that files and strings lie across them. */
enum {kPart = 5000, kParts = 3};
static u8 memory[kParts][kPart];
static struct mhi_buf parts[kParts + 1] = {{memory[0], 0, 0, kPart}, {memory[1], 0, 0, kPart}, {memory[2], 0, 0, kPart}, {calls, 0, 0, 48}};
static struct image_info image = {parts, 0, kParts + 1};
static struct mhi_controller mhi = {&image, 20000, 0x1a2b3c4d};
static void put(u32 at, const void *from, size_t n) {for (size_t i = 0; i < n; ++i, ++at) memory[at / kPart][at % kPart] = ((const u8 *)from)[i];}
static void word(u32 at, u32 v) {u8 b[4] = {v, v >> 8, v >> 16, v >> 24}; put(at, b, 4);}
static void header(bool size_first, unsigned files) {word(size_first ? 4 : 0, 3); word(size_first ? 0 : 4, 8 + 64 * files);}
static void file(unsigned i, u32 size, const char *name) {const u32 at = 8 + 64 * i; word(at + 16, size); word(at + 20, 0); put(at + 44, name, strlen(name));}

static struct ath11k radio = {.state = ATH11K_STATE_ON};
static struct ath11k_base chip = {.dev_flags = 1ul << ATH11K_FLAG_REGISTERED, .num_radios = 1, .pdevs = {{&radio}}, .pci = {&mhi}};
static void forget(void) {calls[0] = 0; logged[0] = 0;}
static const char kRestart[] = "clear irq ceirq cetimers dptimers down up ";
static void returned(void)
{
	/* What ath11k_core_restart() and mac80211 leave. */
	chip.dev_flags = 1ul << ATH11K_FLAG_REGISTERED;
	radio.state = ATH11K_STATE_ON;
	jiffies += 500;
	pong_recovery_step(&chip);
}

int main(void)
{
	char text[64];

	/* The reason's file, second of three, across two segments; the serial number in both forms. */
	header(false, 3); file(0, 4700, "ddr.bin"); file(1, 120, "wlan_SFR.bin"); file(2, 100, "regs");
	put(200 + 4700, "data_tx.c:417 Assertion  0 failed\n on chip 0x1A2B3C4D (439041101)", 66);
	put(5200, "other.c:12 not looked at", 25);
	pong_recovery_step(&chip); check(!calls[0] && !logged[0], "nothing to do with a living firmware");
	pong_recovery_firmware_died(&chip);
	check(test_bit(ATH11K_FLAG_CRASH_FLUSH, &chip.dev_flags) && test_bit(ATH11K_FLAG_RECOVERY, &chip.dev_flags), "commands fail at once");
	check(radio.vdev_setup_done.done && radio.scan.completed.done >= 1000 && radio.scan.started.done && radio.peer_assoc_done.done &&
	      radio.install_key_done.done && radio.txmgmt_empty_waitq.woken && radio.dp.tx_empty_waitq.woken && chip.wmi_ab.tx_credits_wq.woken &&
	      chip.peer_mapping_wq.woken, "nothing waits for the dead");
	check(!calls[0], "nothing is switched from the link's callback");
	pong_recovery_step(&chip);
	check(!strncmp(calls, "dump ", 5) && !strcmp(calls + 5, kRestart), "the dump first, then off and on");
	check(mhi.timeout_ms == 20000, "the link's own time limit is back");
	check(strstr(logged, "reason: data_tx.c:417 Assertion 0 failed on chip 0x-------- (---------)\n") != 0, "the reason, without the serial number");
	check(!strstr(logged, "other.c"), "nothing else of the dump");
	forget(); pong_recovery_step(&chip); check(!calls[0] && !logged[0], "it waits for mac80211");
	returned(); check(strstr(logged, "wifi: back ") != 0, "the return is logged");
	forget(); pong_recovery_step(&chip); check(!logged[0], "once");

	/* Deaths in a row: three at once, then with a pause. */
	for (unsigned i = 2; i <= 3; ++i) {
		pong_recovery_firmware_died(&chip); forget(); pong_recovery_step(&chip);
		check(strstr(calls, kRestart) != 0, "an early one is answered at once"); returned();
	}
	pong_recovery_firmware_died(&chip); forget(); pong_recovery_step(&chip); check(!strcmp(calls, "dump "), "the fourth waits");
	jiffies += 20000; pong_recovery_step(&chip); check(!strcmp(calls, "dump "), "still");
	jiffies += 10000; pong_recovery_step(&chip); check(!strcmp(calls + 5, kRestart), "until the pause is over"); returned();
	jiffies += 60001; pong_recovery_firmware_died(&chip); forget(); pong_recovery_step(&chip);
	check(strstr(logged, " 1 in a row") && strstr(calls, kRestart), "a late one starts a new row"); returned();

	/* A radio that does not start is tried again, and not without end at once. */
	jiffies += 60001; up_result = -110; dump_result = -5; pong_recovery_firmware_died(&chip); forget();
	for (unsigned i = 0; i < 100; ++i, jiffies += 100) pong_recovery_step(&chip);
	unsigned tries = 0; for (const char *c = calls; (c = strstr(c, "up ")); ++c) ++tries;
	check(tries == 3, "three tries within ten seconds");
	check(strstr(logged, "left no memory dump: -5") && strstr(logged, "does not start: -110"), "and says so");
	up_result = 0; jiffies += 30000; forget(); pong_recovery_step(&chip); check(!strcmp(calls, kRestart), "and again later"); returned();
	check(strstr(logged, "wifi: back ") != 0, "with success");
	dump_result = 0;

	/* One that never comes back is reported once. */
	jiffies += 60001; pong_recovery_firmware_died(&chip); pong_recovery_step(&chip); radio.state = ATH11K_STATE_RESTARTING; forget();
	for (unsigned i = 0; i < 400; ++i, jiffies += 100) pong_recovery_step(&chip);
	check(!strncmp(logged, "wifi: not back 3", 16) && strchr(logged, '\n')[1] == 0, "a lost one is reported once");
	returned();

	/* The test. */
	jiffies += 60001; forget(); nw_wifi_crash_test(); pong_recovery_step(NULL); check(!calls[0], "no radio yet");
	pong_recovery_step(&chip); pong_recovery_step(&chip); check(!strcmp(calls, "assert ") && !radio.conf_mutex.held, "one stop per request");
	chip.dev_flags = 0; pong_recovery_firmware_died(&chip); forget(); pong_recovery_step(&chip); pong_recovery_step(&chip);
	check(!calls[0] && strstr(logged, "before the radio was up"), "a first start is left to its own time limit");

	/* The dump's other forms. */
	struct pong_crash *c = calloc(1, sizeof *c);
	c->read = pong_dump_read; c->say = pong_dump_say; c->context = &image; c->size = kPart * kParts;
	memset(memory, 0, sizeof memory); header(true, 1); file(0, 40, "sfr"); put(72, "why\x01", 5); forget();
	check(pong_crash_reason(c) && !strcmp(logged, "wifi: firmware's reason: why.\n"), "the size first, a byte that cannot be printed");
	file(0, 20000, "sfr"); check(!pong_crash_reason(c), "a file longer than the dump");
	word(8 + 20, 1); file(0, 40, "sfr"); word(8 + 20, 1); check(!pong_crash_reason(c), "a file of more than 4 GiB");
	memset(memory, 0xff, sizeof memory); check(!pong_crash_reason(c), "no header");
	forget(); check(!pong_crash_places(c) && !logged[0], "and no places");
	put(4990, "whal_recv.c:2210 rx hang", 25); put(9000, "%s.c:12 format", 15); put(9100, "plain text without a place", 27);
	for (unsigned i = 0; i < 9; ++i) {snprintf(text, sizeof text, "file%u.c:%u", i, i); put(12000 + 40 * i, text, strlen(text) + 1);}
	check(pong_crash_places(c) == PONG_CRASH_PLACES, "at most six places");
	check(!strncmp(logged, "wifi: firmware's reason: whal_recv.c:2210 rx hang\n", 50) && !strstr(logged, "format") && !strstr(logged, "plain") &&
	      strstr(logged, "file4.c:4") && !strstr(logged, "file5"), "across segments, and only places");
	for (unsigned long i = 0; i < 20000; ++i) {
		for (unsigned k = 0; k < 600; ++k) memory[0][k] = rand() >> 7;
		header(i & 1, 1 + rand() % 60); logged[0] = 0;
		for (unsigned f = 0; f < 60; ++f) if (rand() & 3) {word(8 + 64 * f + 16, rand() % 20000); word(8 + 64 * f + 20, 0);}
		if (rand() & 1) put(8 + 44, "sfr", 4);
		pong_crash_reason(c); if (i % 100 == 0) {logged[0] = 0; pong_crash_places(c);}
	}
	free(c);
	printf("wifi recovery: %u checks passed\n", checks);
	return 0;
}
"""


def main():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / 'linux').mkdir()
        (work / 'standin.h').write_text(STANDIN)
        for name in ('linux/mhi.h', 'core.h', 'ce.h', 'debug.h', 'dp.h', 'hif.h', 'mhi.h', 'pci.h', 'wmi.h'):
            (work / name).write_text('#include "standin.h"\n')
        (work / 'main.c').write_text(MAIN)
        subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-sign-compare', '-Wno-unused-parameter',
                        '-g', *ASAN, '-fno-sanitize-recover=all', '-I', str(work), '-I', str(RECOVERY),
                        str(work / 'main.c'), '-o', str(work / 'check')], check=True)
        subprocess.run([str(work / 'check')], check=True)


if __name__ == '__main__':
    main()
