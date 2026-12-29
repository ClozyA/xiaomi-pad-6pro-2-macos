// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "../backend/sampler_cache.h"
#include <cassert>
#include <limits>

using namespace adreno;

// Mirror the ABI without pulling in Vulkan. The production instantiation checks the same offsets.
struct State {
    uint8_t modes[12];
    float lodMin, lodMax, lodBias;
};

int main() {
    SamplerCache cache;
    unsigned calls = 0;
    auto create = [&] { ++calls; return 7u; };
    State zero{};
    const auto key = *SamplerKey::from(zero);
    assert(cache.reserve(zero, create) == 7);
    for (auto field : {&State::lodMin, &State::lodMax, &State::lodBias}) {
        State other{};
        other.*field = -0.0f;
        auto negative = SamplerKey::from(other);
        assert(negative && *negative == key && SamplerHash{}(*negative) == SamplerHash{}(key));
        assert(cache.reserve(other, create) == 7);
        assert(!cache.release(7));
        other.*field = std::numeric_limits<float>::quiet_NaN();
        assert(!cache.reserve(other, create));
        other.*field = 1.0f;
        assert(SamplerKey::from(other) != key);
    }
    assert(calls == 1 && cache.samplers.size() == 1);
    assert(cache.release(7));
    assert(cache.samplers.empty() && cache.samplerAt.empty());
    zero.modes[11] = 1;
    assert(SamplerKey::from(zero) != key);
    assert(!cache.reserve(zero, [] { return 0u; }));
    assert(cache.reserve(zero, create) == 7 && calls == 2);
    cache.samplers.clear();
    assert(!cache.release(7));
    assert(cache.samplerAt.contains(7));
    assert(cache.release(8)); // ordinary texture
}
