// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor enum NativeAddressedDrag {
    struct Endpoint {
        let point: CGPoint
        let mapping: WindowGeometry.WindowMapping
        let unit: NativeElementPointerUnit?
        var bounds: CGRect? = nil
        var pixel: CGPoint? = nil
        var service: NativePointerRecipient? = nil
        var recheck: @MainActor () throws -> Void = {}

        @MainActor func retains(_ other: Self) -> Bool {
            guard mapping.id == other.mapping.id, mapping.pid == other.mapping.pid,
                  service == nil, other.service == nil else { return false }
            if let unit, let original = other.unit {
                // A changed destination may not authorize moving the source
                // to an alternative hit on otherwise unchanged geometry.
                return CFEqual(unit.window, original.window) && CFEqual(unit.element, original.element)
                    && (point == other.point || bounds != other.bounds || mapping.frame != other.mapping.frame)
            }
            // An image endpoint retains the same pixel on its original
            // capture. Only the frame origin can affect its native position.
            guard unit == nil, other.unit == nil, let pixel, pixel == other.pixel,
                  let plan = try? NativeCapturedPointerPlan.resolve(original: other.mapping, current: mapping)
            else { return false }
            return (try? plan.point(pixel)) == point
        }
    }

    struct Position {
        let window: WindowGeometry.WindowMapping
        let start: CGPoint
        let end: CGPoint
    }

    static func positioned(
        from: Endpoint, to: Endpoint, canRefresh: Bool, sample: () throws -> (Endpoint, Endpoint)
    ) throws -> Position? {
        do {
            try from.recheck()
            try to.recheck()
            return nil
        } catch {
            // Only an unsent, local drag with a retained element can follow
            // layout changes here. A lost hit alone cannot select a new point.
            guard canRefresh, from.service == nil, to.service == nil, from.unit != nil || to.unit != nil,
                  error is ObservationChanged || (error as? DriverError)?.code == .inputUnavailable
            else { throw error }
            try RequestDiagnostics.checkCancellation()
            let (start, end) = try sample()
            guard start.retains(from), end.retains(to),
                  start.mapping.frame != from.mapping.frame || start.bounds != from.bounds || end.bounds != to.bounds
            else { throw error }
            try requireSameWindow(start.mapping, end.mapping, source: start.point, destination: end.point)
            try start.recheck()
            try end.recheck()
            return Position(window: end.pixel != nil ? end.mapping : start.mapping, start: start.point, end: end.point)
        }
    }

    static func validateBinding(
        _ drag: NativePointerIntent.AddressedDrag, primary: [String: Any]
    ) throws {
        let operation = try NativeTarget(primary)
        guard operation.instance != nil, operation.surface != nil else {
            throw DriverError("element drag requires its original application scope", code: .invalidRequest)
        }
        if drag.usesImage {
            guard operation.capture != nil, operation.node == nil else {
                throw DriverError("an image endpoint requires its original capture binding", code: .invalidRequest)
            }
        } else {
            guard operation.capture == nil, operation.node == drag.from.target?.node,
                operation.surface == drag.from.target?.surface
            else { throw DriverError("element drag must retain its press element", code: .invalidRequest) }
        }
        for target in [drag.from.target, drag.to.target].compactMap({ $0 }) {
            try target.requireSession(operation.session)
        }
    }

    static func heldCheck(
        for drag: NativePointerIntent.AddressedDrag,
        observed: (NativeDragSession.Scope) -> (@MainActor () throws -> Void)?,
        checkCapture: @escaping @MainActor () throws -> Void,
        checkDestination: (@MainActor () throws -> Void)? = nil,
        checkOperation: @escaping @MainActor () throws -> Void
    ) -> @MainActor () throws -> Void {
        // Any image keeps its per-event capture checks. For two elements
        // the source owns tracking. Keep its original window scope and the
        // pending destination's observed document, independent of leaf replacement.
        guard !drag.usesImage, let source = drag.from.target else { return checkCapture }
        let changed = observed(.init(session: source.session, instance: source.instance,
                                     rootWindow: source.rootWindow, surface: source.surface))
        return {
            try changed?()
            try checkDestination?()
            try checkOperation()
        }
    }

    /// A window-bound element can build its unit from the same check.
    /// Later press checks take their own sample, as does any new geometry.
    static func checkEndpoints(
        of drag: NativePointerIntent.AddressedDrag, input: ([String: Any]) throws -> NativeInputBinding
    ) throws -> (from: NativeUnitTarget?, to: NativeUnitTarget?) {
        func checked(_ endpoint: NativePointerIntent.AddressedDrag.Endpoint) throws -> NativeUnitTarget? {
            guard let target = endpoint.target else { return nil }
            let binding = try input(target.wire)
            guard binding.blocked.isEmpty else {
                throw DriverError("drag endpoint is blocked by a modal", code: .blockedByModal)
            }
            return binding.unit
        }
        return try (checked(drag.from), checked(drag.to))
    }

    static func route(
        _ drag: NativePointerIntent.AddressedDrag, pointer: NativePointerIntent, context: NativeRouteContext
    ) throws -> SelectedNativeRoute {
        try validateBinding(drag, primary: context.command.target)
        let bound = context.command.target
        let access = context.access
        let boundary = context.boundary
        let receipt = context.receipt
        return .dispatch {
            @MainActor func sample(_ wire: [String: Any]) throws -> NativeInputBinding {
                try access.scopes.inputBinding(wire, input: true, addressedAction: false)
            }
            try boundary.checkConditions()
            let units = try checkEndpoints(of: drag, input: sample)
            let capture = drag.usesImage ? try access.captures.input(bound) : nil
            let image = try capture.map { try NativeCapturedPointerPlan.resolve(original: $0.entry.mapping, current: $0.mapping) }

            @MainActor func resolve(
                _ endpoint: NativePointerIntent.AddressedDrag.Endpoint,
                sampled: NativeUnitTarget? = nil, on image: NativeCapturedPointerPlan?,
                pressToward destination: CGPoint? = nil
            ) throws -> Endpoint {
                switch endpoint {
                case .element(let target):
                    var unit = try access.units.elementPointerUnit(sampled ?? .live(target.wire))
                    unit.kind = .drag
                    if let destination {
                        unit.directChildDragDestination = destination
                        let geometry = try unit.geometry()
                        return Endpoint(point: geometry.point, mapping: geometry.mapping, unit: unit,
                                        bounds: geometry.visible, service: geometry.serviceRecipient,
                                        recheck: { try unit.checkDragPoint(geometry) })
                    }
                    let viewport = try unit.dragDestinationViewport()
                    guard let point = try unit.dragDestinationPoint(in: viewport) else {
                        throw DriverError("the selected drag destination has no available drop point", code: .inputUnavailable)
                    }
                    let usesAlternative = point != CGPoint(x: viewport.clipped.midX, y: viewport.clipped.midY)
                    return Endpoint(point: point, mapping: viewport.mapping, unit: unit, bounds: viewport.clipped, recheck: {
                        let current = try unit.dragDestinationViewport()
                        guard current.mapping.id == viewport.mapping.id, current.mapping.pid == viewport.mapping.pid,
                              current.mapping.frame == viewport.mapping.frame, current.clipped.contains(point)
                        else { throw ObservationChanged("the drag destination moved before the press") }
                        guard try unit.dragDestinationPoint(
                            in: current, retaining: point, requiresConfirmation: usesAlternative) != nil
                        else {
                            throw ObservationChanged("the original drag destination changed at its drop point before the press")
                        }
                    })
                case .pixel(let pixel):
                    guard let image else {
                        throw DriverError("the retained drag image is unavailable", code: .staleTarget)
                    }
                    return Endpoint(point: try image.point(pixel), mapping: image.mapping, unit: nil, pixel: pixel)
                }
            }

            let to = try resolve(drag.to, sampled: units.to, on: image)
            let from = try resolve(drag.from, sampled: units.from, on: image, pressToward: to.point)
            try requireSameWindow(from.mapping, to.mapping, source: from.point, destination: to.point)
            let host = capture?.mapping ?? from.mapping
            guard let element = from.unit ?? to.unit else {
                throw DriverError("element drag has no original element", code: .invalidRequest)
            }
            let native = NativePointerUnit(
                application: element.application, window: host,
                nativeWindow: capture?.entry.surface.element ?? element.window,
                observedWindowAttributes: capture?.entry.windowAttributes, capturedImage: capture?.entry,
                pointerRequirement: .addressedWindow, recipientElement: from.unit?.element)
            let checkDestination = capture == nil ? NativePointerUnit.pendingElementDocument(
                drag.to.target?.node, window: to.unit?.window, observed: access.objects.observedWindowDocument) : nil
            try await native.deliver(
                pointer, from: from.point, to: to.point, viewport: host.frame.size,
                check: boundary.checkConditions, guardOperation: { try context.operation.check(write: true) },
                captureGeometry: { mapping, held in
                    if let capture {
                        return try capture.entry.screen.validateInputGeometry(mapping, continuingDrag: held)
                    }
                    guard let raw = WindowServerInfo.window(mapping.id), let live = NativeInputWindowQuery.row(raw) else {
                        throw ObservationChanged("the original drag window disappeared")
                    }
                    let current = WindowGeometry.WindowMapping(
                        id: live.id, pid: live.pid, frame: live.frame, title: mapping.title,
                        width: mapping.width, height: mapping.height)
                    try NativeCapturedPointerPlan(mapping: mapping).requireCurrent(current, continuingDrag: held)
                    return current
                }, checkHeldCapturedDrag: heldCheck(
                    for: drag, observed: access.scopes.heldDragBoundary, checkCapture: boundary.checkHeldCapturedDrag,
                    checkDestination: checkDestination, checkOperation: { try context.operation.check(write: true) }),
                onDispatch: boundary.markDispatchInFlight, onPosted: receipt.recordAccepted,
                onCleanupUnknown: receipt.recordCleanupUnknown,
                onPreparation: receipt.recordNonRepeatablePreparation, confirmedService: from.service,
                willPostPointerPreparation: { step in
                    try boundary.checkSelection()
                    try RequestDiagnostics.checkCancellation()
                    receipt.recordNonRepeatablePreparation("\(step) before drag")
                }, checkPositionedDrag: { canRefresh in
                    _ = try checkEndpoints(of: drag, input: sample)
                    return try positioned(from: from, to: to, canRefresh: canRefresh) {
                        let refreshed = try capture.map {
                            NativeCapturedPointerPlan(mapping: try $0.entry.screen.inputMapping($0.entry.mapping))
                        }
                        let destination = try resolve(drag.to, on: refreshed)
                        let source = try resolve(drag.from, on: refreshed, pressToward: destination.point)
                        return (source, destination)
                    }
                }, onPairedGestureDelivered: { receipt.dispatch = "dispatched" })
            receipt.detail = "drag pointer sequence dispatched."
            return false
        }
    }

    static func requireSameWindow(
        _ from: WindowGeometry.WindowMapping, _ to: WindowGeometry.WindowMapping, source: CGPoint, destination: CGPoint
    ) throws {
        guard from.id == to.id, from.pid == to.pid else {
            throw DriverError("a UI drag must start and end in one window", code: .unsupportedOperation)
        }
        guard from.frame == to.frame else {
            throw ObservationChanged("the drag window moved while its endpoints were being resolved")
        }
        guard from.frame.contains(source), to.frame.contains(destination), source != destination else {
            throw DriverError("drag endpoints must be distinct points in their original window", code: .invalidRequest)
        }
    }
}
