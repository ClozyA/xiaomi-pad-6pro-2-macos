// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <CoreLocation/CoreLocation.h>
#import <Foundation/Foundation.h>
#import <dispatch/dispatch.h>
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>

#include "LocationFallbackPolicy.h"

// Resolve the private class at runtime, without linking a private class symbol.
@protocol LocationSimulation <NSObject>
- (void)clearSimulatedLocations;
- (void)appendSimulatedLocation:(CLLocation *)location;
- (void)startLocationSimulation;
- (void)stopLocationSimulation;
- (void)setLocationInterval:(double)seconds;
- (void)setLocationRepeatBehavior:(unsigned char)behavior;
- (void)flush;
- (BOOL)flushSynchronouslyWithTimeout:(double)timeout isSimulationRunning:(BOOL *)running;
- (BOOL)isSimulationRunningSynchronouslyWithTimeout:(double)timeout isSimulationRunning:(BOOL *)running;
@end

static NSString *const preferences = @"/Library/Preferences/org.unixnu.location-fallback.plist";

// CoreLocation can be present without the private simulation interface.
static id<LocationSimulation> newSimulation(void)
{
    Class cls = NSClassFromString(@"CLSimulationManager");
    SEL required[] = {
        @selector(clearSimulatedLocations), @selector(appendSimulatedLocation:),
        @selector(startLocationSimulation), @selector(stopLocationSimulation),
        @selector(setLocationInterval:), @selector(setLocationRepeatBehavior:),
        @selector(flush), @selector(flushSynchronouslyWithTimeout:isSimulationRunning:),
        @selector(isSimulationRunningSynchronouslyWithTimeout:isSimulationRunning:),
    };
    for (size_t i = 0; i < sizeof required / sizeof required[0]; ++i) {
        if (![cls instancesRespondToSelector:required[i]]) return nil;
    }
    return [cls new];
}

static double number(id value)
{
    if (![value isKindOfClass:NSNumber.class] || CFGetTypeID((__bridge CFTypeRef)value) == CFBooleanGetTypeID())
        return NAN;
    return [value doubleValue];
}

static LocationConfig readConfig(void)
{
    NSError *error = nil;
    NSDictionary *p = [NSDictionary dictionaryWithContentsOfURL:[NSURL fileURLWithPath:preferences] error:&error];
    // A missing file selects defaults. Do not override an opt-out on a failed read.
    BOOL missing = [error.domain isEqualToString:NSCocoaErrorDomain] && error.code == NSFileReadNoSuchFileError;
    id flag = p[@"Enabled"];
    bool flagIsTrue = flag && CFGetTypeID((__bridge CFTypeRef)flag) == CFBooleanGetTypeID() && [flag boolValue];
    bool enabled = locationEnabled(missing, p != nil, flag != nil, flagIsTrue);
    return locationConfig(enabled, number(p[@"Latitude"]), number(p[@"Longitude"]), number(p[@"HorizontalAccuracy"]),
                          number(p[@"ProbeTimeoutSeconds"]), number(p[@"RefreshIntervalSeconds"]));
}

@interface LocationFallback : NSObject <CLLocationManagerDelegate> {
    LocationConfig config;
    LocationState state;
    CLLocationManager *probe;
    id<LocationSimulation> simulation;
    NSTimer *timer;
}
- (void)reload:(BOOL)force;
- (void)shutdown;
@end

@implementation LocationFallback

- (void)cancelProbeAndTimer
{
    [timer invalidate];
    timer = nil;
    probe.delegate = nil;
    [probe stopUpdatingLocation];
    probe = nil;
}

- (void)shutdown
{
    [self cancelProbeAndTimer];
    if (!simulation) simulation = newSimulation();
    if (!simulation) return;
    [simulation stopLocationSimulation];
    [simulation clearSimulatedLocations];
    [simulation flush];
    BOOL running = NO;
    if (![simulation flushSynchronouslyWithTimeout:1.0 isSimulationRunning:&running] || running)
        NSLog(@"Location simulation stop unconfirmed");
    simulation = nil;
}

- (void)publish
{
    BOOL running = NO;
    if (![simulation isSimulationRunningSynchronouslyWithTimeout:1.0 isSimulationRunning:&running] || !running) {
        // A locationd restart may have invalidated the old XPC connection.
        simulation = newSimulation();
        if (!simulation) return;
        running = NO;
    }
    CLLocationCoordinate2D point = CLLocationCoordinate2DMake(config.latitude, config.longitude);
    CLLocation *location = [[CLLocation alloc] initWithCoordinate:point altitude:43.5
        horizontalAccuracy:config.accuracy verticalAccuracy:10.0 timestamp:[NSDate date]];
    [simulation clearSimulatedLocations];
    [simulation setLocationInterval:config.refresh];
    [simulation setLocationRepeatBehavior:1];
    [simulation appendSimulatedLocation:location];
    if (!running) [simulation startLocationSimulation];
    [simulation flush];
}

- (void)step:(LocationEvent)event
{
    state = locationNext(state, event, config.enabled);
    switch (state) {
    case LocationOff:
        [self shutdown];
        return;
    case LocationProbe:
        [self shutdown];
        probe = [CLLocationManager new];
        probe.delegate = self;
        probe.desiredAccuracy = kCLLocationAccuracyHundredMeters;
        [probe startUpdatingLocation];
        break;
    case LocationReal:
        [self cancelProbeAndTimer];
        break;
    case LocationFixed:
        [self cancelProbeAndTimer];
        [self publish];
        break;
    }
    double delay = locationDelay(state, config);
    __weak LocationFallback *weakJob = self;
    timer = [NSTimer scheduledTimerWithTimeInterval:delay repeats:NO block:^(NSTimer *fired) {
        LocationFallback *job = weakJob;
        if (job && fired == job->timer) [job step:Timer];
    }];
    if (state == LocationFixed) timer.tolerance = MIN(5.0, delay / 10);
}

- (void)reload:(BOOL)force
{
    LocationConfig next = readConfig();
    if (!force && !locationChanged(config, next)) return;
    config = next;
    [self step:Reload];
}

- (void)locationManager:(CLLocationManager *)manager didUpdateLocations:(NSArray<CLLocation *> *)locations
{
    if (manager != probe) return;
    for (CLLocation *fix in locations.reverseObjectEnumerator) {
        if (realFix(fix.coordinate.latitude, fix.coordinate.longitude, fix.horizontalAccuracy,
                    -fix.timestamp.timeIntervalSinceNow, fix.sourceInformation.isSimulatedBySoftware)) {
            [self step:Fix];
            return;
        }
    }
    // A cached or simulated first update is not a real fix. Keep the deadline.
}

- (void)locationManager:(CLLocationManager *)manager didFailWithError:(NSError *)error
{
    if (manager != probe) return;
    NSLog(@"Location probe failed: %@ %ld", error.domain, (long)error.code);
    [self step:Failure];
}
@end

// Watch the directory too: defaults creates or atomically replaces the plist.
static dispatch_source_t watch(NSString *path, dispatch_block_t changed)
{
    int fd = open(path.fileSystemRepresentation, O_EVTONLY | O_CLOEXEC);
    if (fd < 0) return nil;
    dispatch_source_t source = dispatch_source_create(DISPATCH_SOURCE_TYPE_VNODE, fd,
        DISPATCH_VNODE_WRITE | DISPATCH_VNODE_DELETE | DISPATCH_VNODE_RENAME, dispatch_get_main_queue());
    if (!source) { close(fd); return nil; }
    dispatch_source_set_event_handler(source, changed);
    dispatch_source_set_cancel_handler(source, ^{ close(fd); });
    dispatch_resume(source);
    return source;
}

int main(void)
{
    @autoreleasepool {
        LocationFallback *job = [LocationFallback new];
        static dispatch_source_t signals[3], directory, file;
        const int numbers[] = { SIGHUP, SIGTERM, SIGINT };
        for (int i = 0; i < 3; ++i) {
            int sig = numbers[i];
            signal(sig, SIG_IGN);
            signals[i] = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, sig, 0, dispatch_get_main_queue());
            if (!signals[i]) return 1;
            dispatch_source_set_event_handler(signals[i], ^{
                if (sig == SIGHUP) [job reload:YES];
                else {
                    [job shutdown];
                    exit(0);
                }
            });
            dispatch_resume(signals[i]);
        }
        dispatch_block_t changed = ^{ [job reload:NO]; };
        dispatch_block_t reopen = ^{
            if (file) dispatch_source_cancel(file);
            file = watch(preferences, changed);
            changed();
        };
        directory = watch(preferences.stringByDeletingLastPathComponent, reopen);
        if (!directory) NSLog(@"Cannot watch /Library/Preferences for location settings");
        file = watch(preferences, changed);
        [job reload:YES];
        [[NSRunLoop mainRunLoop] addPort:[NSMachPort port] forMode:NSDefaultRunLoopMode];
        [[NSRunLoop mainRunLoop] run];
        [job shutdown];
    }
    return 0;
}
