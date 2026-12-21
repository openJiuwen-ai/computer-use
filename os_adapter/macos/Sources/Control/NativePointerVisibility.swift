// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A covered local web renderer can defer a wheel, or lose a captured
/// pointer if its delayed occlusion occurs in the middle of a drag.
/// Keep that same window rendering for the original sequence only.
/// Its readiness never authorizes input or replay. Delivery samples
/// the live scope, receiver, viewport and selected point after preparation.
@MainActor enum NativePointerVisibility {
    enum Start {
        case point(CGPoint)
        case handle(AXUIElement)
    }

    enum Source {
        case element(NativeElementPointerUnit)
        case image(NativePointerUnit, pixel: CGPoint)
        case drag(NativePointerUnit, Start)

        var preparation: String {
            if case .drag = self { return "requested visibility for the covered drag window" }
            return "requested visibility for the covered scroll window"
        }
    }

    /// Probe only the original image's translated point in its own application.
    /// No global hit, sibling search, or fallback point can request a stream.
    /// This evidence is discarded before the live input checks and positioning.
    static func capturedArea(
        pixel: CGPoint, in mapping: WindowGeometry.WindowMapping, window: AXUIElement?,
        until deadline: TimeInterval, using query: NativePointerRecipient.Queries = .init()
    ) throws -> AXUIElement? {
        guard let point = try? NativeCapturedPointerPlan(mapping: mapping).point(pixel),
            let hit = try query.serviceHit(mapping.pid, point, deadline), query.actualPID(hit) == mapping.pid,
            RequestDiagnostics.$deadline.withValue(deadline, operation: { query.belongs(hit, window, mapping) })
        else { return nil }
        return query.webArea(hit, mapping, mapping.pid)
    }

    static func deliver(
        _ source: Source, sharing: WindowSharing, operation: String,
        receipt: NativeExecutionReceipt, check: () throws -> Void, input: () async throws -> Void
    ) async throws {
        try await withStream(
            receipt: receipt, preparation: source.preparation, prepare: { onStart, pending in
                try await prepare(
                    source, sharing: sharing, operation: operation, check: check, onStart: onStart, pending: pending)
            }, input: input)
    }

    static func prepare(
        _ source: Source, sharing: WindowSharing, operation: String, check: () throws -> Void,
        onStart: @escaping @MainActor () -> Void, pending: (PasteVisibilityLease) -> Void
    ) async throws -> PasteVisibilityLease? {
        let purpose: WindowSharing.VisibilityPurpose
        let recent: NativeProcessIdentity?
        if case .drag(let unit, _) = source {
            // A fully covered but stable renderer can already handle a
            // directed drag. Avoid all optional queries in the usual case.
            guard let owner = sharing.recentVisibility.owner(unit.window.id) else { return nil }
            recent = owner
            purpose = .drag(operation)
        } else {
            recent = nil
            purpose = .wheel(operation)
        }
        let application: NSRunningApplication
        let currentWindow: () throws -> WindowGeometry.WindowMapping
        let content: (WindowGeometry.WindowMapping, TimeInterval) throws -> AXUIElement?
        switch source {
        case .element(let unit):
            application = unit.application
            currentWindow = { try NativeWindowUnit(application: unit.application, window: unit.window).mapping() }
            content = { mapping, _ in
                BackgroundEvents.hostedWebArea(unit.member ?? unit.element, in: mapping, actual: mapping.pid)
            }
        case .drag(let unit, .handle(let element)):
            application = unit.application
            currentWindow = { unit.window }
            content = { mapping, _ in
                BackgroundEvents.hostedWebArea(element, in: mapping, actual: mapping.pid)
            }
        case .image(let unit, let pixel), .drag(let unit, .point(let pixel)):
            application = unit.application
            currentWindow = { try unit.resolvingCaptureTranslation().window }
            content = { mapping, deadline in
                try capturedArea(pixel: pixel, in: mapping, window: unit.nativeWindow, until: deadline)
            }
        }
        let pid = application.processIdentifier
        guard let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, front != pid,
            let owner = NativeProcessIdentity.read(pid), recent == nil || recent == owner,
            let mapping = try? currentWindow(), mapping.pid == pid
        else { return nil }
        return try await sharing.prepareWindowVisibility(
            mapping, owner: application, purpose: purpose,
            requiresVisibility: { deadline in
                guard let area = try content(mapping, deadline) else { return false }
                let id = try AXMessaging.read(area, until: deadline) {
                    AXAccess.read(area, "ChromeAXNodeId").value as? String
                }
                guard NativeProviderTextValueEvidence.nodeID(id) != nil else { return false }
                try check()
                return NSWorkspace.shared.frontmostApplication?.processIdentifier == front
                    && NativeProcessIdentity.read(pid) == owner
            }, onStart: onStart, onUnconfirmedStop: pending)
    }

    static func withStream(
        receipt: NativeExecutionReceipt, preparation: String,
        prepare: @MainActor (_ onStart: @escaping @MainActor () -> Void, _ pending: (PasteVisibilityLease) -> Void)
            async throws -> PasteVisibilityLease?,
        input: () async throws -> Void
    ) async throws {
        var lease: PasteVisibilityLease?
        let result: Result<Void, Error>
        do {
            if let active = try await prepare({
                receipt.recordNonRepeatablePreparation(preparation)
            }, { lease = $0 }) {
                lease = active
            }
            try await input()
            result = .success(())
        } catch {
            result = .failure(error)
        }
        if let lease, !(await lease.stop()) { receipt.recordCleanupUnknown() }
        try result.get()
    }
}
