// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#import "CUAReceiver.h"
#import "FBSession.h"
#import "FBW3CActionsSynthesizer.h"
#import "FBXCTestDaemonsProxy.h"
#import "XCUIDevice+FBHelpers.h"
#import "XCSynthesizedEventRecord.h"

static inline XCSynthesizedEventRecord *CUATouchRecord(FBSession *session, XCUIApplication *app,
                                                        NSArray *group, NSError **error) {
  FBW3CActionsSynthesizer *synth = [[FBW3CActionsSynthesizer alloc] initWithActions:group
                                                                   forApplication:app
                                                                     elementCache:session.elementCache
                                                                            error:error];
  return [synth synthesizeWithError:error];
}

// The previous lift can move a control or recycle its cell. Only refresh
// deferred endpoints and stationary samples attached to those endpoints.
// Never re-find by label or adjust the path of a finger already down.
static inline BOOL CUARefreshTouch(XCUIApplication *app, NSArray *group, BOOL started) {
  NSMutableSet<NSString *> *wanted = [NSMutableSet set];
  for (NSDictionary *source in group) {
    NSNumber *keyboard = source[@"cuaKeyboard"];
    if (keyboard && keyboard.boolValue != app.keyboards.firstMatch.exists) {
      CUARejectInput(started, @"The keyboard changed before a screenshot contact.");
    }
    for (NSDictionary *target in [source[@"cuaTargets"] allValues]) {
      [wanted addObject:target[@"node"]];
      if (target[@"cell"]) [wanted addObject:target[@"cell"]];
    }
  }
  if (!wanted.count) return NO;

  // Use the same AX identity and coordinate projection as CUASnapshot.h.
  // Per-element queries may have expired despite a stable native receiver.
  NSMutableDictionary<NSString *, FBXCElementSnapshotWrapper *> *items = [NSMutableDictionary dictionary];
  id<FBXCElementSnapshot> root = app.fb_standardSnapshot;
  for (id<FBXCElementSnapshot> node in [@[root] arrayByAddingObjectsFromArray:root._allDescendants]) {
    FBXCElementSnapshotWrapper *item = [FBXCElementSnapshotWrapper ensureWrapped:node];
    NSString *uid = item.wdUID;
    if (uid && [wanted containsObject:uid]) items[uid] = item;
  }
  BOOL moved = NO;
  for (NSDictionary *source in group) {
    NSMutableArray *steps = source[@"actions"];
    NSDictionary *targets = source[@"cuaTargets"];
    for (NSString *key in targets) {
      NSDictionary *target = targets[key];
      FBXCElementSnapshotWrapper *item = items[target[@"node"]];
      if (target[@"cell"] && ![items[target[@"cell"]].wdName isEqual:target[@"record"]]) {
        CUARejectInput(started, @"The original list item was replaced before the next contact.");
      }
      CGRect visible = CGRectIntersection(item.wdFrame, root.frame);
      if (!item.isWDEnabled || CGRectIsEmpty(visible)) {
        CUARejectInput(started, @"The original touch receiver is no longer available.");
      }
      CGPoint point = CGPointMake(floor(CGRectGetMidX(visible)), floor(CGRectGetMidY(visible)));
      NSUInteger index = key.integerValue;
      NSMutableDictionary *step = [steps[index] mutableCopy];
      if (point.x != [step[@"x"] doubleValue] || point.y != [step[@"y"] doubleValue]) {
        step[@"x"] = @(point.x);
        step[@"y"] = @(point.y);
        steps[index] = step;
        moved = YES;
      }
    }
  }
  return moved;
}

// XCTest consumes gaps with no fingers down immediately. Compile every group
// before the first press, then schedule disjoint groups here on the device.
// Each source's first move carries its absolute start in milliseconds. The SDK
// has already checked that a later press never joins a live path (on iOS 26
// such a path also injects a spurious tap at time zero).
static inline BOOL CUAPerformTouch(FBSession *session, NSArray *actions, NSError **error) {
  XCUIApplication *app = session.activeApplication;
  NSArray *token = [actions.firstObject[@"id"] componentsSeparatedByString:@":"];
  int pid = [token[1] intValue];
  NSInteger orientation = [token[2] integerValue];
  NSMutableArray<NSNumber *> *starts = [NSMutableArray array];
  NSMutableArray<NSMutableArray *> *groups = [NSMutableArray array];
  for (NSDictionary *source in actions) {
    NSMutableDictionary *local = [source mutableCopy];
    NSMutableArray *steps = [source[@"actions"] mutableCopy];
    NSMutableDictionary *move = [steps.firstObject mutableCopy];
    NSArray *identity = [source[@"id"] componentsSeparatedByString:@":"];
    NSNumber *start = @([identity[3] integerValue]);
    if (![starts.lastObject isEqual:start]) {
      [starts addObject:start];
      [groups addObject:[NSMutableArray array]];
    }
    move[@"duration"] = @([move[@"duration"] integerValue] - start.integerValue);
    steps[0] = move;
    local[@"actions"] = steps;
    [groups.lastObject addObject:local];
  }
  NSMutableArray<XCSynthesizedEventRecord *> *records = [NSMutableArray array];
  for (NSArray *group in groups) {
    XCSynthesizedEventRecord *record = CUATouchRecord(session, app, group, error);
    if (!record) {
      CUARejectInput(NO, @"Could not construct the requested touch paths.");
    }
    [records addObject:record];
  }
  NSTimeInterval origin = NSProcessInfo.processInfo.systemUptime;
  for (NSUInteger i = 0; i < records.count; ++i) {
    NSTimeInterval delay = origin + starts[i].doubleValue / 1000.0 - NSProcessInfo.processInfo.systemUptime;
    if (delay > 0) {
      [NSThread sleepForTimeInterval:delay];
    }
    XCUIApplication *current = session.activeApplication;
    if (XCUIDevice.sharedDevice.fb_isScreenLocked || current.processID != pid ||
        (orientation && current.interfaceOrientation != orientation)) {
      CUARejectInput(i > 0, @"The display or foreground app changed before touch.");
    }
    XCSynthesizedEventRecord *record = records[i];
    @try {
      if (CUARefreshTouch(current, groups[i], i > 0)) {
        record = CUATouchRecord(session, current, groups[i], error);
        if (!record) {
          CUARejectInput(i > 0, @"Could not update the path for the moved touch receiver.");
        }
      }
    } @catch (NSException *exception) {
      if (!i || [exception.reason hasPrefix:@"CUA_INPUT_"]) @throw;
      CUARejectInput(YES, @"Could not refresh the receiver for the next contact.");
    }
    if (![FBXCTestDaemonsProxy synthesizeEventWithRecord:record error:error]) {
      if (i > 0) {
        CUARejectInput(YES, @"Earlier contacts completed; the last delivery is uncertain.");
      }
      return NO;
    }
  }
  return YES;
}
