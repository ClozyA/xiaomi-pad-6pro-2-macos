// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <utility>
#include <vector>

template<class Command, class Surface, class Point, class Work> struct SubmissionBatch {
    std::vector<Command> commands;
    std::vector<Surface> surfaces;
    std::vector<Point> waits, signals;
    std::vector<Work> finished;

    bool splitBefore(const auto &segment) const {
        return !segment.waits.empty() && (!commands.empty() || !finished.empty());
    }

    // A signal ends the batch immediately after this segment.
    bool append(const auto &segment, bool failed) {
        if (segment.commands && !failed) commands.push_back(segment.commands);
        waits.insert(waits.end(), segment.waits.begin(), segment.waits.end());
        signals.insert(signals.end(), segment.signals.begin(), segment.signals.end());
        return !segment.signals.empty();
    }

    void signalOnRefusal(auto signal) const {
        for (const Point &point : signals) signal(point);
    }

    // Retirement owns finished work even on refusal. Keep the other four allocations for the next segment.
    void retire(auto &retirement) {
        retirement.push(std::move(finished));
        finished.clear();
        commands.clear();
        surfaces.clear();
        waits.clear();
        signals.clear();
    }
};
