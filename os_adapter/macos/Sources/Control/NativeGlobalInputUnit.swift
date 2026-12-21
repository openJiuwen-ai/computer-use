// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics

/// Explicit Computer input is posted to the live desktop. Only a window-bound
/// click carries a destination to expose before the physical gesture.
@MainActor enum NativeGlobalInputUnit {
    static func run(
        _ operation: NativeOperation, receipt: NativeExecutionReceipt, drags: NativeDragSession,
        resolveWindow: ((Any) throws -> NativeGlobalClickTarget)? = nil, onEffect: @escaping () -> Void = {}
    ) async throws {
        let check: @MainActor () throws -> Void = {
            try operation.check(write: true)
            try Input.requireDesktopInput()
        }
        let recordDispatch: @MainActor () -> Void = {
            operation.recordInputDispatch()
            receipt.dispatch = "unknown"
            onEffect()
        }
        let dispatched: @MainActor () throws -> Void = {
            try check()
            recordDispatch()
        }
        let posted: @MainActor () -> Void = { receipt.recordAccepted() }
        func cleanupUnknown() { receipt.recordCleanupUnknown() }
        // An empty explicit write still owns a live operation, but uses no
        // desktop events or clipboard transaction.
        if operation.request.globalInput, ["insert", "paste"].contains(operation.request.kind),
            operation.request.parameters["text"] as? String == "" {
            try operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
            _ = try object(operation.request.parameters, keys: ["text"])
            receipt.detail = "Empty text completed; no input events were sent."
            receipt.confirmation = "confirmed"
            return
        }
        try check()
        switch operation.request.kind {
        case "drag_begin":
            try await drags.begin(
                parameters: operation.request.parameters, source: Input.source(),
                takeDesktop: { let lease = try operation.takeDesktopLease(); return { lease.release() } },
                check: check, onDispatch: dispatched,
                post: { event in
                    AgentPointer.current?.move(to: event.location, window: nil, dragging: event.type != .leftMouseUp)
                    let effect = NativeInputActivity.begin(
                        device: .mouse, transport: .globalHID, mechanism: "CGEvent.post.cghidEventTap", event: event)
                    event.post(tap: .cghidEventTap)
                    effect?.returned()
                }, postRelease: { event in event.post(tap: .cghidEventTap) },
                onEnded: { [pointer = AgentPointer.current] point in
                    pointer?.move(to: point, window: nil, dragging: false)
                },
                onPosted: posted)
        case "drag_move":
            try await drags.move(
                parameters: operation.request.parameters, check: check, onDispatch: dispatched, onPosted: posted)
        case "drag_end":
            let sent = try await drags.end(
                parameters: operation.request.parameters, onDispatch: check, onPosted: posted,
                onRelease: recordDispatch)
            if !sent {
                receipt.detail = "Drag gesture already released; no input events were sent."
                receipt.confirmation = "confirmed"
                return
            }
        case "click", "scroll", "drag":
            var parameters = operation.request.parameters
            var window: NativeGlobalClickTarget?
            if let locator = parameters.removeValue(forKey: "windowPoint") {
                guard operation.request.kind == "click", let resolveWindow,
                      parameters.keys.allSatisfy({ $0 == "button" || $0 == "count" }) else {
                    throw DriverError("invalid window click", code: .invalidRequest)
                }
                let target = try resolveWindow(locator)
                window = target
                let at = try target.point()
                parameters["x"] = at.x
                parameters["y"] = at.y
            }
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: operation.request.kind, parameters: parameters,
                foreground: false, screen: true)
            guard let start = request.start else {
                throw DriverError("global pointer requires screen coordinates", code: .invalidRequest)
            }
            var exposed = try await window?.prepare(at: start, receipt: receipt, check: check)
            let from = exposed ?? start
            // Pages are measured in display points. This supplies event distance
            // only; it neither validates nor redirects the supplied coordinates.
            var display = CGMainDisplayID(), count: UInt32 = 0
            _ = CGGetDisplaysWithPoint(from, 1, &display, &count)
            let bounds = CGDisplayBounds(display)
            let viewport = CGSize(width: max(1, bounds.width), height: max(1, bounds.height))
            let sequence = try NativePointerEvents(
                request: request, from: from, to: request.end, viewport: viewport, source: Input.source())
            try await deliverPointer(sequence, receipt: receipt, check: check, onDispatch: dispatched,
                                     beforeUnheldEvent: { exposed = try window?.exposedPoint() }) { event, planned in
                let point = exposed ?? planned
                AgentPointer.current?.move(
                    to: point, window: nil,
                    pulse: request.kind == .click
                        && [.leftMouseDown, .rightMouseDown, .otherMouseDown].contains(event.type),
                    count: request.count, dragging: request.kind == .drag ? event.type != .leftMouseUp : nil)
                event.location = point
                let effect = NativeInputActivity.begin(
                    device: .mouse, transport: .globalHID, mechanism: "CGEvent.post.cghidEventTap", event: event)
                event.post(tap: .cghidEventTap)
                effect?.returned()
            }
        case "key", "insert", "paste":
            let keyboardDispatch: NativeUnitBoundary.Dispatch = { checkEndpoint in
                try checkEndpoint()
                try dispatched()
            }
            let kind = operation.request.kind
            let request = try NativeKeyboardIntent(
                unit: kind == "paste" ? "clipboard_paste" : "key_sequence", kind: kind,
                parameters: operation.request.parameters, foreground: false)
            if request.kind == .key {
                try await Input.preparedKey(
                    request.value!, delivery: .desktop, validate: check, onDispatch: keyboardDispatch,
                    onPosted: posted, onCleanupUnknown: cleanupUnknown)
            } else if request.kind == .insert {
                try await Input.preparedText(
                    request.value!, delivery: .desktop, applicationPID: nil, validate: check,
                    onDispatch: keyboardDispatch, onPosted: posted, onCleanupUnknown: cleanupUnknown)
            } else {
                try await deliverPaste(
                    request.value!, transaction: PasteboardTransaction(), receipt: receipt, check: check,
                    recordDispatch: recordDispatch)
            }
        default: throw DriverError("unsupported global input intent", code: .invalidRequest)
        }
        receipt.dispatch = "dispatched"
    }

    static func deliverPaste(
        _ text: String, transaction: PasteboardTransaction, receipt: NativeExecutionReceipt,
        check: @escaping @MainActor () throws -> Void, recordDispatch: @escaping @MainActor () -> Void
    ) async throws {
        var handoff: PasteboardTransaction.Handoff = .unposted
        do {
            try await Input.preparedKey(
                "super+v", delivery: .desktop, validate: check,
                onDispatch: pasteDispatch(transaction, check: check, recordDispatch: recordDispatch),
                onPosted: { handoff = .modifierOnly; receipt.recordAccepted() },
                onCleanupUnknown: receipt.recordCleanupUnknown,
                beforeFirstKeyDown: {
                    // Layout encoding, posting access and both event pairs
                    // must be ready before borrowing the shared clipboard.
                    try await transaction.publishAfterHandoff(
                        text, handoff: check, didMutate: { receipt.recordPreparation("temporary clipboard payload") })
                }, onMainKeyPosted: { _ in handoff = .chordStarted })
        } catch {
            receipt.recordClipboardRestore(await transaction.finish(handoff), mainKeyPosted: handoff.mainKeyPosted)
            throw error
        }
        receipt.recordClipboardRestore(await transaction.finish(handoff), mainKeyPosted: handoff.mainKeyPosted)
    }

    static func pasteDispatch(
        _ transaction: PasteboardTransaction, check: @escaping @MainActor () throws -> Void,
        recordDispatch: @escaping @MainActor () -> Void
    ) -> NativeUnitBoundary.Dispatch {
        { checkEndpoint in
            try checkEndpoint()
            try check()
            // Only a paste owns a temporary board. A user copy during the
            // desktop input permission check must win before either down.
            try transaction.validateOwnership()
            try RequestDiagnostics.checkCancellation()
            recordDispatch()
        }
    }

    static func deliverPointer(
        _ sequence: NativePointerEvents, receipt: NativeExecutionReceipt, check: () throws -> Void,
        onDispatch: () throws -> Void, beforeUnheldEvent: () throws -> Void = {}, post: @escaping (CGEvent, CGPoint) -> Void
    ) async throws {
        try await sequence.deliver(
            check: { _, held in
                try check()
                if !held { try beforeUnheldEvent() }
            }, post: post, canRelease: { true },
            skipped: receipt.recordCleanupUnknown, onDispatch: onDispatch, onPosted: receipt.recordAccepted,
            onPairedGestureDelivered: { receipt.dispatch = "dispatched" })
    }
}
