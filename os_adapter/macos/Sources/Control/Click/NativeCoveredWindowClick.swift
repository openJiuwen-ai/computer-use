// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// An application-scoped AX hit can stop in a sibling window above the addressed element.
/// Selecting the original window lets the provider hit-test its contents before mouseDown.
@MainActor enum NativeCoveredWindowClick {
    enum Ordering { case selectMain, raise }

    static func ordering(mainWritable: Bool, canRaise: @autoclosure () -> Bool) -> Ordering? {
        if mainWritable { return .selectMain }
        return canRaise() ? .raise : nil
    }

    private static func ordering(_ window: AXUIElement) -> Ordering? {
        func canRaise() -> Bool {
            var actions: CFArray?
            return AXUIElementCopyActionNames(window, &actions) == .success && (actions as? [String])?.contains(kAXRaiseAction) == true
        }
        return ordering(mainWritable: AXAccess.writable(window, kAXMainAttribute).value == true, canRaise: canRaise())
    }

    static func offer(_ sibling: CGWindowID, captured: Bool = false) -> NativeClickContract {
        .init(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected, admission: .preparationRequired,
              reason: "Another window of the application covers the requested point.",
              preparationOptions: ["background"], coveringSibling: sibling, pointerRequirement: .addressedWindow,
              requiresExactElementHit: !captured)
    }

    static func sibling(
        _ unit: NativeElementPointerUnit, _ viewport: NativeElementViewport, _ observed: NativeElementPointerUnit.Observation
    ) -> CGWindowID? {
        let geometry = observed.geometry, mapping = geometry.mapping
        guard unit.singleLeftClick, unit.member == nil, unit.logicalWindow == nil, unit.qtComboChoice == nil,
            observed.basis == .backgroundGeometry || observed.basis == .rejected,
            let hit = observed.hit, let owner = WindowGeometry.owningWindow(hit, pid: mapping.pid, in: unit.window),
            !CFEqual(owner, unit.window), BackgroundEvents.accessibilityProcessID(unit.element) == mapping.pid,
            viewport.parentPath != nil || AXAccess.element(unit.element, kAXWindowAttribute).map({ CFEqual($0, unit.window) }) == true
        else { return nil }
        return sibling(owner, over: unit.window, at: geometry.point, mapping: mapping)
    }

    static func sibling(
        _ owner: AXUIElement, over window: AXUIElement, at point: CGPoint, mapping: WindowGeometry.WindowMapping
    ) -> CGWindowID? {
        guard !CFEqual(owner, window), let covering = NativeInputWindowQuery.sibling(owner, mapping: mapping),
            covering.frame.contains(point), AXAccess.read(owner, kAXModalAttribute).value as? Bool != true,
            BackgroundEvents.capabilities.windowDirectedTransport, ordering(window) != nil
        else { return nil }
        return covering.id
    }

    static func prepare(
        _ cover: CGWindowID, _ unit: NativeElementPointerUnit, boundary: NativeUnitBoundary,
        receipt: NativeExecutionReceipt, evidence: NativeClickEvidence
    ) throws {
        try boundary.checkConditions()
        let viewport = try unit.viewport()
        let observed = try unit.observedGeometry(in: viewport)
        if observed.basis == .exactHit, observed.hit.map({ CFEqual($0, unit.element) }) == true { return }
        guard sibling(unit, viewport, observed) == cover else {
            throw NativePreparationUnavailable(description: "The original window's covering sibling changed.")
        }
        try selectWindow(unit.window, mapping: viewport.mapping, application: unit.application,
                         boundary: boundary, receipt: receipt, evidence: evidence)
        // The element's retained contract requires an exact hit at preparation and at dispatch.
    }

    private struct ReinspectPixel: NativeClickMechanismFailure, CustomStringConvertible {
        let code = FailureCode.inputUnavailable
        let description = "The original window now supplies the receiver for the captured point."
        func recovery(in context: NativeClickRecoveryContext) -> NativeClickRecovery { .refreshWithinScope }
    }

    /// A captured pixel can become a spreadsheet cell, an editor, or an ordinary mouse receiver.
    /// Reinspect once inside the same call with the original pixel and gesture intact.
    static func prepareCaptured(
        _ cover: CGWindowID, _ pointer: NativePointerUnit, pixels: CGPoint, boundary: NativeUnitBoundary,
        receipt: NativeExecutionReceipt, evidence: NativeClickEvidence
    ) throws {
        guard let window = pointer.nativeWindow else { throw NativePreparationUnavailable(description: "Missing original window.") }
        func currentHit() throws -> (owner: AXUIElement?, point: CGPoint, mapping: WindowGeometry.WindowMapping) {
            try boundary.checkConditions()
            let current = try pointer.resolvingCaptureTranslation()
            try current.validateWindowIdentity()
            let point = try current.point(pixels), mapping = current.window
            let hit = NativeInputWindowQuery.pointHit(at: point, application: mapping.pid).element
            let owner = hit.flatMap { CFEqual($0, window) ? window : WindowGeometry.owningWindow($0, pid: mapping.pid, in: window) }
            return (owner, point, mapping)
        }
        let before = try currentHit()
        if let owner = before.owner, CFEqual(owner, window) { throw ReinspectPixel() }
        guard let owner = before.owner, sibling(owner, over: window, at: before.point, mapping: before.mapping) == cover
        else { throw NativePreparationUnavailable(description: "The window covering the captured point changed.") }
        try selectWindow(window, mapping: before.mapping, application: pointer.application,
                         boundary: boundary, receipt: receipt, evidence: evidence)
        guard try currentHit().owner.map({ CFEqual($0, window) }) == true else {
            throw NativePreparationUnavailable(description: "The original window still cannot identify the captured point.")
        }
        throw ReinspectPixel()
    }

    private static func selectWindow(
        _ window: AXUIElement, mapping: WindowGeometry.WindowMapping, application: NSRunningApplication,
        boundary: NativeUnitBoundary, receipt: NativeExecutionReceipt, evidence: NativeClickEvidence
    ) throws {
        guard let mechanism = ordering(window) else {
            throw NativePreparationUnavailable(description: "The original window no longer offers a way to expose its point.")
        }
        let id = mapping.id, detail = mechanism == .raise ? "raise original window for hit testing" : "select original window for hit testing"
        func record(_ phase: NativePreparationEffect.Phase) {
            let event = NativePreparationEffect(kind: .windowSelection, phase: phase, detail: detail, window: id)
            NativeForegroundRestorationScope.current?.record(event)
            evidence.record(event)
        }
        var sent = false
        func willSend() {
            receipt.recordNonRepeatablePreparation(detail)
            record(.willSend)
            sent = true
        }
        func checkTarget() throws {
            try boundary.checkConditions()
            try BackgroundTarget(application).validate(input: true)
            try BackgroundEvents.requireWindowOwner(mapping)
        }
        let status: AXError
        switch mechanism {
        case .selectMain:
            status = try AXMessaging.setAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue, window: id) {
                try checkTarget()
                willSend()
            }
        case .raise:
            try checkTarget()
            status = AXMessaging.performAction(window, kAXRaiseAction as CFString, window: id, onCall: willSend)
        }
        if sent {
            try NativeDocumentContext.checkSelectionResult(status)
            record(.returned)
        }
        if status == .invalidUIElement { throw DriverError("The original window disappeared.", code: .staleTarget) }
        guard sent, status == .success else {
            throw NativePreparationUnavailable(description: "The original window could not be selected for hit testing.")
        }
    }
}
