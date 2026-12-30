// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <type_traits>
#include <unordered_map>

namespace adreno {

// The shader ABI has twelve byte fields followed by three IEEE binary32 LODs.
// Compare normalized words so hashing and equality use exactly the same bits.
struct SamplerKey {
    std::array<uint32_t, 6> words;
    bool operator==(const SamplerKey &) const = default;

    template<class State>
    static std::optional<SamplerKey> from(const State &state) {
        static_assert(std::is_trivially_copyable_v<State> && sizeof(State) == 24);
        static_assert(offsetof(State, lodMin) == 12 && offsetof(State, lodMax) == 16 && offsetof(State, lodBias) == 20);
        auto key = std::bit_cast<SamplerKey>(state);
        for (size_t i = 3; i < key.words.size(); ++i) {
            const auto magnitude = key.words[i] & 0x7fffffffU;
            if (magnitude > 0x7f800000U)
                return std::nullopt; // NaN
            if (!magnitude)
                key.words[i] = 0;
        }
        return key;
    }
};

struct SamplerHash {
    size_t operator()(const SamplerKey &key) const noexcept {
        size_t hash = 0;
        for (auto word : key.words)
            hash ^= word + 0x9e3779b9U + (hash << 6) + (hash >> 2);
        return hash;
    }
};

// Called under the heap lock. A missing reverse entry denotes a non-sampler slot.
struct SamplerCache {
    struct Sampler { uint32_t slot, uses; };
    std::unordered_map<SamplerKey, Sampler, SamplerHash> samplers;
    std::unordered_map<uint32_t, SamplerKey> samplerAt;

    template<class State, class Create>
    uint32_t reserve(const State &state, Create create) {
        auto key = SamplerKey::from(state);
        if (!key)
            return 0;
        if (auto found = samplers.find(*key); found != samplers.end()) {
            ++found->second.uses;
            return found->second.slot;
        }
        const uint32_t slot = create();
        if (slot) {
            samplers.emplace(*key, Sampler{slot, 1});
            samplerAt.emplace(slot, *key);
        }
        return slot;
    }

    bool release(uint32_t slot) {
        auto sampler = samplerAt.find(slot);
        if (sampler == samplerAt.end())
            return true;
        auto shared = samplers.find(sampler->second);
        // Keep an inconsistent slot out of the free list: it may still have users.
        if (shared == samplers.end() || shared->second.slot != slot)
            return false;
        if (--shared->second.uses)
            return false;
        samplers.erase(shared);
        samplerAt.erase(sampler);
        return true;
    }
};

} // namespace adreno
