// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "device.h"

namespace adreno {

uint64_t Jobs::completedThrough() {
    return advance([](Queue *queue, uint64_t value) {
        return completed(queue) >= value || kernel::lost();
    }, drop);
}

Queue *Jobs::open(tu_device *device) {
    auto *queue = new Queue{};
    if (kernel::call(GpuMethodQueueCreate, nullptr, 0, &queue->kernel, sizeof(queue->kernel)) != KERN_SUCCESS) {
        delete queue;
        return nullptr;
    }
    const VkDeviceQueueCreateInfo info = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1};
    std::lock_guard lock(mutex);
    if (tu_queue_init(device, &queue->tu, TU_QUEUE_GFX, VK_QUEUE_GLOBAL_PRIORITY_MEDIUM, 0, &info, nullptr) != VK_SUCCESS) {
        kernel::call(GpuMethodClose, GpuHandle{queue->kernel.handle});
        delete queue;
        return nullptr;
    }
    return queue;
}

void Jobs::close(Queue *queue) {
    std::lock_guard lock(mutex);
    queue->closed = true;
    if (!queue->unfinished)
        drop(queue);
}

void Jobs::drop(Queue *queue) {
    tu_queue_finish(&queue->tu);
    kernel::call(GpuMethodClose, GpuHandle{queue->kernel.handle});
    delete queue;
}

}  // namespace adreno
