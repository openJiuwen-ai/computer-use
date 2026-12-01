// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor enum NativeAddressedDrag {
    private struct Endpoint {
        let point: CGPoint
        let mapping: WindowGeometry.WindowMapping
        let unit: NativeElementPointerUnit?
        var service: NativePointerRecipient? = nil
        var recheck: @MainActor () throws -> Void = {}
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

    static func route(
        _ drag: NativePointerIntent.AddressedDrag, pointer: NativePointerIntent, context: NativeRouteContext
    ) throws -> SelectedNativeRoute {
        try validateBinding(drag, primary: context.command.target)
        let bound = context.command.target
        let access = context.access
        let boundary = context.boundary
        let receipt = context.receipt
        return .dispatch {
            let elementTargets = [drag.from.target, drag.to.target].compactMap { $0 }
            @MainActor func checkEndpoints() throws {
                for target in elementTargets {
                    let input = try access.scopes.inputBinding(target.wire, input: true, addressedAction: false)
                    guard input.blocked.isEmpty else {
                        throw DriverError("drag endpoint is blocked by a modal", code: .blockedByModal)
                    }
                }
            }
            try boundary.checkConditions()
            try checkEndpoints()
            let capture = drag.usesImage ? try access.captures.input(bound) : nil
            let image = try capture.map { try NativeCapturedPointerPlan.resolve(original: $0.entry.mapping, current: $0.mapping) }

            @MainActor func resolve(
                _ endpoint: NativePointerIntent.AddressedDrag.Endpoint, pressToward destination: CGPoint? = nil
            ) throws -> Endpoint {
                switch endpoint {
                case .element(let target):
                    var unit = try access.units.elementPointerUnit(target.wire)
                    unit.kind = .drag
                    if let destination {
                        unit.directChildDragDestination = destination
                        let geometry = try unit.geometry()
                        return Endpoint(point: geometry.point, mapping: geometry.mapping, unit: unit,
                                        service: geometry.serviceRecipient, recheck: { try unit.checkDragPoint(geometry) })
                    }
                    let viewport = try unit.dragDestinationViewport()
                    guard let point = try unit.dragDestinationPoint(in: viewport) else {
                        throw DriverError("the selected drag destination has no available drop point", code: .inputUnavailable)
                    }
                    let usesAlternative = point != CGPoint(x: viewport.clipped.midX, y: viewport.clipped.midY)
                    return Endpoint(point: point, mapping: viewport.mapping, unit: unit, recheck: {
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
                    return Endpoint(point: try image.point(pixel), mapping: image.mapping, unit: nil)
                }
            }

            let to = try resolve(drag.to)
            let from = try resolve(drag.from, pressToward: to.point)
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
                }, checkHeldCapturedDrag: {
                    if capture != nil { try boundary.checkHeldCapturedDrag() }
                    else { try context.operation.check(write: true) }
                }, onDispatch: boundary.markDispatchInFlight, onPosted: receipt.recordAccepted,
                onCleanupUnknown: receipt.recordCleanupUnknown,
                onPreparation: receipt.recordNonRepeatablePreparation, confirmedService: from.service,
                willPostPointerPreparation: { step in
                    try boundary.checkSelection()
                    try RequestDiagnostics.checkCancellation()
                    receipt.recordNonRepeatablePreparation("\(step) before drag")
                }, checkPositionedDrag: {
                    try checkEndpoints()
                    try from.recheck()
                    try to.recheck()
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
