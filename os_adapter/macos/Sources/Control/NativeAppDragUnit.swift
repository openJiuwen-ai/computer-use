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

        @MainActor func resolveRecipient() throws -> NativePointerRecipient {
            if let service { return service }
            let foregroundHit = NativeAppDragUnit.foregroundHit(
                application: pointer.application.processIdentifier, window: pointer.window.id, element: element
            ) {
                pointer.inputWindowHit(at: point)
            }
            return try NativePointerRecipient.resolve(
                pointer.window, nativeWindow: pointer.nativeWindow, element: element, at: point, foregroundHit: foregroundHit)
        }
    }

    /// The receiver row identifies the transport. After hover, resolve the
    /// original element or capture again even if that row still matches.
    /// It cannot establish the live image basis or the absence of a modal.
    struct Press {
        let host: WindowGeometry.WindowMapping
        let receiver: WindowGeometry.WindowMapping
        let point: CGPoint

        // Decoration stores a window-local offset. Use the frame just
        // sampled for this event, unless it belongs to a separate receiver.
        func previewWindow(at current: WindowGeometry.WindowMapping) -> WindowGeometry.WindowMapping {
            current.id == host.id && current.pid == host.pid ? current : host
        }

        func refreshed(_ resolve: () throws -> Self) throws -> Self {
            let fresh = try resolve()
            guard fresh.host.id == host.id, fresh.host.pid == host.pid,
                fresh.receiver.id == receiver.id, fresh.receiver.pid == receiver.pid else {
                throw DriverError("drag recipient changed before press", code: .staleTarget)
            }
            return fresh
        }
    }

    static func foregroundHit(
        application: pid_t, window: CGWindowID, element: AXUIElement?,
        front: () -> pid_t? = { NSWorkspace.shared.frontmostApplication?.processIdentifier },
        sample: () -> NativeInputWindowHit
    ) -> NativeInputWindowHit? {
        // A retained element supplies its own receiver evidence. For a point,
        // keep the AX fallback and the window ID from the same input hit.
        guard element == nil, front() == application else { return nil }
        let hit = sample()
        return hit.windowID == window ? hit : nil
    }

    private static func endpoint(
        _ binding: [String: Any], request: NativeDragSession.Request, access: NativeControlAccess
    ) throws -> Endpoint {
        if let pixel = request.point {
            guard binding["capture"] is String, binding["node"] is NSNull else {
                throw DriverError("application drag coordinates require their window image", code: .invalidRequest)
            }
            // The command already matches the admitted session and target.
            // input checks this exact image binding, live modal scope and
            // document as it maps the point, also on the post-preparation read.
            let capture = try access.captures.input(binding)
            guard capture.blocked.isEmpty else {
                throw DriverError("drag window is blocked by a modal", code: .blockedByModal)
            }
            let pointer = NativePointerUnit(capture: capture)
            return Endpoint(point: try pointer.point(pixel), pointer: pointer, element: nil, service: nil)
        }
        let input = try access.scopes.inputBinding(binding, input: true, addressedAction: false)
        guard input.blocked.isEmpty else {
            throw DriverError("drag window is blocked by a modal", code: .blockedByModal)
        }
        guard binding["node"] is String, binding["capture"] is NSNull else {
            throw DriverError("application drag requires an image point or element", code: .invalidRequest)
        }
        var element = try access.units.elementPointerUnit(input.unit, actuator: nil)
        element.kind = .drag
        let geometry = try element.geometry()
        let pointer = NativePointerUnit(
            application: element.application, window: geometry.mapping, nativeWindow: element.window,
            pointerRequirement: .addressedWindow, recipientElement: element.element)
        return Endpoint(point: geometry.point, pointer: pointer, element: element.element,
                        service: geometry.serviceRecipient)
    }

    /// The held pair already owns its directed transport. Each new event
    /// needs fresh process identities and a live window, whose one row proves
    /// both ownership and the current coordinate transform.
    static func validateReceiver(
        _ eventWindow: WindowGeometry.WindowMapping, hostProcess: NativeProcessIdentity, receiverProcess: NativeProcessIdentity,
        readProcess: (pid_t) -> NativeProcessIdentity? = NativeProcessIdentity.read,
        readWindow: (CGWindowID) -> [String: Any]? = { WindowServerInfo.window($0) }
    ) throws -> WindowGeometry.WindowMapping {
        guard let host = readProcess(hostProcess.pid), host == hostProcess,
              (eventWindow.pid == host.pid ? host : readProcess(eventWindow.pid)) == receiverProcess,
              let row = readWindow(eventWindow.id), let live = NativeInputWindowQuery.row(row),
              live.id == eventWindow.id, live.pid == eventWindow.pid else {
            throw DriverError("the original drag recipient disappeared or changed", code: .staleTarget)
        }
        return .init(id: live.id, pid: live.pid, frame: live.frame,
                     title: eventWindow.title, width: eventWindow.width, height: eventWindow.height)
    }

    static func prepareHover(receipt: NativeExecutionReceipt, post: () throws -> Void) rethrows {
        try NativeInputActivity.$stage.withValue(.preparation) {
            receipt.recordNonRepeatablePreparation("window-directed hover before drag")
            try post()
        }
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
        defer {
            if let id = operation.request.parameters["gestureId"] as? String, access.drags.cleanupUnconfirmed(for: id) {
                receipt.recordCleanupUnknown()
            }
        }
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
            receipt.detail = sent ? "Application drag release dispatched." : "Application drag already released; no input sent."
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
        var active: PasteVisibilityLease?
        var pendingFile: NativeFileDrag?
        do {
            if kind == "drag_begin" {
                let preparation = try await endpoint.pointer.prepareWindowContext(
                    atNative: endpoint.point, kind: .drag, check: check,
                    onPreparation: receipt.recordPreparation, onCleanupUnknown: receipt.recordCleanupUnknown)
                if preparation == .alreadyReady, endpoint.service?.isRemote != true,
                    let start = request.point.map(NativePointerVisibility.Start.point)
                        ?? endpoint.element.map(NativePointerVisibility.Start.handle)
                {
                    let source = NativePointerVisibility.Source.drag(endpoint.pointer, start)
                    active = try await NativePointerVisibility.prepare(
                        source, sharing: access.sharing, operation: operation.token, check: check,
                        onStart: { receipt.recordNonRepeatablePreparation(source.preparation) },
                        pending: { _ in receipt.recordCleanupUnknown() })
                }
                // Preparation may translate the window. Resolve from the original
                // retained source again, never reuse its old screen coordinate.
                endpoint = try self.endpoint(target, request: request, access: access)
                try endpoint.pointer.requirePointReadiness(atNative: endpoint.point, kind: .drag)
            }
            var parameters = operation.request.parameters
            parameters["x"] = Double(endpoint.point.x)
            parameters["y"] = Double(endpoint.point.y)
            var continuing = kind == "drag_move"
            @MainActor func stepCheck() -> @MainActor () throws -> Void {
                let boundary = access.scopes.heldDragBoundary(scope)
                let pointer = endpoint.pointer
                let destination = NativePointerUnit.pendingElementDocument(
                    kind == "drag_move" ? target["node"] as? String : nil, window: pointer.nativeWindow,
                    observed: access.objects.observedWindowDocument)
                return {
                    try boundary?()
                    try destination?()
                    try pointer.validateDragDocument(continuing: continuing)
                    try check()
                }
            }
            if kind == "drag_move" {
                try await access.drags.move(
                    parameters: parameters, check: stepCheck(), onDispatch: dispatch, onPosted: receipt.recordAccepted,
                    scope: scope, windowID: endpoint.pointer.window.id)
                receipt.dispatch = "dispatched"
                receipt.detail = "Application drag motion dispatched."
                return
            }
            let original = endpoint.pointer
            try BackgroundEvents.requirePointerRoute(window: original.window)
            var recipient = try endpoint.resolveRecipient()
            pendingFile = NativeFileDrag(recipient, host: original.window, nativeWindow: original.nativeWindow)
            try await pendingFile?.prepare(
                original.application, start: endpoint.point, end: nil, held: true, check: stepCheck(),
                onPreparation: receipt.recordNonRepeatablePreparation, onCleanupUnknown: receipt.recordCleanupUnknown)
            if try await recipient.prepareWebContentDrag(
                host: original.window,
                activity: NativeApplicationContextUnit(application: original.application, commandWindow: original.window.id),
                check: {
                    try check()
                    try original.validateWindowIdentity()
                }, onPreparation: receipt.recordNonRepeatablePreparation, onCleanupUnknown: receipt.recordCleanupUnknown,
                onNativePreparation: receipt.recordOptionalActivity) || pendingFile != nil
            {
                // Local activity can change the content or move the window.
                // Re-resolve the original binding once before starting the pair.
                endpoint = try self.endpoint(target, request: request, access: access)
                let current = endpoint.pointer.window
                guard current.id == original.window.id, current.pid == original.window.pid else {
                    throw DriverError("drag window changed during local preparation", code: .staleTarget)
                }
                try endpoint.pointer.requirePointReadiness(atNative: endpoint.point, kind: .drag)
                recipient = try endpoint.resolveRecipient()
                guard !recipient.isRemote else {
                    throw DriverError("drag receiver changed during local preparation", code: .inputUnavailable)
                }
                parameters["x"] = Double(endpoint.point.x)
                parameters["y"] = Double(endpoint.point.y)
            }
            let window = endpoint.pointer.window
            let eventWindow = try recipient.validate(host: window)
            guard let hostProcess = NativeProcessIdentity.read(window.pid),
                  let receiverProcess = NativeProcessIdentity.read(eventWindow.pid) else {
                throw DriverError("drag recipient disappeared", code: .staleTarget)
            }
            let postRelease = try BackgroundEvents.dragReleasePoster(window: eventWindow)
            var currentEventWindow = eventWindow
            let validate: @MainActor () throws -> Void = {
                currentEventWindow = try validateReceiver(eventWindow, hostProcess: hostProcess, receiverProcess: receiverProcess)
            }
            var fileDrag = pendingFile
            var press = Press(host: window, receiver: eventWindow, point: endpoint.point)
            @MainActor func refresh() throws -> CGPoint {
                let fresh = try press.refreshed {
                    let current = try self.endpoint(target, request: request, access: access)
                    try current.pointer.requirePointReadiness(atNative: current.point, kind: .drag)
                    let host = current.pointer.window
                    let recipient = try current.resolveRecipient()
                    let receiver = try recipient.validate(host: host, pressPoint: current.point)
                    if fileDrag == nil {
                        fileDrag = NativeFileDrag(recipient, host: host, nativeWindow: current.pointer.nativeWindow)
                    }
                    try fileDrag?.requireSource(recipient, at: current.point)
                    return Press(host: host, receiver: receiver, point: current.point)
                }
                try validate()
                guard currentEventWindow.frame == fresh.receiver.frame else {
                    throw DriverError("drag recipient moved while resolving the press", code: .inputUnavailable)
                }
                try check()
                press = fresh
                return fresh.point
            }
            try validate()
            if currentEventWindow.frame != eventWindow.frame {
                let point = try refresh()
                parameters["x"] = Double(point.x)
                parameters["y"] = Double(point.y)
            }
            let settle: @MainActor () async -> Bool = { [active] in
                let stopped = await active?.stop() ?? true
                let restored = await fileDrag?.finish() ?? true
                return stopped && restored
            }
            try await access.drags.begin(
                parameters: parameters, source: Input.source(),
                takeDesktop: {
                    let lease = try operation.takeDesktopLease()
                    active = nil
                    pendingFile = nil
                    return { lease.release() }
                },
                check: stepCheck(), onDispatch: {
                    try dispatch()
                    fileDrag?.willPress()
                }, post: { event in
                    AgentPointer.current?.move(
                        to: event.location, window: press.previewWindow(at: currentEventWindow),
                        dragging: NativeAppDragEvents.buttonDown(for: event.type))
                    if event.type == .leftMouseUp {
                        // Cleanup has its own process/window check and no dependency
                        // on a capture or on the ended public operation.
                        _ = postRelease(event, {})
                    } else {
                        BackgroundEvents.post(event, window: currentEventWindow, point: event.location,
                                              presenterPID: window.pid, presenterWindow: window.id)
                        if event.type == .leftMouseDown { continuing = true }
                    }
                }, postRelease: { event in _ = postRelease(event, {}) },
                onEnded: { [pointer = AgentPointer.current] point in
                    pointer?.move(to: point, window: press.previewWindow(at: currentEventWindow), dragging: false)
                },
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
                }, deadlineRelease: { event in postRelease(event, {}) },
                prepareDirectedHover: { post in
                    try check()
                    try prepareHover(receipt: receipt, post: post)
                }, resolvePress: { try refresh() }, checkFileDrag: { try fileDrag?.require($0) },
                finishPreparation: settle)
            receipt.dispatch = "dispatched"
            receipt.detail = "Application drag press dispatched."
        } catch {
            // Before transfer, even an allocation or target failure must drain
            // a started stream. Only the held pair can stop it afterwards.
            if let active, !(await active.stop()) { receipt.recordCleanupUnknown() }
            if let pendingFile, !(await pendingFile.finish()) { receipt.recordCleanupUnknown() }
            throw error
        }
    }
}
