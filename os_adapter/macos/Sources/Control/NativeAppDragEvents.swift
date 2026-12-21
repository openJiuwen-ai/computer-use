// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Cocoa constructs the window-addressed packet; the SDK's plan is always in
/// CoreGraphics screen coordinates. The bridge flips y, so restore the plan
/// before the shared gesture owner samples or posts event.location.
@MainActor enum NativeAppDragEvents {
    static func buttonDown(for type: CGEventType) -> Bool { type == .leftMouseDown || type == .leftMouseDragged }

    static func event(_ type: CGEventType, at point: CGPoint, source: CGEventSource, window: CGWindowID) throws -> CGEvent {
        guard let nativeType = NSEvent.EventType(rawValue: UInt(type.rawValue)),
              let event = NSEvent.mouseEvent(
                with: nativeType, location: point, modifierFlags: [], timestamp: 0,
                windowNumber: Int(window), context: nil, eventNumber: 0, clickCount: 1,
                pressure: buttonDown(for: type) ? 1 : 0)?.cgEvent else {
            throw DriverError("cannot allocate application drag event", code: .inputUnavailable)
        }
        event.setSource(source)
        event.location = point
        event.setIntegerValueField(.mouseEventSubtype, value: 3)
        event.setIntegerValueField(.mouseEventButtonNumber, value: 0)
        event.setIntegerValueField(.mouseEventDeltaX, value: 0)
        event.setIntegerValueField(.mouseEventDeltaY, value: 0)
        return event
    }
}
