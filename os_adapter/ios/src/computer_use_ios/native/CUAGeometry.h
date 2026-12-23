// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#import "FBScreen.h"
#import "FBXCElementSnapshot.h"

static inline BOOL CUAHasContentFrame(id<FBXCElementSnapshot> container, CGRect frame, CGFloat scale) {
  id<FBXCElementSnapshot> content = container.children.firstObject;
  if (content.elementType != XCUIElementTypeOther || content.label.length || content.identifier.length ||
      !CGRectEqualToRect(container.frame, frame) || !CGPointEqualToPoint(content.frame.origin, CGPointZero)) {
    return NO;
  }
  return fabs(content.frame.size.width * scale - frame.size.width) < 0.001 &&
         fabs(content.frame.size.height * scale - frame.size.height) < 0.001;
}

// Removing a suggestion list can detach a virtual accessibility subtree
// from its pixel-to-point transform. Its containers still report the full
// viewport, while both nested content roots report the viewport divided by
// the device scale. A small control, or a missing parent alone, is normal.
static inline CGFloat CUAContentScale(id<FBXCElementSnapshot> item) {
  for (id<FBXCElementSnapshot> child = item; child.parent; child = child.parent) {
    id<FBXCElementSnapshot> view = child.parent;
    if (view.elementType != XCUIElementTypeOther || view.parentAccessibilityElement || !view.parent ||
        child.elementType != XCUIElementTypeOther || !CGPointEqualToPoint(view.frame.origin, CGPointZero) ||
        CGRectIsEmpty(view.frame) || !CGRectEqualToRect(view.frame, view.parent.frame) ||
        CGRectEqualToRect(item.frame, view.frame)) {
      continue;
    }
    CGFloat scale = FBScreen.scale;
    if (scale > 1 && CUAHasContentFrame(view, view.frame, scale) && CUAHasContentFrame(child, view.frame, scale)) {
      id<FBXCElementSnapshot> root = view;
      while (root.parent) {
        root = root.parent;
      }
      if (root.elementType == XCUIElementTypeApplication && CGRectEqualToRect(root.frame, view.frame)) {
        return scale;
      }
    }
  }
  return 1;
}
