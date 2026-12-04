// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Carbon.HIToolbox
import CoreGraphics

/// Send one human pointer gesture on B. All positions come from the original
/// objects after preparation; the event endpoint owns posting and paired cleanup.
@MainActor enum IsolatedPointerInput {
    static func run(_ input: IsolatedTargetInput, gesture: NativeGlobalGesture) async throws -> CGPoint? {
        let target = input.target
        let end = input.end
        let receipt = gesture.receipt
        if try input.pointerAlreadySatisfied(receipt) { return nil }
        try target.geometry.validate()
        try end?.geometry.validate()
        try input.checkCloseControl()
        let initial = try target.foreground.point()
        _ = try await target.foreground.prepare(at: initial, receipt: receipt, check: gesture.check)
        if try input.pointerAlreadySatisfied(receipt) { return nil }

        let from = try target.verifiedPoint()
        let to = try end?.verifiedPoint()
        var parameters = input.parameters
        if let to {
            parameters.merge(["fromX": from.x, "fromY": from.y, "toX": to.x, "toY": to.y]) { _, point in point }
        } else {
            parameters["x"] = from.x
            parameters["y"] = from.y
        }
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: input.kind, parameters: parameters,
                                              foreground: false, screen: true)
        let viewport = try request.kind == .scroll ? target.pageSize() : CGSize(width: 1, height: 1)
        let source = try Input.source()
        let sequence = try NativePointerEvents(request: request, from: from, to: to, viewport: viewport, source: source)
        let boundDrag = try end?.foreground.element.map { _ in
            try IsolatedDragRelease(source: source, dragged: sequence.items.first { $0.event?.type == .leftMouseDragged }?.event)
        }
        let webDrop = IsolatedWebDrop(end: end, from: from, to: to, generation: boundDrag?.generation, check: gesture.check)
        if let to { try await webDrop?.prepare(at: to) }
        var press = from, drop = to, lastPosted = from
        var pressFrame: CGRect?
        var preparationPosted = false
        var postedInput = false
        var reachedEnd = false
        var displaced = false
        var releaseFailure: Error?
        var heldReceiverFailure: Error?
        var returnedToSource: CGPoint?

        func sourcePoint() throws -> CGPoint {
            guard target.foreground.element != nil, let startFrame = pressFrame,
                  NSWorkspace.shared.frontmostApplication?.processIdentifier == target.foreground.application.processIdentifier
            else { throw DriverError("the held drag lost its original source", code: .inputUnavailable) }
            try target.geometry.validate()
            let origin = try IsolatedObjectGeometry.heldPoint(press, from: startFrame, in: target.windowFrame())
            guard let window = target.foreground.window, BackgroundEvents.inputWindow(at: origin) == window else {
                throw DriverError("the source of the cancelled drag is covered", code: .inputUnavailable)
            }
            try target.requireElementHit(at: origin, in: target.foreground.application.processIdentifier)
            return origin
        }

        func checkedPress() throws {
            if try input.pointerAlreadySatisfied(receipt) { throw IsolatedMenuAlreadyOpen() }
            try input.checkCloseControl()
            press = try target.verifiedPoint()
            if let end {
                drop = try end.verifiedPoint()
                guard drop != press else {
                    throw DriverError("the original drag endpoints now coincide", code: .inputUnavailable)
                }
                pressFrame = try target.windowFrame()
            }
        }
        func dragPoint(_ planned: CGPoint) throws -> CGPoint {
            guard let to, let drop, let end, let pressFrame else {
                throw DriverError("the original drag endpoints are unavailable", code: .inputUnavailable)
            }
            let current = try target.windowFrame()
            let fraction = min(1, hypot(planned.x - from.x, planned.y - from.y) / hypot(to.x - from.x, to.y - from.y))
            let point = CGPoint(x: press.x + (drop.x - press.x) * fraction,
                                y: press.y + (drop.y - press.y) * fraction)
            if planned == to { try end.geometry.validate() }
            // A screenshot drag can itself move or resize the window, e.g. its titlebar.
            // The user's chosen screen trajectory remains the gesture in that case.
            guard end.foreground.element != nil else { return point }
            let position = try IsolatedObjectGeometry.heldPoint(point, from: pressFrame, in: current)
            if planned == to, let window = end.foreground.window {
                if let element = end.foreground.element, let bounds = AXAccess.frame(element), !bounds.contains(position) {
                    throw DriverError("the original drop control moved away from its prepared point", code: .inputUnavailable)
                }
                try IsolatedObjectGeometry.checkHeldDropWindow(expected: window,
                                                              hit: BackgroundEvents.inputWindowHit(at: position), isDragImage: { id in
                    guard let row = WindowServerInfo.window(id) else { return false }
                    return (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
                        == end.foreground.application.processIdentifier
                        && (row[kCGWindowLayer as String] as? NSNumber)?.intValue == Int(CGWindowLevelForKey(.draggingWindow))
                }, verifyElement: {
                    try end.requireElementHit(at: position, in: end.foreground.application.processIdentifier)
                })
            }
            return position
        }

        try await sequence.deliver(check: { _, _ in try gesture.check() }, post: { event, planned in
            let point: CGPoint
            postedInput = false
            switch event.type {
            case .leftMouseDown, .rightMouseDown, .otherMouseDown, .scrollWheel:
                try checkedPress()
                point = press
            case .leftMouseDragged:
                point = try dragPoint(planned)
                let dx = (point.x - press.x).rounded() - (lastPosted.x - press.x).rounded()
                let dy = (point.y - press.y).rounded() - (lastPosted.y - press.y).rounded()
                guard let x = Int64(exactly: dx), let y = Int64(exactly: dy) else {
                    throw DriverError("drag delta exceeds native event range", code: .invalidRequest)
                }
                event.setIntegerValueField(.mouseEventDeltaX, value: x)
                event.setIntegerValueField(.mouseEventDeltaY, value: y)
            case .leftMouseUp, .rightMouseUp, .otherMouseUp:
                // Captured pixels keep their original geometry check even though they do
                // not name a drop control. Their cleanup still releases at the last submitted point.
                if boundDrag == nil, reachedEnd, let to {
                    do {
                        guard try dragPoint(to) == lastPosted else {
                            throw DriverError("the drop point moved before release", code: .inputUnavailable)
                        }
                    } catch { releaseFailure = error }
                }
                point = lastPosted
            default:
                point = press
            }
            event.location = point
            let release = [.leftMouseUp, .rightMouseUp, .otherMouseUp].contains(event.type)
            if !release { try gesture.check() }
            if release, let boundDrag, displaced {
                releaseFailure = try IsolatedDragRelease.finish(validate: {
                    try gesture.check()
                    if let heldReceiverFailure { throw heldReceiverFailure }
                    guard reachedEnd, let to, try dragPoint(to) == lastPosted else {
                        throw DriverError("the original drop point is no longer available", code: .inputUnavailable)
                    }
                }, cancel: {
                    let owner = target.foreground.application
                    let nativeTransfer = boundDrag.ownsNativeTransfer(application: owner, window: target.foreground.window)
                    try IsolatedDragRelease.cancelRejected(nativeTransfer: nativeTransfer, escape: {
                        try boundDrag.cancel(gesture, application: owner)
                    }, retreat: {
                        let source = try boundDrag.retreat(gesture, from: lastPosted, verify: sourcePoint)
                        lastPosted = source
                        event.location = source
                        returnedToSource = source
                    })
                }, release: { cancelled, validate in
                    try NativeInputActivity.$stage.withValue(cancelled ? .cleanup : .input) {
                        try gesture.post(event, device: .mouse) {
                            try validate()
                            if let returnedToSource, try sourcePoint() != returnedToSource {
                                throw DriverError("the source of the cancelled drag moved before release", code: .inputUnavailable)
                            }
                        }
                    }
                })
            } else {
                let cleanup = release && (Task.isCancelled || request.kind == .drag && (!reachedEnd || releaseFailure != nil))
                let stage: NativeInputActivity.Stage = event.type == .mouseMoved ? .preparation : cleanup ? .cleanup : .input
                try NativeInputActivity.$stage.withValue(stage) { try gesture.post(event, device: .mouse) }
            }
            lastPosted = returnedToSource ?? point
            if event.type == .leftMouseDragged {
                if point != press { displaced = true }
                if planned == to { reachedEnd = true }
            }
            if event.type == .mouseMoved {
                if !preparationPosted {
                    receipt.recordPreparation("position pointer over original target")
                    preparationPosted = true
                }
            } else { postedInput = true }
            AgentPointer.current?.move(
                to: point, window: nil,
                pulse: request.kind == .click && [.leftMouseDown, .rightMouseDown, .otherMouseDown].contains(event.type),
                count: request.count, dragging: request.kind == .drag ? event.type != .leftMouseUp : nil)
        }, canRelease: { gesture.canRelease }, skipped: receipt.recordCleanupUnknown,
            onDispatch: gesture.willDispatch, onPosted: { if postedInput { gesture.recordPosted() } },
            liveWheelGeometry: { (request.direction!, request.pages!, try target.pageSize()) },
            afterDragMove: webDrop.map { readiness in { try await readiness.moved(from: press, to: lastPosted) } },
            beforeDragRelease: webDrop.map { readiness in {
                guard reachedEnd else { return }
                do { try await readiness.confirm(at: lastPosted) }
                catch { heldReceiverFailure = error; throw error }
            } },
            onPairedGestureDelivered: { if releaseFailure == nil { receipt.dispatch = "dispatched" } })
        if let releaseFailure { throw releaseFailure }
        return lastPosted
    }
}

/// Rejecting a drop while the left button is held still requires a real release.
@MainActor struct IsolatedDragRelease {
    private let escapeDown: CGEvent
    private let escapeUp: CGEvent
    private let returningDrag: CGEvent
    let generation: Int

    init(source: CGEventSource, dragged: CGEvent?) throws {
        guard let move = dragged?.copy(), let down = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(kVK_Escape), keyDown: true),
              let up = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(kVK_Escape), keyDown: false) else {
            throw DriverError("cannot allocate drag cancellation events", code: .inputUnavailable)
        }
        down.flags = []
        up.flags = []
        escapeDown = down
        escapeUp = up
        returningDrag = move
        generation = NSPasteboard(name: .drag).changeCount
    }

    func ownsNativeTransfer(application: NSRunningApplication, window: CGWindowID?) -> Bool {
        guard let window, NSPasteboard(name: .drag).changeCount != generation,
              let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, 0) as? [[String: Any]]
        else { return false }
        return NativePointerEvents.dragImages(in: rows, owner: application.processIdentifier, window: window,
                                             displayBounds: { nil })?.visible.isEmpty == false
    }

    static func cancelRejected(nativeTransfer: Bool, escape: () throws -> Void, retreat: () throws -> Void) throws {
        try escape()
        // AppKit consumes Escape for its own drag. A pointer-capture handler may
        // ignore keys and commit using the mouse-up point. Return the held mouse
        // to the same verified source before releasing in that case.
        if !nativeTransfer { try retreat() }
    }

    func retreat(_ gesture: NativeGlobalGesture, from previous: CGPoint, verify: () throws -> CGPoint) throws -> CGPoint {
        let source = try verify()
        guard let dx = Int64(exactly: (source.x - previous.x).rounded()),
              let dy = Int64(exactly: (source.y - previous.y).rounded()) else {
            throw DriverError("the return to the original drag source exceeds native coordinates", code: .inputUnavailable)
        }
        returningDrag.location = source
        returningDrag.setIntegerValueField(.mouseEventDeltaX, value: dx)
        returningDrag.setIntegerValueField(.mouseEventDeltaY, value: dy)
        try NativeInputActivity.$stage.withValue(.cleanup) {
            try gesture.post(returningDrag, device: .mouse) {
                guard try verify() == source else {
                    throw DriverError("the original drag source moved during cancellation", code: .inputUnavailable)
                }
            }
        }
        return source
    }

    func cancel(_ gesture: NativeGlobalGesture, application: NSRunningApplication) throws {
        try NativeInputActivity.$stage.withValue(.cleanup) {
            try gesture.post(escapeDown, device: .keyboard) {
                guard !application.isTerminated,
                      NSWorkspace.shared.frontmostApplication?.processIdentifier == application.processIdentifier else {
                    throw DriverError("the source of the held drag lost the foreground before cancellation", code: .inputUnavailable)
                }
            }
            try gesture.post(escapeUp, device: .keyboard)
        }
    }

    static func finish(validate: @escaping () throws -> Void, cancel: () throws -> Void,
                       release: (_ cancelled: Bool, _ beforeSubmit: () throws -> Void) throws -> Void) throws -> Error? {
        var rejected: Error?
        do {
            try release(false) {
                do { try validate() }
                catch { rejected = error; throw error }
            }
        } catch {
            // Session revocation (or a failed native post) cannot be retried as a drop.
            guard let rejected else { throw error }
            // Once cancel reaches the original drag, one real up clears our press.
            // If the key cannot be delivered to that session, PairedInput records
            // unknown cleanup; never submit an un-cancelled up to the rejected point.
            try cancel()
            try release(true, {})
            return rejected
        }
        return nil
    }
}
