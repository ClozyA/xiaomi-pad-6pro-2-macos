// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <cstddef>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

// The vector defines submission order. Indices survive its reallocations.
template<class Use> class BatchSurfaces {
    static constexpr std::size_t linearLimit = 16;
    std::vector<Use> entries;
    std::optional<std::unordered_map<decltype(Use::surface), std::size_t>> index;

public:
    const std::vector<Use> &uses() const { return entries; }

    void add(Use use) {
        if (!index) {
            for (auto &known : entries) {
                if (known.surface == use.surface) {
                    known.written |= use.written;
                    return;
                }
            }
            if (entries.size() < linearLimit) {
                entries.push_back(use);
                return;
            }
            index.emplace();
            index->reserve(2 * linearLimit);
            for (std::size_t i = 0; i < entries.size(); ++i) index->emplace(entries[i].surface, i);
        }
        const auto [pos, inserted] = index->try_emplace(use.surface, entries.size());
        if (inserted) entries.push_back(use);
        else entries[pos->second].written |= use.written;
    }

    void clear() {
        entries.clear();
        index.reset();
    }
};

template<class Command, class Surface, class Point, class Work> struct SubmissionBatch {
    std::vector<Command> commands;
    BatchSurfaces<Surface> surfaces;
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
