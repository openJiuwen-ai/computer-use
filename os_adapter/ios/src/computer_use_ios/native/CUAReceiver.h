// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#import "CUAGeometry.h"
#import "FBExceptions.h"
#import "FBKeyboard.h"
#import "FBXCAXClientProxy.h"
#import "FBXCAccessibilityElement.h"
#import "FBXCElementSnapshotWrapper.h"
#import "XCUIAccessibilityInterface-Protocol.h"
#import "XCUIApplication.h"
#import "XCUIApplication+FBHelpers.h"
#import "XCUIDevice.h"
#import "XCUIElement.h"
#import "XCUIElement+FBUtilities.h"
#import "XCUIElement+FBWebDriverAttributes.h"
#import "XCUIHitPointResult.h"

static inline NSString *CUAFocusTarget(XCUIApplication *app) {
  return [NSString stringWithFormat:@"cua-focus-%d", app.processID];
}

static inline BOOL CUAHasKeyboardRecipient(XCUIApplication *app) {
  if (app.fb_activeElement) {
    return YES;
  }
  // A custom editor can own the iOS keyboard without exposing an AX field.
  // Require a real hittable key and the keyboard of this same AX process.
  if (![FBKeyboard waitUntilVisibleForApplication:app timeout:0 error:nil]) {
    return NO;
  }
  return app.keyboards.firstMatch.fb_standardSnapshot.accessibilityElement.processIdentifier == app.processID;
}

// The command's error must distinguish a rejected touch from a focus tap or
// a clear attempt that already happened. Neither case permits replay.
__attribute__((noreturn)) static inline void CUARejectInput(BOOL started, NSString *reason) {
  NSString *prefix = started ? @"CUA_INPUT_PARTIAL " : @"CUA_INPUT_REJECTED ";
  @throw [NSException exceptionWithName:FBElementNotVisibleException
                                 reason:[prefix stringByAppendingString:reason]
                               userInfo:nil];
}

static inline BOOL CUAContains(id<FBXCElementSnapshot> scope, id<FBXCElementSnapshot> item) {
  for (id<FBXCElementSnapshot> node = item; node; node = node.parent) {
    if (scope == node || FBIsAXElementEqualToOther(scope.accessibilityElement, node.accessibilityElement)) {
      return YES;
    }
  }
  // hitTest can return a detached snapshot even for a text field's own view.
  return item.accessibilityElement && [scope elementSnapshotMatchingAccessibilityElement:item.accessibilityElement];
}

static inline BOOL CUACellOwnsView(id<FBXCElementSnapshot> target, id<FBXCElementSnapshot> hit) {
  // UIKit may expose a virtual cell to the query and a different AX object
  // for the backing cell to hitTest. Check the direct owner of the unnamed
  // content view. Neither a matching frame nor a shared table proves identity.
  if (target.elementType != XCUIElementTypeCell || hit.elementType != XCUIElementTypeOther ||
      hit.identifier.length || hit.label.length || !hit.parentAccessibilityElement) {
    return NO;
  }
  if (FBIsAXElementEqualToOther(target.accessibilityElement, hit.parentAccessibilityElement)) {
    return YES;
  }
  id<FBXCElementSnapshot> owner =
      [FBXCAXClientProxy.sharedClient snapshotForElement:hit.parentAccessibilityElement
                                             attributes:nil inDepth:YES error:nil];
  if (owner.elementType != XCUIElementTypeCell || !target.identifier.length ||
      ![owner.identifier isEqualToString:target.identifier]) {
    return NO;
  }
  for (id<FBXCElementSnapshot> child in owner.children) {
    if (child.accessibilityElement && [target elementSnapshotMatchingAccessibilityElement:child.accessibilityElement]) {
      return YES;
    }
  }
  return NO;
}

// A virtual wheel may claim the activation point of an independent sibling
// button. UIKit delivers that touch to the button. Only check for a competing
// native hit point, never choose a substitute point.
static inline id<FBXCElementSnapshot> CUAWheelRecipient(id<FBXCElementSnapshot> wheel, CGPoint point) {
  for (id<FBXCElementSnapshot> peer in wheel.parent.parent.children) {
    if (peer.elementType != XCUIElementTypeButton || !CGRectContainsPoint(peer.frame, point) ||
        ![FBXCElementSnapshotWrapper ensureWrapped:peer].wdVisible) {
      continue;
    }
    XCUIHitPointResult *other = [peer hitPoint:nil];
    if (other.isHittable && CGPointEqualToPoint(other.hitPoint, point)) {
      return peer;
    }
  }
  return wheel;
}

// On inline pickers, XCTest's snapshot hitTest: can spend the entire command
// trying to reparent a transient row that is absent from the query tree.
// Resolve its AX identity directly, without asking XCTest to rebuild that tree.
static inline id<FBXCElementSnapshot> CUAWheelHit(id<FBXCElementSnapshot> root,
                                                 id<FBXCElementSnapshot> wheel, CGPoint point) {
  id<FBXCAccessibilityElement> ax = [XCUIDevice.sharedDevice.accessibilityInterface
      hitTestElement:root.accessibilityElement withPoint:point error:nil];
  if (!ax) {
    return nil;
  }
  id<FBXCElementSnapshot> match = [root elementSnapshotMatchingAccessibilityElement:ax];
  if (match) {
    return FBIsAXElementEqualToOther(match.accessibilityElement, wheel.accessibilityElement)
        ? CUAWheelRecipient(wheel, point) : match;
  }
  FBXCAXClientProxy *client = FBXCAXClientProxy.sharedClient;
  id<FBXCElementSnapshot> row = [client snapshotForElement:ax attributes:nil inDepth:NO error:nil];
  if (row.elementType != XCUIElementTypeOther || !row.label.length || ![row.label isEqual:wheel.value] ||
      !CGRectContainsPoint(row.frame, point) || !CGRectContainsRect(wheel.frame, row.frame)) {
    return row;
  }
  // The row's backing table and the virtual wheel are different objects.
  // Only accept this column's current value under this particular picker.
  id<FBXCAccessibilityElement> parent = row.parentAccessibilityElement;
  for (int i = 0; parent && i < 6; i++) {
    if (FBIsAXElementEqualToOther(parent, wheel.parent.accessibilityElement)) {
      return CUAWheelRecipient(wheel, point);
    }
    parent = [client snapshotForElement:parent attributes:nil inDepth:NO error:nil].parentAccessibilityElement;
  }
  return row;
}

// A positive hitPoint can still land on an unrelated control. Ask XCTest
// about that point in the same native snapshot immediately before the tap.
static inline XCUICoordinate *CUAAdjustedTap(XCUIElement *element, BOOL started) {
  id<FBXCElementSnapshot> target = element.fb_nativeSnapshot;
  XCUIHitPointResult *point = [target hitPoint:nil];
  if (!point.isHittable) {
    CUARejectInput(started, @"The target has no hittable point.");
  }
  id<FBXCElementSnapshot> root = target;
  while (root.parent) {
    root = root.parent;
  }
  BOOL inlineWheel = target.elementType == XCUIElementTypePickerWheel && target.parent.elementType == XCUIElementTypePicker;
  id<FBXCElementSnapshot> hit = inlineWheel ? CUAWheelHit(root, target, point.hitPoint) : [root hitTest:point.hitPoint];
  // A button can expose its title as the hit or own the requested label.
  if (hit && !CUAContains(target, hit) && !CUAContains(hit, target) && !CUACellOwnsView(target, hit)) {
    CUARejectInput(started, @"Another control receives the target's tap.");
  }
  CGFloat scale = CUAContentScale(target);
  if (scale == 1) {
    return nil; // Keep the normal XCTest element tap.
  }
  // Use the very same hit point as above in application coordinates. A
  // keyboard or unrelated control at the corrected point still owns it.
  CGPoint p = CGPointApplyAffineTransform(point.hitPoint, CGAffineTransformMakeScale(scale, scale));
  id<FBXCElementSnapshot> receiver = [root hitTest:p];
  if (!CGRectContainsPoint(root.frame, p) ||
      (receiver && !CUAContains(receiver, target) && !CUAContains(target, receiver))) {
    CUARejectInput(started, @"The projected tap would not reach the target's view.");
  }
  return [element.application coordinateWithNormalizedOffset:CGVectorMake(p.x / root.frame.size.width,
                                                                          p.y / root.frame.size.height)];
}
