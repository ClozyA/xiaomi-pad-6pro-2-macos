// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "device.h"
#include "tu_shader.h"
#include TU_BUILTIN_SHADERS                            // which builtin_shaders.cc wrote

namespace adreno {

static_assert(std::size(adreno_conversions) == conversionCount);

static VkPipeline makeConversion(Device *d, std::span<const uint8_t> code) {
    ShaderCode *shader = loadShader(d, code);
    if (!shader)
        return VK_NULL_HANDLE;
    const ShaderLink stage = link(shader);
    const VkComputePipelineCreateInfo info = {
        .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .flags = VK_PIPELINE_CREATE_DESCRIPTOR_BUFFER_BIT_EXT,
        .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .pNext = &stage, .stage = VK_SHADER_STAGE_COMPUTE_BIT,
                  .pName = "main"},
        .layout = d->layout,
    };
    VkPipeline pipeline = VK_NULL_HANDLE;
    vkCreateComputePipelines(d->handle, VK_NULL_HANDLE, 1, &info, nullptr, &pipeline);
    freeShader(d, shader);                             // the pipeline has its own reference
    return pipeline;
}

// The compositor needs Turn even when the process never uses coded textures
// or indirect commands. Don't make a failure in any other pipeline fatal to it.
bool canConvert(Device *d, Conversion conversion) {
    const size_t i = size_t(conversion);
    if (i >= conversionCount) return false;
    State &s = state(d);
    auto &slot = s.conversions[i];
    if (slot.load(std::memory_order_acquire)) return true;
    std::lock_guard lock(s.conversionsMutex);
    if (slot.load(std::memory_order_relaxed)) return true;
    VkPipeline pipeline = makeConversion(d, {adreno_conversions[i].data, adreno_conversions[i].size});
    if (!pipeline) return false;                       // a later request can try again
    slot.store(pipeline, std::memory_order_release);
    return true;
}

void convert(Device *d, VkCommandBuffer commands, Conversion conversion, uint64_t rows, uint32_t width, uint32_t height) {
    VkPipeline pipeline = state(d).conversions[size_t(conversion)].load(std::memory_order_acquire);
    vkCmdBindPipeline(commands, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdPushConstants(commands, d->layout, VK_SHADER_STAGE_ALL, shader::recordAddressOffset(shader::Stage::Compute), sizeof rows, &rows);
    constexpr uint32_t side = conversionThreads;
    dispatch(commands, {.threadsPerThreadgroup = {side, side, 1}, .threadsPerGrid = {width, height, 1}});
}

}  // namespace adreno
