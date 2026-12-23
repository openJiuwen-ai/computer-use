// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: construct only this selected native route; PREPARE/DISPATCH is deferred to its returned closure.
@MainActor enum BuildNativePointerRoutePass {
    static func targetCheck(
        for kind: NativePointerIntent.Kind, actuator: NativeInspectQuery.Actuator?,
        boundary: NativeUnitBoundary, operation: NativeOperation
    ) throws -> @MainActor () throws -> Void {
        guard kind == .scroll, actuator?.relation == "scrollPointer" else { return boundary.checkConditions }
        @MainActor func checkWheelSelection() throws {
            try boundary.checkSelection()
            try operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
        }
        // Route selection precedes cold application preparation. Tracking and hover
        // can subsequently change which scrolling region receives the next wheel.
        try checkWheelSelection()
        return {
            try boundary.checkConditions()
            try checkWheelSelection()
        }
    }

    static func queryGuard(
        for kind: NativePointerIntent.Kind, operation: NativeOperation,
        checkTarget: @escaping @MainActor () throws -> Void
    ) -> @MainActor () throws -> Void {
        // Wheel queries do not post. Guard the operation first and retain
        // the full window, modal and recipient checks after readiness and
        // each event's queries, for both retained elements and image points.
        guard kind == .scroll else { return checkTarget }
        return {
            try operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
        }
    }

    static func run(_ context: NativeRouteContext, expected: NativePointerIntent.Kind) throws -> SelectedNativeRoute {
        let contract = context.resolved.contract
        let op = context.operation
        let bound = context.command.target
        let kind = context.command.kind
        let intentKind = context.operation.request.kind
        let foreground = context.command.foreground
        let receipt = context.receipt
        let markDispatch = context.boundary.markDispatchInFlight

        let pointer = try NativePointerIntent(
            unit: kind, kind: intentKind, parameters: op.request.parameters, foreground: foreground,
            element: !(bound["capture"] is String))
        guard pointer.kind == expected else {
            throw DriverError("pointer primitive intent changed", code: .invalidRequest)
        }
        if let drag = pointer.addressedDrag {
            return try NativeAddressedDrag.route(drag, pointer: pointer, context: context)
        }
        let checkBoundary = try targetCheck(
            for: pointer.kind, actuator: contract.actuator, boundary: context.boundary, operation: op)
        let captured =
            try (bound["capture"] is String)
            ? NativePointerUnit(capture: context.resolved.binding.unit.resolveCapture(context.access.captures.input)) : nil
        let element =
            try captured == nil
            ? context.access.units.elementPointerUnit(context.resolved.binding.unit, actuator: contract.actuator) : nil
        let addressed = try element.map { unit in
            try op.wheelPointHandoff?.apply(to: unit, binding: bound, actuator: contract.actuator) ?? unit
        }
        try captured?.validateParameters(pointer)
        if kind == "prepare_receiver" {
            return .prepare {
                if let captured {
                    try await captured.prepareCaptured(
                        pointer,
                        check: checkBoundary, onPreparation: receipt.recordPreparation,
                        onCleanupUnknown: receipt.recordCleanupUnknown)
                } else if let element = addressed {
                    try await element.prepare(
                        check: checkBoundary, onPreparation: receipt.recordPreparation,
                        onCleanupUnknown: receipt.recordCleanupUnknown)
                }
                receipt.detail = "Pointer window route prepared; no requested pointer event sent."
                receipt.confirmation = "confirmed"
            }
        }
        let checkBeforeQuery = queryGuard(for: pointer.kind, operation: op, checkTarget: checkBoundary)
        return .dispatch {
            let willPostPointerPreparation: (String) throws -> Void = { step in
                try context.boundary.checkSelection()
                try RequestDiagnostics.checkCancellation()
                receipt.recordNonRepeatablePreparation("\(step) before \(intentKind)")
            }
            if let captured {
                let deliver: @MainActor () async throws -> Void = {
                    try await captured.deliver(
                        pointer, check: checkBoundary, checkHeldCapturedDrag: context.boundary.checkHeldCapturedDrag,
                        guardOperation: checkBeforeQuery,
                        onDispatch: {
                            if pointer.kind == .drag, !op.inputStarted {
                                NativeForegroundRestorationScope.current?.willDispatchInput()
                            }
                            try markDispatch()
                        }, onPosted: receipt.recordAccepted,
                        onCleanupUnknown: receipt.recordCleanupUnknown,
                        onPreparation: receipt.recordNonRepeatablePreparation,
                        willPostPointerPreparation: willPostPointerPreparation,
                        onPairedGestureDelivered: { receipt.dispatch = "dispatched" })
                }
                if pointer.kind == .drag {
                    try await NativeForegroundRestorationScope.perform(
                        target: BackgroundTarget(captured.application), onPreparation: receipt.recordPreparation,
                        onCleanupUnknown: receipt.recordCleanupUnknown, afterInput: true, inputState: {
                            receipt.dispatch == "notDispatched" ? .notDispatched
                                : receipt.dispatch == "dispatched" ? .completed : .uncertain
                        }, body: {
                            if !foreground, let pixel = pointer.start {
                                try await NativePointerVisibility.deliver(
                                    .drag(captured, .point(pixel)), sharing: context.access.sharing, operation: op.token,
                                    receipt: receipt, check: checkBoundary, input: deliver)
                            } else {
                                try await deliver()
                            }
                        })
                } else if !foreground, pointer.kind == .scroll, let pixel = pointer.start {
                    try await NativePointerVisibility.deliver(
                        .image(captured, pixel: pixel), sharing: context.access.sharing, operation: op.token,
                        receipt: receipt, check: checkBoundary, input: deliver)
                } else {
                    try await deliver()
                }
            } else if let element = addressed {
                @MainActor func deliver() async throws {
                    try await element.deliver(
                        pointer, check: checkBoundary,
                        guardOperation: checkBeforeQuery,
                        onDispatch: markDispatch, onPosted: receipt.recordAccepted,
                        onCleanupUnknown: receipt.recordCleanupUnknown,
                        willPostPointerPreparation: willPostPointerPreparation)
                }
                if !foreground, pointer.kind == .scroll, contract.actuator?.relation == "scrollPointer" {
                    try await NativePointerVisibility.deliver(
                        .element(element), sharing: context.access.sharing, operation: op.token, receipt: receipt,
                        check: checkBoundary, input: deliver)
                } else {
                    try await deliver()
                }
            }
            receipt.detail = "\(intentKind) pointer sequence dispatched."
            return false
        }

    }
}
