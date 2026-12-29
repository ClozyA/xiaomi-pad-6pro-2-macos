// SPDX-License-Identifier: BSD-2-Clause-Patent
// The compositor's frames on the panel, which shows one place in memory. The display driver hands a frame out as soon as the compositor wants
// it shown; naming its surface puts the copy behind the job that draws it. What is refused here, the display driver copies with the CPU.
#include "device.h"
#include "screen_rows.h"

namespace adreno {

namespace {

struct Screen {
    Device *device;
    Queue *queue;
    GpuScreen shape;
    Allocation pixels, record;
    VkCommandBuffer turn;
};

bool makeScreen(Device *d, Screen *out) {
    *out = {.device = d};
    if (kernel::call(GpuMethodScreen, nullptr, 0, &out->shape, sizeof(out->shape)) != KERN_SUCCESS ||
        !canConvert(d, Conversion::Turn) || importScreen(d, &out->pixels) != KERN_SUCCESS)
        return false;
    if (uint64_t(out->shape.bytes_per_row) * out->shape.height <= out->pixels.bytes &&
        allocate(d, sizeof(ScreenRows), alignof(ScreenRows), Storage::Shared, &out->record)) {
        if ((out->queue = makeQueue(d)))
            return true;
        free(d, out->record);
    }
    free(d, out->pixels);
    return false;
}

// Only a full frame on its side is turned.
bool fits(const Screen &screen, const GpuFrame &frame) {
    const uint32_t pixel = frame.format == GpuFrameBgra ? 4 : 8;
    return (frame.format == GpuFrameBgra || frame.format == GpuFrameHalfLinear || frame.format == GpuFrameHalfEncoded) &&
           frame.width == screen.shape.height && frame.height == screen.shape.width && frame.width % screenBlock == 0 &&
           frame.height % screenBlock == 0 && frame.bytes_per_row / pixel >= frame.width && frame.bytes_per_row % 4 == 0;
}

// Only the record address and panel dimensions are encoded. The source address,
// stride and format live in ScreenRows and are replaced after the preceding wait.
bool prepareTurn(Screen &screen) {
    if (screen.turn)
        return true;
    Device *d = screen.device;
    screen.turn = begin(d, VK_COMMAND_BUFFER_LEVEL_PRIMARY, nullptr, true);
    if (!screen.turn)
        return false;
    convert(d, screen.turn, Conversion::Turn, screen.record.address, screen.shape.width / screenBlock, screen.shape.height / screenBlock);
    if (vkEndCommandBuffer(screen.turn) == VK_SUCCESS)
        return true;
    recycle(d, screen.turn);
    screen.turn = VK_NULL_HANDLE;
    return false;
}

bool show(Screen &screen, const GpuFrame &frame) {
    Device *d = screen.device;
    Allocation pixels;
    if (!fits(screen, frame) || importFrame(d, frame.sequence, &pixels) != KERN_SUCCESS)
        return false;
    uint64_t value = 0;
    if (uint64_t(frame.bytes_per_row) * frame.height <= pixels.bytes && prepareTurn(screen)) {
        // The job before was waited for, so nothing reads the record.
        *static_cast<ScreenRows *>(screen.record.contents) = {
            .frame = pixels.address,
            .screen = screen.pixels.address,
            .frameBytesPerRow = frame.bytes_per_row,
            .screenBytesPerRow = screen.shape.bytes_per_row,
            .width = screen.shape.width,
            .half = frame.format != GpuFrameBgra,
            .linear = frame.format == GpuFrameHalfLinear,
        };
        const SurfaceUse use = {pixels.memory, false};
        value = submit(d, screen.queue, {&screen.turn, 1}, {&use, 1}, {}, {});
    }
    const bool shown = value && wait(d, screen.queue, value, UINT64_MAX) && newestFault(screen.queue) < value;
    if (!shown && screen.turn) {
        recycle(d, screen.turn);
        screen.turn = VK_NULL_HANDLE;
    }
    free(d, pixels);
    return shown;
}

}  // namespace

void showFrames(Device *d) {
    Screen screen;
    if (!makeScreen(d, &screen))
        return;
    while (!lost(d)) {
        GpuFrame frame;
        const kern_return_t result = kernel::call(GpuMethodFrameWait, GpuFrameWait{1000}, &frame);
        if (result == kIOReturnTimeout)
            continue;
        if (result != KERN_SUCCESS)
            break;
        const kern_return_t status = show(screen, frame) ? KERN_SUCCESS : kIOReturnError;
        kernel::call(GpuMethodFrameDone, GpuFrameDone{.sequence = frame.sequence, .status = uint32_t(status)});
    }
    kernel::call(GpuMethodFrameDone, GpuFrameDone{});  // no more from here
    if (screen.turn)
        recycle(d, screen.turn);
    freeQueue(d, screen.queue);
    free(d, screen.record);
    free(d, screen.pixels);
}

}  // namespace adreno
