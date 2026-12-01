// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Some selectable text rows forward AXPress to their activation point, even
/// when a visible strip of the row remains. Retain the row across its own reveal.
struct NativeClippedTextPress: Equatable {
    let element: AXUIElement
    let window: AXUIElement
    let windowID: CGWindowID

    static func == (lhs: Self, rhs: Self) -> Bool {
        lhs.windowID == rhs.windowID && CFEqual(lhs.element, rhs.element) && CFEqual(lhs.window, rhs.window)
    }

    static func exposed(point: CGPoint, frame: CGRect, window: CGRect) -> Bool? {
        guard !window.isEmpty, !window.isInfinite, !frame.isInfinite, frame.contains(point) else { return nil }
        return window.contains(point)
    }

    @MainActor static func sample(_ element: AXUIElement, role: String?, actions: [NativeAction.Item]?) -> Self? {
        guard role == kAXStaticTextRole, let actions else { return nil }
        let names = Set(actions.map(\.name))
        guard names.contains(kAXPressAction), names.contains("AXScrollToVisible"),
            !names.isDisjoint(with: ["AXScrollDownByPage", "AXScrollUpByPage"]),
            AXAccess.read(element, kAXSelectedAttribute).value is NSNumber,
            let window = AXAccess.element(element, kAXWindowAttribute),
            let id = BackgroundEvents.nativeWindowID(window) else { return nil }
        let row = Self(element: element, window: window, windowID: id)
        return row.exposure() == false ? row : nil
    }

    @MainActor func exposure() -> Bool? {
        guard let current = AXAccess.element(element, kAXWindowAttribute), CFEqual(current, window),
            BackgroundEvents.nativeWindowID(current) == windowID, let point = AXAccess.activationPoint(element),
            let frame = WindowGeometry.hint(element)?.frame, let viewport = WindowGeometry.hint(window)?.frame
        else { return nil }
        return Self.exposed(point: point, frame: frame, window: viewport)
    }

    @MainActor func prepare(
        operation: NativeOperation, boundary: NativeUnitBoundary, receipt: NativeExecutionReceipt,
        evidence: NativeClickEvidence
    ) async throws {
        try boundary.checkConditions()
        guard let visible = exposure() else { throw DriverError("the original row's activation point changed", code: .staleTarget) }
        if visible { return }
        guard !operation.didRevealTextPress else { throw DriverError("the row was already revealed in this click", code: .inputUnavailable) }
        let detail = "scroll the original selectable row's activation point into its window"
        var called = false
        let status = AXMessaging.performAction(element, "AXScrollToVisible" as CFString) {
            called = true
            operation.recordTextPressReveal()
            receipt.recordPreparation(detail)
            evidence.record(.init(kind: .viewport, phase: .willSend, detail: detail, window: windowID))
        }
        if called { evidence.record(.init(kind: .viewport, phase: .returned, detail: detail, window: windowID)) }
        guard status == .success else { throw DriverError("row reveal returned AX error \(status.rawValue)", code: .inputUnavailable) }
        let until = min(operation.deadline, ProcessInfo.processInfo.systemUptime + 0.4)
        repeat {
            try boundary.checkConditions()
            if exposure() == true {
                evidence.confirmViewportProgress(window: windowID)
                return
            }
            try await Task.sleep(for: .milliseconds(20))
        } while ProcessInfo.processInfo.systemUptime < until
        throw DriverError("the original row's activation point remains outside its window", code: .inputUnavailable)
    }
}
