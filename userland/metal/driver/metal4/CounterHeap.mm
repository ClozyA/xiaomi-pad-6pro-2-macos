// SPDX-License-Identifier: BSD-2-Clause-Patent
#import "CounterHeap.h"
#include "../RangeCheck.h"

constexpr NSUInteger entryBytes = sizeof(MTL4TimestampHeapEntry);

@implementation AdrenoCounterHeap

@synthesize label = _label, count = _count, type = _type;

- (instancetype)initWithDevice:(AdrenoDevice *)device descriptor:(MTL4CounterHeapDescriptor *)descriptor {
    if (!(self = [super init])) return nil;
    _count = descriptor.count;
    _type = descriptor.type;
    const auto bytes = checked::byteCount(_count, entryBytes);
    if (!bytes || *bytes > NSUIntegerMax) return nil;
    const MTLResourceOptions options = MTLResourceStorageModeShared | MTLResourceHazardTrackingModeUntracked;
    _entries = (AdrenoBuffer *)[device newBufferWithLength:*bytes options:options];
    return _entries ? self : nil;
}

- (uint64_t)addressOf:(NSUInteger)index {
    return index < _count ? _entries->_address + index * entryBytes : 0;
}

- (NSData *)resolveCounterRange:(NSRange)range {
    const auto bytes = checked::byteRange(range.location, range.length, _count, entryBytes);
    if (!bytes) return nil;
    if (!bytes->length) return [NSData data];
    return [NSData dataWithBytes:static_cast<char *>(_entries.contents) + bytes->offset length:bytes->length];
}
- (void)invalidateCounterRange:(NSRange)range {
    const auto bytes = checked::byteRange(range.location, range.length, _count, entryBytes);
    if (!bytes || !bytes->length) return;
    memset(static_cast<char *>(_entries.contents) + bytes->offset, 0, bytes->length);
}

@end
