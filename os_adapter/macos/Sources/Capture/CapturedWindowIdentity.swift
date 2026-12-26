// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Identity retained with a window image. It validates that image's document,
/// owner and geometry; input routing is owned by the current execution units.
@MainActor final class CapturedWindowIdentity {
    struct DocumentEvidenceUnavailable: ClassifiedFailure, CustomStringConvertible, LocalizedError {
        let code = FailureCode.observationIncomplete
        let description = "the original screenshot document is temporarily unconfirmed"
        var errorDescription: String? { description }
    }

    typealias DocumentRead = @MainActor (AXUIElement, NativeWindowQueryTiming?) -> AXRead<String>
    private let readDocument: DocumentRead
    private let windowInfo: (CGWindowID) -> [String: Any]?
    private var nativeWindow: AXUIElement?
    private var document: String?
    private var requiresVisibleWindowForCapture = false

    init(
        readDocument: @escaping DocumentRead = WindowGeometry.documentIdentity,
        windowInfo: @escaping (CGWindowID) -> [String: Any]? = { WindowServerInfo.window($0) }
    ) {
        self.readDocument = readDocument
        self.windowInfo = windowInfo
    }

    func beginCapture(
        _ window: AXUIElement?, nativeTarget: WindowGeometry.WindowMapping? = nil,
        queryTiming: NativeWindowQueryTiming? = nil
    ) throws {
        nativeWindow = window
        try prepareForPixels(nativeTarget: nativeTarget, queryTiming: queryTiming)
    }

    func prepareForPixels(
        nativeTarget: WindowGeometry.WindowMapping? = nil, queryTiming: NativeWindowQueryTiming? = nil
    ) throws {
        // Only evidence available before pixels can establish a new constraint.
        // The retained image's later users can confirm that constraint, never
        // replace it with a document first seen after publication.
        try sampleDocument(collect: true, nativeTarget: nativeTarget, queryTiming: queryTiming)
    }

    func validateObservation(queryTiming: NativeWindowQueryTiming? = nil) throws {
        let metric = RequestDiagnostics.metrics?.start(.documentValidation)
        defer { metric?.end() }
        try sampleDocument(collect: false, queryTiming: queryTiming)
    }

    private func sampleDocument(
        collect: Bool, nativeTarget: WindowGeometry.WindowMapping? = nil, queryTiming: NativeWindowQueryTiming?
    ) throws {
        guard let nativeWindow, collect || document != nil else { return }
        try RequestDiagnostics.checkCancellation()
        var result = readDocument(nativeWindow, queryTiming)
        if document != nil, case .unavailable(let error) = result,
            [.cannotComplete, .failure, .noValue].contains(error) {
            // The provider failed to answer. Retry this getter once on the
            // original proxy without reacquiring pixels or resetting the budget.
            if collect { try RequestDiagnostics.checkObservationBudget() }
            else { try RequestDiagnostics.checkCancellation() }
            result = readDocument(nativeWindow, queryTiming)
        }
        try RequestDiagnostics.checkCancellation()
        switch result {
        case .value(let current):
            if let document, document != current {
                throw DriverError("the observed window now represents another document", code: .staleTarget)
            }
            if document == nil, collect { document = current }
        case .invalid:
            // The expired proxy is optional for a fresh image of an independently
            // identified window. A pinned document still depends on that proxy.
            guard document == nil, let nativeTarget,
                (try? currentMapping(nativeTarget, requireVisible: true))?.frame == nativeTarget.frame
            else { throw DriverError("the original screenshot window accessibility object expired", code: .staleTarget) }
            self.nativeWindow = nil
            requiresVisibleWindowForCapture = true
        case .unavailable, .unsupported:
            if document != nil {
                throw DocumentEvidenceUnavailable()
            }
        }
    }

    func validate(_ mapping: WindowGeometry.WindowMapping) throws {
        try validateObservation()
        try validateCaptureGeometry(mapping)
    }

    func validateCaptureGeometry(
        _ mapping: WindowGeometry.WindowMapping, current: [String: Any]? = nil
    ) throws {
        // The owner check just sampled this onscreen window. Offscreen
        // declarations can perform further AX calls and require a new row.
        let exact = (current?[kCGWindowNumber as String] as? NSNumber)?.uint32Value == mapping.id
            && (current?[kCGWindowIsOnscreen as String] as? NSNumber)?.boolValue == true
        let basis = try currentMapping(
            mapping, requireVisible: requiresVisibleWindowForCapture, current: exact ? current : nil)
        guard basis.frame == mapping.frame else {
            throw WindowCapturePending(description: "the original window changed geometry during screenshot capture")
        }
    }

    /// A fresh attempt selects its frame using the original window's current bounds.
    /// Acquired pixels still require an exact match with their own frame.
    func captureBasis(_ mapping: WindowGeometry.WindowMapping) throws -> WindowGeometry.WindowMapping {
        // An offscreen buffer may survive closure while a capture is awaiting pixels.
        try currentMapping(mapping, requireVisible: requiresVisibleWindowForCapture)
    }

    /// QUERY: retain the image's pixel extent, resolving only the current
    /// translation of this same window. Capture-time validation stays strict.
    func inputMapping(_ mapping: WindowGeometry.WindowMapping) throws -> WindowGeometry.WindowMapping {
        try validateObservation()
        return try NativeCapturedPointerPlan.resolve(original: mapping, current: currentMapping(mapping)).mapping
    }

    /// The original hover can move its own window. Keep the ordinary one
    /// window read when stable. Recheck the document and the new frame only
    /// for a proven translation, while no press has yet been attempted.
    func positionedInputMapping(_ mapping: WindowGeometry.WindowMapping) throws -> WindowGeometry.WindowMapping {
        let live = try currentMapping(mapping)
        let resolved = try NativeCapturedPointerPlan.resolve(original: mapping, current: live).mapping
        guard resolved.frame != mapping.frame else { return resolved }
        try validateObservation()
        return try validateGeometry(resolved)
    }

    /// The surrounding boundary owns document/scope validation. Before down,
    /// keep the resolved frame; during its held drag, retain identity and return
    /// the current origin solely for window-local event addressing.
    @discardableResult func validateGeometry(
        _ mapping: WindowGeometry.WindowMapping, continuingDrag: Bool = false
    ) throws -> WindowGeometry.WindowMapping {
        let current = try currentMapping(mapping)
        try NativeCapturedPointerPlan(mapping: mapping).requireCurrent(current, continuingDrag: continuingDrag)
        return current
    }

    private func currentMapping(
        _ mapping: WindowGeometry.WindowMapping, requireVisible: Bool = false, current: [String: Any]? = nil
    ) throws -> WindowGeometry.WindowMapping {
        let metric = RequestDiagnostics.metrics?.start(.windowValidation)
        defer { metric?.end() }
        guard let window = current ?? windowInfo(mapping.id),
            let pid = (window[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid == mapping.pid
        else { throw ObservationChanged("window disappeared or owner changed") }
        if requireVisible {
            guard (window[kCGWindowNumber as String] as? NSNumber)?.uint32Value == mapping.id else {
                throw ObservationChanged("the original screenshot window identity changed")
            }
            guard (window[kCGWindowIsOnscreen as String] as? NSNumber)?.boolValue == true else {
                throw DriverError("the original screenshot window is no longer confirmed on screen",
                                  code: .observationIncomplete)
            }
        }
        NativePointerTiming.record("captureGeometrySample", metadata: {
            ["window": mapping.id, "targetPID": mapping.pid,
             "retainedFrame": [mapping.frame.minX, mapping.frame.minY, mapping.frame.width, mapping.frame.height],
             "sampledBounds": window[kCGWindowBounds as String] as Any? ?? NSNull()]
        })
        guard let rawBounds = window[kCGWindowBounds as String] as? [String: Any],
            let bounds = CGRect(dictionaryRepresentation: rawBounds as CFDictionary),
            [bounds.minX, bounds.minY, bounds.width, bounds.height].allSatisfy(\.isFinite),
            bounds.width > 0, bounds.height > 0
        else { throw ObservationChanged("window disappeared or geometry changed") }
        return .init(
            id: mapping.id, pid: pid, frame: bounds, title: mapping.title, width: mapping.width, height: mapping.height)
    }
}
