// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Construct window-addressed moves, clicks and held drags in the same screen space.
@MainActor enum NativeWindowMouseEvent {
    static func make(
        _ type: CGEventType, at point: CGPoint, window: CGWindowID, button: CGMouseButton,
        number: Int64, count: Int, pressed: Bool, source: CGEventSource? = nil
    ) throws -> CGEvent {
        guard let kind = NSEvent.EventType(rawValue: UInt(type.rawValue)) else {
            throw DriverError("invalid window mouse event type", code: .inputUnavailable)
        }
        let packet = NSEvent.mouseEvent(
            with: kind, location: point, modifierFlags: [], timestamp: 0, windowNumber: Int(window),
            context: nil, eventNumber: Int(number), clickCount: count, pressure: pressed ? 1 : 0)
        guard let event = packet?.cgEvent else {
            throw DriverError("cannot allocate window mouse event", code: .inputUnavailable)
        }
        if let source { event.setSource(source) }
        // AppKit flips y when bridging. Restore the planned point before a
        // preview, gesture owner or poster can sample the packet.
        event.location = point
        event.setIntegerValueField(.mouseEventButtonNumber, value: Int64(button.rawValue))
        // The window-routed subtype is not filled in by the NSEvent bridge.
        event.setIntegerValueField(.mouseEventSubtype, value: 3)
        event.setIntegerValueField(.mouseEventDeltaX, value: 0)
        event.setIntegerValueField(.mouseEventDeltaY, value: 0)
        return event
    }
}

@MainActor enum NativeAppDragEvents {
    static func buttonDown(for type: CGEventType) -> Bool { type == .leftMouseDown || type == .leftMouseDragged }

    static func event(_ type: CGEventType, at point: CGPoint, source: CGEventSource, window: CGWindowID) throws -> CGEvent {
        try NativeWindowMouseEvent.make(type, at: point, window: window, button: .left, number: 0,
                                        count: 1, pressed: buttonDown(for: type), source: source)
    }
}
