// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics

/// Direct Computer input on either desktop. A window-bound click exposes its
/// original window. All other direct input follows the live screen or focus.
@MainActor enum NativeGlobalInputUnit {
    static func run(
        kind: String, parameters: [String: Any], gesture: NativeGlobalGesture, drags: NativeDragSession,
        resolveWindow: (Any) throws -> NativeGlobalClickTarget
    ) async throws {
        if try gesture.completeEmptyText(kind: kind, parameters: parameters) { return }
        try gesture.check()
        switch kind {
        case "drag_begin":
            try await drags.begin(
                parameters: parameters, source: Input.source(),
                takeDesktop: { let lease = try gesture.operation.takeDesktopLease(); return { lease.release() } },
                check: gesture.check, onDispatch: gesture.willDispatch,
                post: { [endpoint = gesture.endpoint] event in
                    try endpoint.post(event, device: .mouse)
                    AgentPointer.current?.move(to: event.location, window: nil, dragging: event.type != .leftMouseUp)
                }, postRelease: gesture.endpoint.submitCurrent,
                onEnded: { [pointer = AgentPointer.current] point in
                    pointer?.move(to: point, window: nil, dragging: false)
                },
                onPosted: gesture.recordPosted, onCleanupUnknown: gesture.receipt.recordCleanupUnknown)
        case "drag_move":
            try await drags.move(
                parameters: parameters, check: gesture.check, onDispatch: gesture.willDispatch, onPosted: gesture.recordPosted, onCleanupUnknown: gesture.receipt.recordCleanupUnknown)
        case "drag_end":
            let sent = try await drags.end(
                parameters: parameters, onDispatch: gesture.willDispatch, onPosted: gesture.recordPosted, onCleanupUnknown: gesture.receipt.recordCleanupUnknown)
            if !sent {
                gesture.receipt.detail = "Drag gesture already released; no input events were sent."
                gesture.receipt.confirmation = "confirmed"
                return
            }
        case "click", "scroll", "drag":
            var parameters = parameters
            var window: NativeGlobalClickTarget?
            if let locator = parameters.removeValue(forKey: "windowPoint") {
                guard kind == "click", parameters.keys.allSatisfy({ $0 == "button" || $0 == "count" }) else {
                    throw DriverError("invalid window click", code: .invalidRequest)
                }
                let target = try resolveWindow(locator)
                window = target
                let at = try target.point()
                parameters["x"] = at.x
                parameters["y"] = at.y
            }
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: kind, parameters: parameters,
                foreground: false, screen: true)
            guard let start = request.start else {
                throw DriverError("global pointer requires screen coordinates", code: .invalidRequest)
            }
            var exposed = try await window?.prepare(at: start, receipt: gesture.receipt, check: gesture.check)
            let from = exposed ?? start
            var display = CGMainDisplayID(), count: UInt32 = 0
            _ = CGGetDisplaysWithPoint(from, 1, &display, &count)
            let bounds = CGDisplayBounds(display)
            let viewport = CGSize(width: max(1, bounds.width), height: max(1, bounds.height))
            let sequence = try NativePointerEvents(
                request: request, from: from, to: request.end, viewport: viewport, source: Input.source())
            try await sequence.deliver(
                check: { _, held in
                    try gesture.check()
                    if !held { exposed = try window?.exposedPoint() }
                }, post: { event, planned in
                    let point = exposed ?? planned
                    AgentPointer.current?.move(
                        to: point, window: nil,
                        pulse: request.kind == .click
                            && [.leftMouseDown, .rightMouseDown, .otherMouseDown].contains(event.type),
                        count: request.count, dragging: request.kind == .drag ? event.type != .leftMouseUp : nil)
                    event.location = point
                    try gesture.post(event, device: .mouse)
                }, canRelease: { gesture.canRelease }, skipped: gesture.receipt.recordCleanupUnknown,
                onDispatch: gesture.willDispatch, onPosted: gesture.recordPosted,
                onPairedGestureDelivered: { gesture.receipt.dispatch = "dispatched" })
        case "key", "insert", "paste":
            let keyboard = try NativeKeyboardIntent(
                unit: kind == "paste" ? "clipboard_paste" : "key_sequence",
                kind: kind, parameters: parameters, foreground: false)
            try await gesture.sendKeyboard(keyboard)
        default:
            throw DriverError("unsupported global input intent", code: .invalidRequest)
        }
        gesture.receipt.dispatch = "dispatched"
    }
}
