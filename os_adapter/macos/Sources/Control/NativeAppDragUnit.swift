// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A window-addressed continuation of the same native pair used by Computer.
/// The recipient is selected once at press; later images may refresh coordinates
/// within that window but can never switch transport or adopt another window.
@MainActor enum NativeAppDragUnit {
    private struct Endpoint {
        let point: CGPoint
        let pointer: NativePointerUnit
        let element: AXUIElement?
        let service: NativePointerRecipient?
    }

    private static func endpoint(
        _ binding: [String: Any], request: NativeDragSession.Request, access: NativeControlAccess
    ) throws -> Endpoint {
        let input = try access.scopes.inputBinding(binding, input: true, addressedAction: false)
        guard input.blocked.isEmpty else {
            throw DriverError("drag window is blocked by a modal", code: .blockedByModal)
        }
        if let pixel = request.point {
            guard binding["capture"] is String, binding["node"] is NSNull else {
                throw DriverError("application drag coordinates require their window image", code: .invalidRequest)
            }
            let capture = try access.captures.input(binding)
            guard capture.blocked.isEmpty else {
                throw DriverError("drag window is blocked by a modal", code: .blockedByModal)
            }
            let pointer = NativePointerUnit(capture: capture)
            return Endpoint(point: try pointer.point(pixel), pointer: pointer, element: nil, service: nil)
        }
        guard binding["node"] is String, binding["capture"] is NSNull else {
            throw DriverError("application drag requires an image point or element", code: .invalidRequest)
        }
        var element = try access.units.elementPointerUnit(binding, actuator: nil)
        element.kind = .drag
        let geometry = try element.geometry()
        let pointer = NativePointerUnit(
            application: element.application, window: geometry.mapping, nativeWindow: element.window,
            pointerRequirement: .addressedWindow, recipientElement: element.element)
        return Endpoint(point: geometry.point, pointer: pointer, element: element.element,
                        service: geometry.serviceRecipient)
    }

    static func run(
        _ operation: NativeOperation, target: [String: Any], receipt: NativeExecutionReceipt,
        access: NativeControlAccess
    ) async throws {
        let kind = operation.request.kind
        guard !operation.request.globalInput, ["drag_begin", "drag_move", "drag_end"].contains(kind) else {
            throw DriverError("application drag requires a directed staged intent", code: .invalidRequest)
        }
        let scope = try NativeDragSession.Scope(globalInput: false, target: target)
        _ = try access.drags.admit(kind: kind, parameters: operation.request.parameters,
                                  globalInput: false, writable: true, target: target)
        let check: @MainActor () throws -> Void = {
            try operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
        }
        let dispatch: @MainActor () throws -> Void = {
            try check()
            operation.recordInputDispatch()
            receipt.dispatch = "unknown"
            access.recordEffect()
        }
        if kind == "drag_end" {
            let sent = try await access.drags.end(
                parameters: operation.request.parameters, onDispatch: check,
                onPosted: receipt.recordAccepted, scope: scope, onRelease: {
                    operation.recordInputDispatch()
                    receipt.dispatch = "unknown"
                    access.recordEffect()
                })
            receipt.dispatch = sent ? "dispatched" : "notDispatched"
            receipt.detail = sent ? "Application drag released." : "Application drag already released; no input sent."
            if sent, try access.drags.state(["gestureId": operation.request.parameters["gestureId"]!])["releaseDispatch"]
                as? String == "notDispatched" {
                receipt.dispatch = "notDispatched"
                receipt.detail = "Application drag ended; its original recipient is unavailable, so no mouse-up was dispatched."
                receipt.confirmation = "confirmed"
            }
            if !sent { receipt.confirmation = "confirmed" }
            return
        }
        let request = try NativeDragSession.Request(kind: kind, parameters: operation.request.parameters, permitsElement: true)
        var endpoint = try endpoint(target, request: request, access: access)
        if kind == "drag_begin" {
            _ = try await endpoint.pointer.prepareWindowContext(
                atNative: endpoint.point, kind: .drag, check: check,
                onPreparation: receipt.recordPreparation, onCleanupUnknown: receipt.recordCleanupUnknown)
            // Preparation may translate the window. Resolve from the original
            // retained source again, never reuse its old screen coordinate.
            endpoint = try self.endpoint(target, request: request, access: access)
            try endpoint.pointer.requirePointReadiness(atNative: endpoint.point, kind: .drag)
        }
        var parameters = operation.request.parameters
        parameters["x"] = Double(endpoint.point.x)
        parameters["y"] = Double(endpoint.point.y)
        let window = endpoint.pointer.window
        if kind == "drag_move" {
            try await access.drags.move(
                parameters: parameters, check: check, onDispatch: dispatch, onPosted: receipt.recordAccepted,
                scope: scope, windowID: window.id)
            receipt.dispatch = "dispatched"
            receipt.detail = "Application drag moved while retaining its original press."
            return
        }
        try BackgroundEvents.requirePointerRoute(window: window)
        let foregroundHit = endpoint.pointer.foregroundWindow(at: endpoint.point)
            ? endpoint.pointer.inputWindowHit(at: endpoint.point) : nil
        let recipient = try endpoint.service ?? NativePointerRecipient.resolve(
            window, nativeWindow: endpoint.pointer.nativeWindow, element: endpoint.element, at: endpoint.point,
            foregroundHit: foregroundHit)
        let eventWindow = try recipient.validate(host: window)
        guard let hostProcess = NativeProcessIdentity.read(window.pid),
              let receiverProcess = NativeProcessIdentity.read(eventWindow.pid) else {
            throw DriverError("drag recipient disappeared", code: .staleTarget)
        }
        let postRelease = try BackgroundEvents.dragReleasePoster(window: eventWindow)
        var currentEventWindow = eventWindow
        let validate: @MainActor () throws -> Void = {
            guard NativeProcessIdentity.read(window.pid) == hostProcess,
                  NativeProcessIdentity.read(eventWindow.pid) == receiverProcess,
                  let row = WindowServerInfo.window(eventWindow.id),
                  let live = NativeInputWindowQuery.row(row), live.pid == eventWindow.pid else {
                throw DriverError("the original drag recipient disappeared or changed", code: .staleTarget)
            }
            currentEventWindow = .init(id: live.id, pid: live.pid, frame: live.frame,
                                       title: eventWindow.title, width: eventWindow.width, height: eventWindow.height)
            try BackgroundEvents.requirePointerRoute(window: currentEventWindow)
        }
        try validate()
        try await access.drags.begin(
            parameters: parameters, source: Input.source(),
            takeDesktop: { let lease = try operation.takeDesktopLease(); return { lease.release() } },
            check: check, onDispatch: dispatch,
            post: { [pointer = AgentPointer.current] event in
                if event.type == .leftMouseUp {
                    // Cleanup has its own process/window check and no dependency
                    // on a capture or on the ended public operation.
                    _ = postRelease(event, {})
                } else {
                    BackgroundEvents.post(event, window: currentEventWindow, point: event.location,
                                          presenterPID: window.pid, presenterWindow: window.id)
                }
                pointer?.heldEvent(event.type, at: event.location, window: currentEventWindow)
            }, postRelease: { event in _ = postRelease(event, {}) },
            onEnded: { [pointer = AgentPointer.current] point in pointer?.ended(at: point, window: currentEventWindow) },
            onPosted: receipt.recordAccepted, scope: scope, validateOwner: validate,
            makeEvent: { type, point, source in
                try NativeAppDragEvents.event(type, at: point, source: source, window: eventWindow.id)
            }, windowID: window.id, releaseEvent: { event, willPost in
                var effect: NativeInputActivity.Effect?
                let sent = postRelease(event) {
                    willPost()
                    effect = NativeInputActivity.begin(
                        device: .mouse, transport: .process, mechanism: "CGEvent.postToPid",
                        pid: eventWindow.pid, window: eventWindow.id, event: event,
                        presenterPID: window.pid, windowOrderScope: .addressedWindow)
                }
                effect?.returned()
                return sent
            }, deadlineRelease: { event in postRelease(event, {}) })
        receipt.dispatch = "dispatched"
        receipt.detail = "Application drag press dispatched; observe the window to confirm the content effect."
    }
}
