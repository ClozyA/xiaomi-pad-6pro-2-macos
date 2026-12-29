// SPDX-License-Identifier: BSD-2-Clause-Patent
// Only in a start with the kernel log on the cable (usb=4): every 5 s of the first ten minutes, which programs used the processors.
//   LIUQIN CPU: 437 of 800 %: kernel 35, WindowServer 120, mds_stores 88, ...
// 100 % is one core for the whole 5 s. What is missing from the sum went to programs that ended meanwhile, to those after the tenth and
// to interrupts. The kernel's own number is the time of all its threads.
#include <kern/clock.h>
#include <kern/processor.h>
#include <kern/recount.h>
#include <kern/task.h>
#include <kern/thread.h>
#include <pexpert/pexpert.h>
#include <string.h>

void liuqin_cpu_log_start(void);

struct proc;
extern int proc_pid(struct proc *);
extern task_t proc_task(struct proc *);
extern char *proc_best_name(struct proc *);
extern void proc_iterate(unsigned, int (*)(struct proc *, void *), void *, int (*)(struct proc *, void *), void *);
extern void *IOMallocAligned(vm_size_t, vm_offset_t);
extern void IOFreeAligned(void *, vm_size_t);
extern void IOSleep(unsigned);
extern int printf(const char *, ...);
extern int snprintf(char *, size_t, const char *, ...);

enum {PassMs = 5000, Passes = 120, Slots = 2048, Probes = 32, Shown = 10, Cores = 8, AllLive = 1u << 0 | 1u << 2};
struct program {int pid; uint32_t pass; uint64_t time, used; char name[20];};   // pass 0: a free slot
struct state {struct program program[Slots]; uint32_t pass;};

static uint64_t task_time(task_t task)
{
    const struct recount_times_mach t = recount_task_times(task);
    return t.rtm_user + t.rtm_system;
}

static int note(struct proc *p, void *context)
{
    struct state *s = context;
    const int pid = proc_pid(p);
    const task_t task = proc_task(p);
    if (!pid || !task) return 0;
    struct program *slot = NULL, *spare = NULL;
    for (unsigned k = 0; k < Probes && !slot; ++k) {
        struct program *at = &s->program[((unsigned)pid + k) % Slots];
        if (at->pass + 1 < s->pass) {if (!spare) spare = at;}   // free, or its program is gone
        else if (at->pid == pid) slot = at;
    }
    const uint64_t now = task_time(task);
    if (slot) slot->used = now >= slot->time ? now - slot->time : now;
    else if ((slot = spare)) slot->used = now;   // it started since the last pass
    else return 0;
    slot->pid = pid; slot->pass = s->pass; slot->time = now;
    strlcpy(slot->name, proc_best_name(p), sizeof slot->name);   // again every time: xpcproxy turns into the program it starts
    return 0;
}

static uint64_t idle_time(void)
{
    uint64_t all = 0;
    for (int core = 0; core < Cores; ++core) {
        const processor_t processor = cpu_to_processor(core);
        if (processor == PROCESSOR_NULL) continue;
        struct recount_usage usage;
        uint64_t idle = 0;
        recount_processor_usage(&processor->pr_recount, &usage, &idle);
        all += idle;
    }
    return all;
}

static void show(const struct state *s, uint64_t passed, uint64_t idle, uint64_t kernel)
{
    char line[400];
    const uint64_t whole = passed * Cores;
    size_t at = (size_t)snprintf(line, sizeof line, "%llu of %u %%: kernel %llu", (whole - (idle < whole ? idle : whole)) * 100 / passed,
                                 Cores * 100, kernel * 100 / passed);
    uint64_t below = UINT64_MAX;
    const struct program *last = NULL;
    for (unsigned n = 0; n < Shown; ++n) {
        // The next one down; of two with the same time, the one that is further on in the table.
        const struct program *best = NULL;
        for (unsigned i = 0; i < Slots; ++i) {
            const struct program *p = &s->program[i];
            if (p->pass != s->pass || p->used > below || (p->used == below && p <= last)) continue;
            if (!best || p->used > best->used) best = p;
        }
        if (!best || best->used * 100 < passed || at + 40 > sizeof line) break;
        at += (size_t)snprintf(line + at, sizeof line - at, ", %s %llu", best->name, best->used * 100 / passed);
        below = best->used; last = best;
    }
    printf("LIUQIN CPU: %s\n", line);
}

static void worker(void *context, wait_result_t unused)
{
    (void)context; (void)unused;
    struct state *s = IOMallocAligned(sizeof *s, 4096);
    if (s) {
        memset(s, 0, sizeof *s);
        s->pass = 1;
        uint64_t then = 0, idle = 0, kernel = 0;
        for (unsigned n = 0; n <= Passes; ++n) {
            ++s->pass;
            const uint64_t now = mach_absolute_time(), rest = idle_time(), own = task_time(kernel_task);
            proc_iterate(AllLive, note, s, NULL, NULL);
            if (then && now > then) show(s, now - then, rest - idle, own - kernel);
            then = now; idle = rest; kernel = own;
            IOSleep(PassMs);
        }
        IOFreeAligned(s, sizeof *s);
    }
    thread_terminate(current_thread());
}

void liuqin_cpu_log_start(void)
{
    uint32_t usb = 0;
    if (!PE_parse_boot_argn("usb", &usb, sizeof usb) || usb != 4) return;
    thread_t thread = NULL;
    if (kernel_thread_start(worker, NULL, &thread) == KERN_SUCCESS) thread_deallocate(thread);
}
