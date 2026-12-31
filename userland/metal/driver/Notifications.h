// SPDX-License-Identifier: BSD-2-Clause-Patent
// Tells listeners when shared events reach values, however many wait: one thread sleeps in the kernel for as many events as one call can
// name, each at the lowest value someone wants to hear of, and there are more threads only for more events than that. A thread nobody has
// anything to hear from sleeps outside of the kernel, where the GPU's work does not wake it. KERNEL has the events and the sleep;
// userland/metal/tests/notifications.cpp has its own.
#pragma once
#include <algorithm>
#include <condition_variable>
#include <list>
#include <functional>
#include <map>
#include <mutex>
#include <stdint.h>
#include <vector>

template <typename Kernel> class Notifications {
public:
    using Event = typename Kernel::Event;              // kept for as long as someone wants to hear of it
    // Called once, on a thread that must go on at once. Not a block: a caller's is on its stack, and moving it here would not copy it.
    using Notice = std::function<void()>;
    struct Point {
        Event event;
        uint64_t value;
    };

    explicit Notifications(Kernel kernel = {}) : _kernel(kernel) {}

    // False if the alarm or its worker could not be created.
    bool add(Event event, uint64_t value, Notice notice) {
        if (_kernel.value(event) >= value) {
            notice();
            return true;
        }
        std::lock_guard lock(_lock);
        const auto [sleeper, wanted] = placeFor(event);
        if (!sleeper) return false;
        const bool lowest = wanted->notices.empty() || value < wanted->notices.begin()->first;
        wanted->notices.emplace(value, std::move(notice));
        if (!lowest) return true;
        if (sleeper->state == State::Away) _kernel.ring(sleeper->alarm, ++sleeper->rung);
        else sleeper->someone.notify_one();
        return true;
    }

private:
    struct Wanted {
        Event event;
        std::multimap<uint64_t, Notice> notices;       // by the value each is for
    };
    enum class State { Idle, Away, Failed };
    struct Sleeper {
        typename Kernel::Alarm alarm;                  // an event of its own, to wake it for a new point
        uint64_t rung = 0;                             // the alarm's value
        State state = State::Idle;                     // Away while telling and waiting in the kernel
        std::condition_variable someone;
        std::vector<Wanted> wanted;
    };

    std::pair<Sleeper *, Wanted *> placeFor(const Event &event) {
        Sleeper *room = nullptr;
        for (Sleeper &one : _sleepers) {
            const auto known = std::ranges::find(one.wanted, event, &Wanted::event);
            if (known != one.wanted.end()) return {&one, &*known};
            if (!room && one.wanted.size() < Kernel::mostPoints) room = &one;
        }
        if (!room) {
            auto alarm = _kernel.makeAlarm();
            if (!alarm) return {};
            auto slot = _sleepers.emplace(_sleepers.end());
            room = &*slot;
            room->alarm = alarm;
            if (!_kernel.start([this, slot] { run(slot); })) {
                _sleepers.erase(slot);
                _kernel.freeAlarm(alarm);
                return {};
            }
        }
        room->wanted.push_back({event, {}});
        return {room, &room->wanted.back()};
    }

    void run(typename std::list<Sleeper>::iterator slot) {
        Sleeper &sleeper = *slot;
        std::unique_lock lock(_lock);
        for (;;) {
            std::vector<Notice> due;
            std::vector<Point> points;
            for (Wanted &one : sleeper.wanted) {
                const auto later = one.notices.upper_bound(_kernel.value(one.event));
                for (auto notice = one.notices.begin(); notice != later; ++notice) due.push_back(std::move(notice->second));
                one.notices.erase(one.notices.begin(), later);
                if (!one.notices.empty()) points.push_back({one.event, one.notices.begin()->first});
            }
            std::erase_if(sleeper.wanted, [](const Wanted &one) { return one.notices.empty(); });
            if (due.empty() && points.empty()) {
                sleeper.someone.wait(lock, [&] { return !sleeper.wanted.empty(); });
                continue;
            }
            const uint64_t ring = sleeper.rung + 1;
            sleeper.state = State::Away;
            lock.unlock();
            for (const Notice &notice : due) notice();
            due.clear();                               // what a client's notice holds may take the client's locks as it goes
            const bool going = points.empty() || _kernel.sleep(points, sleeper.alarm, ring);
            lock.lock();
            sleeper.state = going ? State::Idle : State::Failed;
            if (sleeper.state == State::Failed) {
                // Only live sleepers belong to _sleepers. Retire the entire node atomically,
                // then drop the alarm and pending notices without calling them or holding _lock.
                std::list<Sleeper> failed;
                failed.splice(failed.end(), _sleepers, slot);
                lock.unlock();
                _kernel.freeAlarm(sleeper.alarm);
                return;
            }
        }
    }

    Kernel _kernel;
    std::mutex _lock;
    std::list<Sleeper> _sleepers;                     // which stay where they are
};
