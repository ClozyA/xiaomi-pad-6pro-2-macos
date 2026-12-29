#!/usr/bin/env python3
"""Exercise the real Wi-Fi idle and wake paths with a deterministic XNU wait stub."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "drivers/LiuqinWifi/LiuqinWifiPlatform.cpp"


def extract(source, name):
    start = re.search(rf"^(?:void|bool) {name}\([^)]*\)\s*\{{", source, re.M)
    if not start:
        raise ValueError(f"missing definition of {name}")
    depth = 0
    for i in range(start.end() - 1, len(source)):
        depth += (source[i] == "{") - (source[i] == "}")
        if not depth:
            return source[start.start():i + 1]
    raise ValueError(f"unterminated definition of {name}")


STUBS = r"""
#include <cassert>
#include <cstdint>
#include <vector>

namespace wifi {
using event_t = uint32_t *;
enum { THREAD_UNINT, THREAD_AWAKENED, THREAD_TIMED_OUT, THREAD_CONTINUE_NULL,
       kMillisecondScale };
volatile uint32_t wake, msiArrivals;
void signalWorker();

enum Action { Timeout, Interrupt, Spurious, BeforeArm, AfterArm, TimeoutRace };
Action action;
uint64_t us, lastPoll;
unsigned polls, blocks, clears, interruptUs, signalCount, observed;
bool armed;
std::vector<unsigned> waits, sleeps;

uint64_t now() { return us / 1000; }
void poll() {
    ++polls;
    assert(!armed && polls < 10000);
    lastPoll = us;
    observed = signalCount;
}
void thread_wakeup(event_t event) {
    assert(event == &wake && wake);
    ++signalCount;
    armed = false;
}
void assert_wait_timeout(event_t event, int, unsigned ms, int) {
    assert(event == &wake && !armed && ms);
    waits.push_back(ms);
    if (action == BeforeArm) signalWorker();
    armed = true;
    if (action == AfterArm) signalWorker();
}
int current_thread() { return 1; }
void clear_wait(int, int result) {
    assert(result == THREAD_AWAKENED);
    ++clears;
    armed = false;
}
int thread_block(int) {
    assert(armed);
    ++blocks;
    if (action == Interrupt) {
        assert(interruptUs < waits.back() * 1000);
        us += interruptUs;
        signalWorker();
        return THREAD_AWAKENED;
    }
    armed = false;
    if (action == Spurious) {
        action = Timeout;
        us += 20000;
        return THREAD_AWAKENED; // No published signal.
    }
    us += waits.back() * 1000;
    if (action == TimeoutRace) signalWorker();
    return THREAD_TIMED_OUT;
}
void IOSleep(unsigned ms) {
    sleeps.push_back(ms);
    us += action == Spurious ? 20000 : ms * 1000;
    action = Timeout;
}
"""

TESTS = r"""
void reset(bool msi = true) {
    assert(!armed && !wake);
    msiArrivals = msi;
    us = lastPoll = polls = blocks = clears = signalCount = observed = 0;
    action = Timeout;
    waits.clear();
    sleeps.clear();
}

void run() {
    reset();
    sleep(0);
    assert(polls == 1 && waits.empty() && sleeps.empty());

    for (bool msi : {false, true}) {
        for (unsigned ms : {1u, 250u, 100u}) {
            reset(msi);
            if (ms == 100) action = Spurious;
            sleep(ms);
            std::vector<unsigned> expected{1};
            if (ms == 250) expected = {100, 100, 50};
            if (ms == 100) expected = {100, 80};
            assert((msi ? waits : sleeps) == expected);
            assert((msi ? sleeps : waits).empty());
            assert(us == ms * 1000 && lastPoll == us && polls == expected.size() + 2);
        }
    }

    reset();
    action = Interrupt;
    interruptUs = 3000;
    sleep(250);
    assert(waits == std::vector<unsigned>{100} && us == 3000);
    assert(lastPoll == us && polls == 2 && observed == 1 && !wake);
    action = Timeout;
    sleep(200);
    assert(us == 203000 && blocks == 3 && lastPoll == us);

    reset();
    action = Interrupt;
    interruptUs = 250;
    for (unsigned ms : {250u, 1u}) {
        for (unsigned i = 0; i < 16; ++i) {
            const auto before = us;
            const auto count = polls;
            sleep(ms);
            assert(us == before + interruptUs && polls == count + 2);
            assert(lastPoll == us && observed == blocks && !wake);
        }
    }
    // lx_delay_ms(50) with lx_pump always idle, four interrupts per ms.
    const auto prior = observed;
    const auto start = us;
    const auto end = now() + 50;
    while (now() < end) sleep(1);
    assert(us - start == 50000 && observed - prior == 200);

    reset();
    signalWorker();
    sleep(250);
    assert(waits.empty() && !wake && polls == 2 && observed == 1);
    for (Action race : {BeforeArm, AfterArm}) {
        reset();
        action = race;
        sleep(250);
        assert(!blocks && clears == 1 && !wake && observed == 1 && polls == 2);
    }

    reset();
    action = TimeoutRace;
    sleep(250);
    assert(us == 100000 && observed == 1 && !wake);
    reset();
    action = Interrupt;
    interruptUs = 3000;
    waitWorker(1000); // Main loop ignores the result and polls next.
    signalWorker();   // New signal after the block and exchange.
    poll();
    assert(observed == 2 && waitWorker(1000) && blocks == 1);
    action = Timeout;
    assert(!waitWorker(1000) && us == 1003000 && !wake);
}
}
int main() { wifi::run(); }
"""


def main():
    source = SOURCE.read_text(encoding="utf-8")
    functions = "\n".join(extract(source, name) for name in ("signalWorker", "waitWorker", "sleep"))
    with tempfile.TemporaryDirectory(prefix="wifi-sleep-") as directory:
        cpp = Path(directory) / "test.cpp"
        exe = cpp.with_suffix(".exe" if os.name == "nt" else "")
        cpp.write_text(STUBS + functions + TESTS, encoding="utf-8", newline="\n")
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra",
                        "-Werror", str(cpp), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True, timeout=10)
    print("PASS: Wi-Fi idle, delay, timeout and worker wake checks")


if __name__ == "__main__":
    main()
