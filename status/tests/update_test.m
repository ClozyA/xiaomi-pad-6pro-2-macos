// SPDX-License-Identifier: BSD-2-Clause-Patent
// Link the real menu without starting the application or asking the OS to restart.
#define main mipadtools_main
#import "main.m"
#undef main
#include <assert.h>

typedef void (^Reply)(NSData *, NSURLResponse *, NSError *);
@interface Pending : NSObject
@property (copy) Reply completion;
@property BOOL cancelled;
@end
@implementation Pending
- (void)resume {}
- (void)cancel { self.cancelled = YES; }
- (void)finish:(id)json {
    NSURL *url = [NSURL URLWithString:@"https://example.invalid/"];
    NSHTTPURLResponse *response = [[NSHTTPURLResponse alloc] initWithURL:url statusCode:json ? 200 : 503
                                                             HTTPVersion:nil headerFields:nil];
    self.completion(json ? [NSJSONSerialization dataWithJSONObject:json options:0 error:nil] : nil, response, nil);
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
}
@end

@interface FakeSession : NSObject
@property (strong) Pending *last;
@end
@implementation FakeSession
- (Pending *)dataTaskWithRequest:(NSURLRequest *)request completionHandler:(Reply)reply {
    (void)request;
    self.last = [Pending new];
    self.last.completion = reply;
    return self.last;
}
- (void)invalidateAndCancel {}
@end

static ErhaiUpdateController *checker(NSString *have, BOOL enabled) {
    ErhaiUpdateController *c = [[ErhaiUpdateController alloc] initWithRepository:@"local/fixture"
        currentVersion:have title:@"Local" hint:@"" upgradeURL:nil];
    [c useInstallerChannelIncludingPrereleases:enabled];
    return c;
}

static NSDictionary *release(NSString *tag) {
    return @{@"tag_name":tag, @"prerelease":@([tag containsString:@"-pre."]), @"draft":@NO,
             @"assets":@[@{@"name":@"installer.json", @"state":@"uploaded", @"size":@123},
                         @{@"name":@"installer.img", @"state":@"uploaded", @"size":@456}]};
}

static void sleepReport(ErhaiStatusApp *app) {
    NSMenuItem *item = [app valueForKey:@"sleepItem"];
    NSMenuItem *reserve = [app valueForKey:@"sleepReserveItem"];
    assert(item && reserve && !item.enabled && !reserve.enabled);
    NSMutableDictionary *r = [@{@"wait-ms":@3600000, @"wake":@"lid", @"state":@4, @"ma":@500,
                                @"sample-ms":@3672000, @"used-uah":@510800, @"low-reserve":@1} mutableCopy];
    [app refreshSleepReport:r];
    assert(!item.hidden && !reserve.hidden && [item.title containsString:@"01:00:00 · 开盖 · 平均 500 mA"]);
    assert([item.title containsString:@"510.8 mAh"] && [reserve.title containsString:@"8 小时"]);
    r[@"low-reserve"] = @0;
    [app refreshSleepReport:r];
    assert(reserve.hidden);
    [r removeObjectForKey:@"used-uah"];
    [app refreshSleepReport:r];
    assert([item.title containsString:@"510.0 mAh"] && reserve.hidden);
    for (id ms in @[@0, @(-1), NSNull.null]) {
        r[@"sample-ms"] = ms;
        [app refreshSleepReport:r];
        assert([item.title containsString:@"500 mA"] && ![item.title containsString:@"mAh"]);
    }
    [r removeObjectForKey:@"sample-ms"];
    [app refreshSleepReport:r];
    assert([item.title containsString:@"500 mA"] && ![item.title containsString:@"mAh"]);
    r[@"sample-ms"] = @3600000;
    r[@"used-uah"] = @500000;
    r[@"low-reserve"] = @1;
    for (NSNumber *state in @[@0, @1, @2, @3, @99]) {
        r[@"state"] = state;
        [app refreshSleepReport:r];
        assert(![item.title containsString:@"mA"] && reserve.hidden);
    }
    r[@"state"] = @4;
    [r removeObjectForKey:@"ma"];
    [app refreshSleepReport:r];
    assert([item.title containsString:@"数据不足"] && reserve.hidden);
    [app refreshSleepReport:nil];
    assert(item.hidden && reserve.hidden);
    puts("PASS: sleep menu, direct gauge delta, legacy samples, missing values, reserve and state transitions");
}

static void menu(ErhaiPrefStore *store) {
    assert(store.prefs.flags[ErhaiFlagReceivePrereleases]);
    ErhaiUpdateController *c = checker(@"0.4.1", YES);
    FakeSession *session = [FakeSession new];
    [c setValue:session forKey:@"session"];
    c.mirrorManifestURL = @"https://example.invalid/installer.json";
    ErhaiStatusApp *app = [ErhaiStatusApp new];
    [app setValue:store forKey:@"store"];
    [app setValue:c forKey:@"platformUpdater"];
    [app buildMoreMenu];
    sleepReport(app);
    __weak ErhaiStatusApp *weakApp = app;
    c.onStateChange = ^{ [weakApp refreshUpdateState]; };
    NSMenuItem *item = [app valueForKey:@"prereleaseItem"];
    assert(item.action == @selector(togglePrereleases:) && item.state == NSControlStateValueOn);
    NSDictionary *mirror = @{@"version":@"0.4.3", @"size":@456,
        @"sha256":[@"" stringByPaddingToLength:64 withString:@"a" startingAtIndex:0]};
    [c checkNow];
    Pending *oldMirror = session.last;
    [app togglePrereleases:item];
    assert(oldMirror.cancelled && item.state == NSControlStateValueOff);
    Pending *current = session.last;
    [oldMirror finish:mirror];
    assert(c.state == ErhaiUpdateStateChecking && session.last == current);
    [current finish:mirror];
    assert([c.latestAvailableVersion isEqual:@"0.4.3"] && [c.installerTarget isEqual:@"update"]);
    [app togglePrereleases:item];
    assert(!c.latestAvailableVersion && !c.installerTarget && c.state == ErhaiUpdateStateChecking);
    [session.last finish:mirror];
    assert(c.state == ErhaiUpdateStateChecking);
    [session.last finish:@[release(@"0.5.0-pre.2"), release(@"0.5.0-pre.10"), release(@"0.4.1")]];
    assert([c.latestAvailableVersion isEqual:@"0.5.0-pre.10"] && [c.installerTarget isEqual:@"update-pre"]);
    [c checkNow];
    [session.last finish:nil];
    Pending *oldList = session.last;
    [app togglePrereleases:item];
    assert(oldList.cancelled && !c.latestAvailableVersion && !c.installerTarget);
    [session.last finish:nil];
    [session.last finish:@[release(@"0.5.0-pre.10"), release(@"0.4.1")]];
    [oldList finish:@[release(@"0.5.0-pre.10")]];
    assert(c.state == ErhaiUpdateStateUpToDate && !c.latestAvailableVersion && !c.installerTarget);
    [c checkNow];
    [session.last finish:nil];
    [session.last finish:nil];
    assert(c.state == ErhaiUpdateStateFailed && !c.installerTarget);
    assert(!store.prefs.flags[ErhaiFlagReceivePrereleases]);
    puts("PASS: default, menu, immediate recheck, delayed mirror/list replies, numeric order and offline state");
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
        if (argc == 2 && !strcmp(argv[1], "menu")) {
            [NSApplication sharedApplication];
            [defaults removeObjectForKey:@"ReceivePrereleases"];
            menu([[ErhaiPrefStore alloc] initWithProfileDefaults:@{}]);
        } else if (argc == 2 && !strcmp(argv[1], "saved")) {
            ErhaiPrefStore *store = [[ErhaiPrefStore alloc] initWithProfileDefaults:@{}];
            assert(!store.prefs.flags[ErhaiFlagReceivePrereleases]);
            [store reset];
            assert(store.prefs.flags[ErhaiFlagReceivePrereleases]);
            puts("PASS: disabled setting survived relaunch, reset restored enabled");
        } else {
            // Only the loopback server of check-update-flow.py is used here.
            assert(argc == 4 && atoi(argv[1]) > 0);
            NSString *base = [NSString stringWithFormat:@"http://127.0.0.1:%d/", atoi(argv[1])];
            ErhaiUpdateController *c = checker(@(argv[2]), atoi(argv[3]) != 0);
            c.mirrorManifestURL = [base stringByAppendingString:@"cnb/latest/download/installer.json"];
            [c setValue:[base stringByAppendingString:@"api?per_page=100"] forKey:@"endpoint"];
            [c checkNow];
            NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:5];
            while (c.state == ErhaiUpdateStateChecking && deadline.timeIntervalSinceNow > 0)
                [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
            assert(c.state == ErhaiUpdateStateAvailable || c.state == ErhaiUpdateStateUpToDate);
            printf("%s %s\n", c.latestAvailableVersion.UTF8String ?: "-", c.installerTarget.UTF8String ?: "-");
        }
        [defaults removeObjectForKey:@"LastUpdateCheck.local/fixture"];
    }
    return 0;
}
