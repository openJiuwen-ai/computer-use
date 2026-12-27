// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics

/// Desktop events and explicitly requested foreground operations share a single dispatch boundary.
@MainActor enum NativeGlobalInputUnit {
    static func run(
        _ operation: NativeOperation, receipt: NativeExecutionReceipt, drags: NativeDragSession,
        resolveWindow: ((Any) throws -> NativeGlobalClickTarget)? = nil,
        resolvePresentation: ((NativeUnitTarget) throws -> NativeFixedInputWindow?)? = nil,
        onEffect: @escaping () -> Void = {}
    ) async throws {
        let check: @MainActor () throws -> Void = {
            try operation.check(write: true)
            try Input.requireDesktopInput()
        }
        let posted: @MainActor () -> Void = { receipt.recordAccepted() }
        func cleanupUnknown() { receipt.recordCleanupUnknown() }
        let kind = operation.request.kind
        var parameters = operation.request.parameters
        let locator = parameters.removeValue(forKey: "windowPoint")
        func resolve(_ value: Any) throws -> NativeGlobalClickTarget {
            guard let resolveWindow else { throw DriverError("window resolution unavailable", code: .invalidRequest) }
            return try resolveWindow(value)
        }
        // An empty explicit write still owns a live operation, but uses no
        // desktop events or clipboard transaction.
        if operation.request.globalInput, ["insert", "paste"].contains(operation.request.kind),
            operation.request.parameters["text"] as? String == "" {
            try operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
            _ = try object(parameters, keys: ["text"])
            receipt.detail = "Empty text completed; no input events were sent."
            receipt.confirmation = "confirmed"
            return
        }
        try check()
        let window = try locator.map(resolve)
        let recordDispatch: @MainActor () -> Void = {
            operation.recordInputDispatch()
            receipt.dispatch = "unknown"
            window?.noteInput()
            onEffect()
        }
        let dispatched: @MainActor () throws -> Void = {
            try check()
            recordDispatch()
        }
        guard let input = NativeGlobalInputKind(rawValue: operation.request.kind) else {
            throw DriverError("unsupported global input intent", code: .invalidRequest)
        }
        switch input {
        case .showWindow:
            let request = try NativeTarget(operation.request.parameters["window"])
            guard request.instance != nil, request.rootWindow != nil, request.surface != nil,
                request.node == nil, request.capture == nil,
                let original = try resolvePresentation?(.live(request.wire))
            else { throw DriverError("the observed window is unavailable for activation", code: .inputUnavailable) }
            try await original.show(receipt: receipt, check: check, dispatch: recordDispatch)
            return
        case .dragBegin:
            if let window {
                _ = try object(parameters, keys: ["gestureId", "timeoutMs"])
                let start = try await window.prepare(at: window.point(), receipt: receipt, check: check)
                parameters["x"] = start.x
                parameters["y"] = start.y
            }
            try await drags.begin(
                parameters: parameters, source: Input.source(),
                takeDesktop: { let lease = try operation.takeDesktopLease(); return { lease.release() } },
                check: check, onDispatch: dispatched,
                post: { event in
                    let effect = NativeInputActivity.begin(
                        device: .mouse, transport: .globalHID, mechanism: "CGEvent.post.cghidEventTap", event: event)
                    event.post(tap: .cghidEventTap)
                    effect?.returned()
                }, postRelease: { event in event.post(tap: .cghidEventTap) },
                onPosted: posted, resolvePress: window.map { target in { try target.exposedPoint() } })
        case .dragMove:
            try await drags.move(
                parameters: operation.request.parameters, check: check, onDispatch: dispatched, onPosted: posted)
        case .dragEnd:
            let sent = try await drags.end(
                parameters: operation.request.parameters, onDispatch: check, onPosted: posted,
                onRelease: recordDispatch)
            if !sent {
                receipt.detail = "Drag gesture already released; no input events were sent."
                receipt.confirmation = "confirmed"
                return
            }
        case .click, .scroll, .drag:
            var exposed: CGPoint?
            if let window {
                if kind == "drag" {
                    let fields = try object(parameters, keys: ["windowEnd"])
                    let end = try objectEndpoint(fields["windowEnd"], resolve: resolve)
                    let start = try await window.prepare(at: window.point(), receipt: receipt, check: check)
                    let finish = try end()
                    parameters = ["fromX": start.x, "fromY": start.y, "toX": finish.x, "toY": finish.y]
                } else {
                    _ = try NativePointerIntent(unit: "pointer_sequence", kind: kind, parameters: parameters,
                                                foreground: false, element: true)
                    let start = try await window.prepare(
                        at: window.point(), receipt: receipt, check: check, click: kind == "click")
                    parameters["x"] = start.x
                    parameters["y"] = start.y
                    if kind == "scroll", parameters["pages"] == nil { parameters["pages"] = 1 }
                }
            }
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: kind, parameters: parameters, foreground: false, screen: true)
            guard let from = request.start else {
                throw DriverError("global pointer requires screen coordinates", code: .invalidRequest)
            }
            let sequence = try pointerEvents(request, from: from)
            try await deliverPointer(sequence, receipt: receipt, check: check, onDispatch: dispatched,
                                     beforeUnheldEvent: {
                                         exposed = try request.kind == .click ? window?.clickPoint() : window?.exposedPoint()
                                     }) { event, planned in
                let point = request.kind == .drag ? planned : (exposed ?? planned)
                postPointer(event, at: point, request: request)
            }
        case .key, .insert, .paste, .replace, .focus:
            let request = try NativeKeyboardIntent(
                unit: kind == "paste" ? "clipboard_paste" : kind == "focus" ? "prepare_receiver" : "key_sequence",
                kind: kind, parameters: parameters, foreground: false)
            try await window?.prepareReceiver(receipt: receipt, check: check, intent: request.kind)
            if request.kind == .focus {
                receipt.confirmation = "confirmed"
                receipt.detail = "The requested control has keyboard focus."
                return
            }
            let receiver: @MainActor () throws -> Void = {
                try check()
                try window?.checkReceiver()
            }
            if let window, kind == "key", let fields = locator as? [String: Any], !(fields["point"] is NSNull) {
                try receiver()
                let at = try window.exposedPoint()
                guard let move = CGEvent(mouseEventSource: try Input.source(), mouseType: .mouseMoved,
                                         mouseCursorPosition: at, mouseButton: .left) else {
                    throw DriverError("could not prepare cursor movement", code: .inputUnavailable)
                }
                let activity = NativeInputActivity.begin(device: .mouse, transport: .globalHID,
                    mechanism: "CGEvent.post.cghidEventTap", event: move, stage: .preparation)
                move.post(tap: .cghidEventTap)
                activity?.returned()
                receipt.recordPreparation("move system cursor to requested point")
                try await Task.sleep(for: .milliseconds(15))
            }
            let keyboardDispatch: NativeUnitBoundary.Dispatch = { checkEndpoint in
                try checkEndpoint()
                try dispatched()
            }
            func key(_ chord: String) async throws {
                try await Input.preparedKey(
                    chord, delivery: .desktop, validate: receiver, onDispatch: keyboardDispatch,
                    onPosted: posted, onCleanupUnknown: cleanupUnknown)
            }
            if request.kind == .replace { try await key("super+a") }
            let value = request.value!
            if request.kind == .key {
                try await key(value)
            } else if request.kind == .replace && value.isEmpty {
                try await key("BackSpace")
            } else if request.kind == .paste {
                try await deliverPaste(value, transaction: PasteboardTransaction(), receipt: receipt, check: receiver,
                                       recordDispatch: recordDispatch)
            } else {
                try await Input.preparedText(
                    value, delivery: .desktop, applicationPID: nil, validate: receiver,
                    onDispatch: keyboardDispatch, onPosted: posted, onCleanupUnknown: cleanupUnknown)
            }
        case .openMenu, .action:
            let request = try NativeObjectIntent(unit: "native_action", kind: kind, parameters: parameters)
            guard let window else { throw DriverError("action requires a foreground target", code: .invalidRequest) }
            try await window.prepareReceiver(receipt: receipt, check: check, intent: nil)
            try window.perform(request, dispatch: dispatched)
            posted()
        }
        receipt.dispatch = "dispatched"
    }

    private static func pointerEvents(_ request: NativePointerIntent, from: CGPoint) throws -> NativePointerEvents {
        // Pages are measured in display points. This supplies event distance
        // only; it neither validates nor redirects the supplied coordinates.
        var display = CGMainDisplayID(), count: UInt32 = 0
        _ = CGGetDisplaysWithPoint(from, 1, &display, &count)
        let bounds = CGDisplayBounds(display)
        let viewport = CGSize(width: max(1, bounds.width), height: max(1, bounds.height))
        return try NativePointerEvents(
            request: request, from: from, to: request.end, viewport: viewport, source: Input.source())
    }

    private static func postPointer(_ event: CGEvent, at point: CGPoint, request: NativePointerIntent) {
        NativePointerActivity.current?.posted(
            event.type, at: point, window: nil, kind: request.kind, count: request.count)
        event.location = point
        let effect = NativeInputActivity.begin(
            device: .mouse, transport: .globalHID, mechanism: "CGEvent.post.cghidEventTap", event: event)
        event.post(tap: .cghidEventTap)
        effect?.returned()
    }

    /// Only the final click is requested input. The wheel is relative to the
    /// list's viewport, not the display, and can move the cursor before posting.
    static func scrollToReveal(
        _ sample: NativeForegroundListViewport, direction: String, pages: Double,
        receipt: NativeExecutionReceipt, validate: () throws -> Void
    ) async throws {
        let at = sample.anchor
        let wheel = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll",
            parameters: ["x": at.x, "y": at.y, "direction": direction, "pages": pages],
            foreground: false, screen: true)
        let events = try NativePointerEvents(request: wheel, from: at, to: nil,
            viewport: sample.viewport.size, source: Input.source())
        try await NativeInputActivity.$stage.withValue(.preparation) {
            try await events.deliver(
                check: { _, _ in try validate() },
                post: { event, _ in
                    if event.type == .scrollWheel {
                        receipt.recordNonRepeatablePreparation("scroll list to reveal original item")
                    } else {
                        receipt.recordPreparation("position system pointer over original list")
                    }
                    postPointer(event, at: at, request: wheel)
                }, canRelease: { true }, skipped: receipt.recordCleanupUnknown,
                onDispatch: { try Input.requireDesktopInput() }, onPosted: {})
        }
    }

    /// Use the same physical click sequence as a requested click. Only the later
    /// key or text is requested input, even when focus acquisition changes the UI.
    static func clickToFocus(at start: CGPoint, receipt: NativeExecutionReceipt,
                             validate: () throws -> CGPoint) async throws {
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click",
            parameters: ["x": start.x, "y": start.y], foreground: false, screen: true)
        let events = try pointerEvents(click, from: start)
        var at = start, began = false
        try await events.deliver(
            check: { _, held in if !held { at = try validate() } },
            post: { event, _ in
                if !began {
                    receipt.recordPreparation("position system pointer for editor focus")
                    began = true
                }
                if event.type == .leftMouseDown { receipt.recordPreparation("click original editor for focus") }
                postPointer(event, at: at, request: click)
            }, canRelease: { true }, skipped: receipt.recordCleanupUnknown,
            onDispatch: { try Input.requireDesktopInput() }, onPosted: {})
    }

    private static func objectEndpoint(
        _ raw: Any?, resolve: (Any) throws -> NativeGlobalClickTarget
    ) throws -> @MainActor () throws -> CGPoint {
        guard let value = raw as? [String: Any] else {
            throw DriverError("drag endpoint missing", code: .invalidRequest)
        }
        if value["target"] != nil {
            let target = try resolve(value)
            return { try target.exposedPoint() }
        }
        let fields = try object(value, keys: ["x", "y"])
        let point = try CGPoint(x: number(fields["x"], label: "x"), y: number(fields["y"], label: "y"))
        return { point }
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
