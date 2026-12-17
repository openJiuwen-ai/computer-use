// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// An explicit window-image position precedes a key in the same desktop lease.
/// A process-directed move can select a canvas region without clicking, changing
/// the physical pointer, or posting an activation notification.
@MainActor struct NativeWindowPointKey {
    let key: String
    let pixel: CGPoint

    init(_ parameters: [String: Any]) throws {
        let args = try object(parameters, keys: ["key", "at"])
        key = try string(args["key"], label: "key", nonempty: true)
        let point = try object(args["at"], keys: ["x", "y"])
        let x = try number(point["x"], label: "x"), y = try number(point["y"], label: "y")
        guard x.isFinite, y.isFinite, x >= 0, y >= 0 else {
            throw DriverError("invalid image position for key", code: .invalidRequest)
        }
        pixel = CGPoint(x: x, y: y)
        // Command shortcuts may require a distinct application preparation,
        // which can replace the hovered region or raise a covered window.
        guard !NativeKeyboardIntent.usesWindowCommand(.key, key: key) else {
            throw DriverError("positioned keys cannot prepare application commands", code: .unsupportedOperation)
        }
    }

    /// A canvas can expose the focused window itself. Require its exact local
    /// identity just as for a concrete responder. Missing focus does not count.
    static func localReceiver(
        _ state: NativeReceiverSnapshot, window: AXUIElement, mapping: WindowGeometry.WindowMapping,
        actualPID: @MainActor (AXUIElement) -> pid_t? = BackgroundEvents.accessibilityProcessID,
        windowID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> AXUIElement? {
        let focused = state.focusedWindowRead?.value.map { CFEqual(window, $0) }
        let owner = state.rawFocusOwner.map { CFEqual(window, $0) }
        guard mapping.id != 0, windowID(window).map({ $0 == mapping.id }) != false,
            state.windowRoute != "no", state.scopeRoute == "yes",
            let reported = state.window, CFEqual(window, reported),
            let current = state.rawFocus, actualPID(current) == mapping.pid,
            state.focus.map({ CFEqual(current, $0) }) != false, state.rawLocalFocus != false,
            focused != false, owner != false
        else { return nil }
        // AXFocusedWindow and the responder's own window are independent
        // evidence. A partial report need not discard an addressed receiver.
        let local = owner ?? (CFEqual(current, window) || windowID(current) == mapping.id)
        guard local, focused == true || state.rawLocalFocus == true else { return nil }
        return current
    }

    private static func receiver(
        _ binding: [String: Any], mapping: WindowGeometry.WindowMapping, access: NativeControlAccess
    ) throws -> NativeKeyboardRecipient.LocalFocus {
        // Keep the immutable capture as the command target. Its corresponding
        // object scope supplies live keyboard and modal evidence only.
        var root = binding
        root["capture"] = NSNull()
        let scoped = try access.scopes.inputBinding(root)
        guard scoped.blocked.isEmpty else {
            throw DriverError("the original keyboard window is blocked by a modal", code: .blockedByModal)
        }
        let unit = try access.units.keyboardUnit(scoped.unit, actuator: nil, receiver: nil)
        guard unit.windowCommandScope, unit.element == nil, unit.application.processIdentifier == mapping.pid else {
            throw DriverError("the captured window has no local keyboard target", code: .inputUnavailable)
        }
        let state = try NativeReceiverSnapshot.read(application: unit.application, window: unit.window)
        guard let focus = localReceiver(state, window: unit.window, mapping: mapping) else {
            throw DriverError("the captured window has no confirmed local responder", code: .inputUnavailable)
        }
        return .init(element: focus, window: unit.window)
    }

    static func recheck(
        _ focus: NativeKeyboardRecipient.DispatchFocus, source: WindowGeometry.WindowMapping,
        boundary: NativeUnitBoundary,
        receiver: @escaping @MainActor () throws -> NativeKeyboardRecipient.LocalFocus,
        capture: @escaping @MainActor () throws -> (mapping: WindowGeometry.WindowMapping, blocked: [String]),
        trackingMenu: @escaping @MainActor () -> Bool
    ) -> @MainActor () throws -> NativeCapturedPointerPlan {
        // Sample the receiver and the live position once immediately before
        // positioning. Revalidate both across the move and before every down.
        var image: NativeCapturedPointerPlan?
        let check = boundary.keyboardDispatchCheck {
            try focus.bindPositionedReceiver(receiver())
            let live = try capture()
            if let image {
                try image.requireCurrent(live.mapping)
            } else {
                image = try .resolve(original: source, current: live.mapping)
            }
            // A hover can present a menu while the directory is sampled.
            if live.blocked.isEmpty, trackingMenu() {
                throw DriverError("a menu now owns the positioned key", code: .inputUnavailable)
            }
            return live.blocked
        }
        return {
            try check()
            guard let image else { throw DriverError("missing keyboard image position", code: .inputUnavailable) }
            return image
        }
    }

    private func move(
        _ image: NativeCapturedPointerPlan, receipt: NativeExecutionReceipt, reason: String,
        post: @MainActor (CGEvent, WindowGeometry.WindowMapping, CGPoint) -> Void
    ) throws {
        let point = try image.point(pixel)
        let move = try NativePointerEvents.windowPosition(point, windowID: image.mapping.id)
        try RequestDiagnostics.checkCancellation()
        NativeInputActivity.$stage.withValue(.preparation) {
            receipt.recordNonRepeatablePreparation(reason)
            post(move, image.mapping, point)
        }
    }

    func positioning(
        receipt: NativeExecutionReceipt, check: @escaping @MainActor () throws -> NativeCapturedPointerPlan,
        foregroundPointer: @escaping @MainActor (pid_t) -> CGPoint?,
        post: @escaping @MainActor (CGEvent, WindowGeometry.WindowMapping, CGPoint) -> Void
    ) -> (move: @MainActor () throws -> Void, validate: @MainActor () throws -> Void) {
        var cursorAtMove: CGPoint?
        return ({
            let image = try check()
            cursorAtMove = foregroundPointer(image.mapping.pid)
            try move(image, receipt: receipt, reason: "window-directed positioning before key", post: post)
        }, {
            let image = try check()
            // A foreground canvas can consume a real pointer move while its
            // receiver is being checked. Restore only the explicitly requested
            // local hover, once, before any modifier or business key is down.
            guard let initial = cursorAtMove else { return }
            cursorAtMove = nil
            guard let current = foregroundPointer(image.mapping.pid),
                current != initial, current != (try image.point(pixel)) else { return }
            try move(image, receipt: receipt, reason: "refresh window-directed positioning before key", post: post)
            // Hover may expose a new menu, modal, receiver or geometry.
            _ = try check()
        })
    }

    static func route(_ context: NativeRouteContext) throws -> SelectedNativeRoute {
        let command = context.command, contract = context.resolved.contract
        guard command.kind == "key_sequence", !command.foreground, context.operation.intent == "key",
            let id = command.target["capture"] as? String, contract.node == nil, contract.within.isEmpty,
            contract.actuator == nil, contract.receiver == nil
        else { throw DriverError("invalid positioned window key", code: .invalidRequest) }
        let request = try Self(context.operation.request.parameters)
        return .dispatch {
            // The retained image supplies only immutable identity and scale.
            // Its geometry and blockers are sampled at the actual move below.
            let source = try context.access.captures.retained(id).mapping
            try BackgroundEvents.requirePointerRoute(window: source)
            try BackgroundEvents.requireKeyboardRoute()
            let target = try BackgroundEvents.keyboardRecipient(source)
            guard target.localKeyboardWindow != nil, target.remoteElement == nil else {
                throw DriverError("the image and key need the same local receiver", code: .inputUnavailable)
            }
            let focus = NativeKeyboardRecipient.DispatchFocus()
            let delivery = NativeKeyboardDelivery.process(target).followingLocalReceiver(focus)
            let boundary = context.boundary, receipt = context.receipt
            let check = recheck(focus, source: source, boundary: boundary, receiver: {
                try receiver(command.target, mapping: source, access: context.access)
            }, capture: {
                let live = try context.access.captures.input(command.target)
                return (live.mapping, live.blocked)
            }, trackingMenu: { NativePresentedMenu.current(pid: source.pid) != nil })
            let position = request.positioning(receipt: receipt, check: check, foregroundPointer: { pid in
                guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { return nil }
                return CGEvent(source: nil)?.location
            }, post: { BackgroundEvents.post($0, window: $1, point: $2) })
            // Prepare only after allocating the complete pair. Check the
            // original receiver and image again before every down.
            try await Input.preparedKey(
                request.key, delivery: delivery, validate: position.validate,
                onDispatch: boundary.markDispatchCheckingReceiver, onPosted: receipt.recordAccepted,
                onCleanupUnknown: receipt.recordCleanupUnknown, beforeFirstKeyDown: {
                    try boundary.checkSelection()
                    try position.move()
                })
            if let original = focus.expected, !CFEqual(original.element, original.window) {
                receipt.detail = "Key sent to the local receiver after window-directed positioning."
            } else {
                receipt.detail = "Key sent after window-directed positioning. In-app receiver unconfirmed."
            }
            return false
        }
    }
}
