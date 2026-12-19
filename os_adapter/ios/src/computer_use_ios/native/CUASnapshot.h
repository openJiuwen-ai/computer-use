// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#import "FBConfiguration.h"
#import "CUAMotion.h"
#import "FBExceptions.h"
#import "FBXCAXClientProxy.h"
#import "XCUIApplication+FBQuiescence.h"
#import "XCUIElement+FBCaching.h"
#import "XCUIElement+FBUtilities.h"
#import "XCUIElement+FBWebDriverAttributes.h"

// Filter one immutable observation before WDA pays for per-element attributes.
// A value/visibility predicate on the XCTest query itself would be evaluated
// again on the retained element, e.g. after clearing the old value.
static inline BOOL CUARelevant(FBXCElementSnapshotWrapper *item, NSDictionary *selector, NSString *type) {
  if (!selector) {
    switch (item.elementType) {
      case XCUIElementTypeWindow:
      case XCUIElementTypeOther:
      case XCUIElementTypeGroup:
      case XCUIElementTypeApplication:
        return item.wdName.length || item.wdLabel.length || item.wdValue.length || item.wdPlaceholderValue.length;
      default:
        return YES;
    }
  }
  // Touch planning needs the retained endpoints and, for scrolls, the
  // viewport candidates. Keep normal visibility and coordinate projection
  // for those elements. Observations and record lookups use their own filters.
  NSArray *targets = selector[@"touchTargets"];
  if (targets) {
    if ([selector[@"touchAreas"] containsObject:item.wdType]) {
      return YES;
    }
    NSString *uid = targets.count ? item.wdUID : nil;
    return uid && [targets containsObject:uid];
  }
  // Preserve the surrounding record IDs used to detect recycled rows.
  if (item.elementType == XCUIElementTypeCell) {
    return YES;
  }
  if ((type && ![type isEqualToString:item.wdType]) ||
      (selector[@"identifier"] && ![selector[@"identifier"] isEqualToString:item.wdName])) {
    return NO;
  }
  NSString *name = selector[@"name"];
  return !name || [name isEqualToString:item.wdName] || [name isEqualToString:item.wdLabel] ||
         [name isEqualToString:item.wdPlaceholderValue] || [name isEqualToString:item.wdValue];
}

static inline void CUAWaitForPresentation(XCUIApplication *app) {
  // A delivered tap can precede the completion of a presentation. Keep
  // this bounded and separate from the input receipt, even for animations
  // that never end.
  NSTimeInterval limit = FBConfiguration.sharedInstance.animationCoolOffTimeout;
  if (limit <= 0 || ![app isKindOfClass:XCUIApplication.class]) {
    return;
  }
  dispatch_time_t deadline = dispatch_time(DISPATCH_TIME_NOW, (int64_t)(limit * NSEC_PER_SEC));
  // WDA may launch an app without XCTest's post-event idle check. In
  // that case an animation notification alone can precede the UI update.
  // Restore the process setting after this read and share one time limit.
  NSTimeInterval idle = FBConfiguration.sharedInstance.waitForIdleTimeout;
  if (!app.fb_shouldWaitForQuiescence && idle > 0) {
    [app fb_waitUntilStableWithTimeout:MIN(idle, limit)];
  }
  dispatch_semaphore_t done = dispatch_semaphore_create(0);
  [FBXCAXClientProxy.sharedClient notifyWhenNoAnimationsAreActiveForApplication:app reply:^{
    dispatch_semaphore_signal(done);
  }];
  dispatch_semaphore_wait(done, deadline);
}

static inline NSArray<XCUIElement *> *CUASnapshotElements(XCUIElement *scope, NSString *filter) {
  NSDictionary *selector = nil;
  NSString *type = nil;
  CGRect region = CGRectNull;
  BOOL full = [filter isEqualToString:@"full"];
  if ([filter isEqualToString:@"after"]) {
    CUAWaitForPresentation((XCUIApplication *)scope);
  } else if (!full && ![filter isEqualToString:@"compact"]) {
    selector = [NSJSONSerialization JSONObjectWithData:[filter dataUsingEncoding:NSUTF8StringEncoding]
                                               options:0 error:nil];
    if (![selector isKindOfClass:NSDictionary.class]) {
      @throw [NSException exceptionWithName:FBInvalidArgumentException reason:@"Invalid iOS selector" userInfo:nil];
    }
    NSArray *rect = selector[@"motionRect"];
    if (rect.count == 4) {
      CGFloat x = [rect[0] doubleValue], y = [rect[1] doubleValue];
      region = CGRectMake(x, y, [rect[2] doubleValue] - x, [rect[3] doubleValue] - y);
      CUAObserveMotion(region, selector);
      selector = nil; // Use the normal compact projection within the contact area.
    }
    NSString *role = selector[@"role"];
    if (role.length) {
      type = [NSString stringWithFormat:@"XCUIElementType%@%@",
              [role substringToIndex:1].uppercaseString, [role substringFromIndex:1]];
    }
  }

  // A per-element snapshot can lose its containing viewport. Keep ancestors
  // for geometry, but only expose the requested subtree.
  id<FBXCElementSnapshot> root = [scope isKindOfClass:XCUIApplication.class]
      ? scope.fb_standardSnapshot : scope.fb_nativeSnapshot;
  NSMutableArray *nodes = [NSMutableArray arrayWithObject:root];
  [nodes addObjectsFromArray:root._allDescendants];
  NSMutableOrderedSet<NSString *> *order = [NSMutableOrderedSet orderedSet];
  NSMutableDictionary<NSString *, id<FBXCElementSnapshot>> *snapshots = [NSMutableDictionary dictionary];
  for (id<FBXCElementSnapshot> node in nodes) {
    FBXCElementSnapshotWrapper *item = [FBXCElementSnapshotWrapper ensureWrapped:node];
    if (!CGRectIsNull(region) && !CGRectIntersectsRect(item.wdFrame, region)) {
      continue;
    }
    if (!full && !CUARelevant(item, selector, type)) {
      continue;
    }
    NSString *uid = item.wdUID;
    if (uid) {
      [order addObject:uid];
      snapshots[uid] = node;
    }
  }

  // Use WDA's regular AX identity binding and response encoder, including
  // displayed, geometry and the per-session element cache. No cross-call tree.
  NSArray *selected = [snapshots objectsForKeys:order.array notFoundMarker:NSNull.null];
  NSArray *elements = [scope fb_filterDescendantsWithSnapshots:selected onlyChildren:NO];
  scope.lastSnapshot = nil;
  for (XCUIElement *element in elements) {
    NSString *uid = element.fb_cacheId;
    if (uid && snapshots[uid]) {
      [element fb_cacheSnapshot:snapshots[uid]];
    }
  }
  return elements;
}
