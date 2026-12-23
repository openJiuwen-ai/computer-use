// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// PREPARE: one wheel in the original element's known scroll region, followed
/// by bounded readback. No focus, key recipe, target substitution or click.
@MainActor enum ScrollNativeClickTargetPass {
    private struct AlreadyVisible: Error {}

    typealias DeliverWheel = @MainActor (
        _ geometry: @escaping () throws -> NativePointerEvents.WheelGeometry, _ beforeWheel: () -> Void,
        _ tracking: ((String) throws -> Void)?
    ) async throws -> Void

    static func run(
        _ exposure: NativeElementViewport.Exposure, unit: NativeElementPointerUnit, delivery: NativeClickDelivery,
        deadline: TimeInterval, boundary: NativeUnitBoundary, receipt: NativeExecutionReceipt,
        evidence: NativeClickEvidence
    ) async throws {
        let pointer = unit.exposurePointerUnit(exposure)
        let request = try NativePointerIntent(
            unit: "pointer_sequence", kind: "scroll",
            parameters: ["direction": exposure.direction, "pages": exposure.pages], foreground: false, element: true)
        // An exposure probe has no selected wheel element. Its passive
        // receiver proof belongs to the boundary on both sides of a query.
        let check: @MainActor () throws -> Void = {
            try boundary.checkConditions()
            if exposure.probe {
                try NativeWindowScrollExposure.requirePassiveReceiver(
                    at: exposure.point, application: unit.application, window: unit.window, mapping: exposure.mapping)
            }
        }
        let basis = try await dispatchWheel(exposure, sampleViewport: unit.viewport, receipt: receipt, evidence: evidence) {
        geometry, beforeWheel, tracking in
            try await pointer.deliver(
                request, from: exposure.point, to: nil, viewport: exposure.viewport.size,
                check: check, guardOperation: check,
                onDispatch: beforeWheel, onPosted: {}, onCleanupUnknown: receipt.recordCleanupUnknown,
                delivery: delivery, willPostPointerPreparation: tracking, liveWheelGeometry: geometry)
        }
        guard let basis else { return }
        let waitUntil = min(deadline, ProcessInfo.processInfo.systemUptime + 0.4)
        repeat {
            // Waiting only samples the retained geometry. The boundary is
            // checked before every native event and again before the click.
            try RequestDiagnostics.checkCancellation()
            let sampled = try unit.viewport()
            guard sampled.mapping.id == exposure.mapping.id, sampled.mapping.pid == exposure.mapping.pid else {
                throw DriverError("the scroll preparation's original window changed", code: .staleTarget)
            }
            // A disappearing overlay bar / missing parent is not success. The
            // original target must become visible or move closer on this wheel's axis.
            let progressed = NativeElementViewport.progressed(
                frame: sampled.frame, clipped: sampled.clipped, window: sampled.mapping.frame,
                from: basis.frame, originalWindow: basis.mapping.frame, viewport: basis.viewport,
                direction: basis.direction)
            if progressed {
                evidence.confirmViewportProgress(window: exposure.mapping.id)
                return
            }
            try await Task.sleep(for: .milliseconds(20))
        } while ProcessInfo.processInfo.systemUptime < waitUntil
        throw DriverError(
            "the original element's scroll region did not move toward the target", code: .inputUnavailable)
    }

    static func dispatchWheel(
        _ exposure: NativeElementViewport.Exposure,
        sampleViewport: @escaping @MainActor () throws -> NativeElementViewport, receipt: NativeExecutionReceipt,
        evidence: NativeClickEvidence, deliver: DeliverWheel
    ) async throws -> NativeElementViewport.Exposure? {
        let detail = exposure.probe
            ? "probe passive window background to expose the original element"
            : "scroll original element into view"
        var recorded = false
        var basis: NativeElementViewport.Exposure?
        func record(_ action: String) {
            if !recorded {
                recorded = true
                evidence.record(.init(kind: .viewport, phase: .willSend, detail: action, window: exposure.mapping.id))
            }
            receipt.recordNonRepeatablePreparation(action)
        }
        defer {
            if recorded {
                evidence.record(.init(kind: .viewport, phase: .returned, detail: detail, window: exposure.mapping.id))
            }
        }
        do {
            try await deliver({
                // Tracking events may synchronously reveal the target or
                // replace the original scroll receiver at the frozen point.
                let observed = try sampleViewport()
                try RequestDiagnostics.checkCancellation()
                guard observed.mapping.id == exposure.mapping.id, observed.mapping.pid == exposure.mapping.pid else {
                    throw DriverError("the scroll preparation's original window changed", code: .staleTarget)
                }
                if !observed.clipped.isNull, !observed.clipped.isEmpty { throw AlreadyVisible() }
                guard let current = observed.exposure, CFEqual(current.region, exposure.region),
                    current.mapping.frame == exposure.mapping.frame, current.probe == exposure.probe,
                    (current.receiverBounds ?? current.viewport).contains(exposure.point)
                else {
                    throw DriverError("the original scroll preparation no longer owns the wheel point", code: .inputUnavailable)
                }
                // The click selected a control, and this original scroll region
                // can expose it on the axis required by its current layout.
                basis = current
                return (current.direction, current.pages, current.viewport.size)
            }, { record(detail) }, record)
        } catch is AlreadyVisible { return nil }
        return basis
    }
}
