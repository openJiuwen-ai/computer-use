// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#import "AppKitFocusEvent.h"
#import <AppKit/AppKit.h>

CGEventRef CUCreateKeyFocusNotification(void) {
    // This process notification has no public NSEvent spelling. Some AppKit
    // implementations raise an exception for unsupported otherEventWithType:.
    const NSEventType type = (NSEventType)21;
    const short subtype = INT16_MIN;
    @try {
        NSEvent *event = [NSEvent otherEventWithType:type location:NSZeroPoint modifierFlags:0
            timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:0 context:nil
            subtype:subtype data1:0 data2:0];
        CGEventRef native = event.CGEvent;
        if (!native || CGEventGetType(native) != (CGEventType)type) { return NULL; }
        NSEvent *encoded = [NSEvent eventWithCGEvent:native];
        if (encoded.type != type || encoded.subtype != subtype) { return NULL; }
        return CGEventCreateCopy(native);
    } @catch (NSException *exception) {
        // Construction and decoding are side-effect free. No event was posted.
        return NULL;
    }
}
