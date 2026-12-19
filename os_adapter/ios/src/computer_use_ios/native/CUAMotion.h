// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#import "FBScreen.h"
#import "FBScreenshot.h"
#import "XCUIScreen.h"
@import UniformTypeIdentifiers;

// A wheel can keep sliding for nearly a second without changing its AX value.
// Compare only the contact region. Screen bytes never leave this process.
static inline NSData *CUAMotionSample(XCUIScreen *screen, CGRect region, CGSize display, NSTimeInterval timeout) {
  NSError *error = nil;
  NSData *encoded = [FBScreenshot takeInOriginalResolutionWithScreenID:screen.displayID
                                                  compressionQuality:1
                                                                 uti:UTTypePNG
                                                             timeout:timeout
                                                               error:&error];
  if (!encoded) return nil;
  UIImage *image = [UIImage imageWithData:encoded];
  CGImageRef frame = image.CGImage;
  if (!frame || image.imageOrientation != UIImageOrientationUp) return nil;
  CGFloat sx = CGImageGetWidth(frame) / display.width;
  CGFloat sy = CGImageGetHeight(frame) / display.height;
  if (fabs(sx - sy) > 0.01) return nil; // A rotation can invalidate the projection.
  CGRect bounds = CGRectApplyAffineTransform(region, CGAffineTransformMakeScale(sx, sy));
  CGImageRef crop = CGImageCreateWithImageInRect(frame, CGRectIntegral(bounds));
  if (!crop) return nil;
  NSMutableData *pixels = [NSMutableData dataWithLength:64 * 64];
  CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
  CGContextRef bitmap = CGBitmapContextCreate(pixels.mutableBytes, 64, 64, 8, 64, gray, kCGImageAlphaNone);
  CGColorSpaceRelease(gray);
  if (!bitmap) {
    CGImageRelease(crop);
    return nil;
  }
  CGContextDrawImage(bitmap, CGRectMake(0, 0, 64, 64), crop);
  CGContextRelease(bitmap);
  CGImageRelease(crop);
  return pixels;
}

static inline void CUAObserveMotion(CGRect region, NSDictionary *selector) {
  NSArray *size = selector[@"displaySize"];
  NSTimeInterval limit = MIN(2.0, [selector[@"motionWaitMs"] doubleValue] / 1000);
  if (limit <= 0 || size.count != 2 || CGRectIsEmpty(region)) return;
  CGSize display = CGSizeMake([size[0] doubleValue], [size[1] doubleValue]);
  if (display.width <= 0 || display.height <= 0) return;
  NSError *error = nil;
  XCUIScreen *screen = [FBScreen currentScreenWithError:&error];
  if (!screen) return;
  NSProcessInfo *clock = NSProcessInfo.processInfo;
  NSTimeInterval until = clock.systemUptime + limit, since = 0;
  NSData *previous = nil;
  while (clock.systemUptime < until) {
    @autoreleasepool {
      NSTimeInterval at = clock.systemUptime;
      if (at >= until) return;
      NSData *sample = CUAMotionSample(screen, region, display, MIN(0.25, until - at));
      if (!sample) return; // Continue with the normal accessibility observation.
      if (![sample isEqualToData:previous]) {
        previous = sample;
        since = at;
      } else if (at - since >= 0.12) {
        return;
      }
      NSTimeInterval pause = MIN(until, at + 0.05) - clock.systemUptime;
      if (pause > 0) [NSThread sleepForTimeInterval:pause];
    }
  }
}
