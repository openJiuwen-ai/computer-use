// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Restore the still-focused user's window above a document promoted by a
/// native menu, while preserving that menu's tracking session.
@MainActor struct NativeMenuWindowOrder {
    typealias Window = NativeWindowOrder.Window
    @MainActor struct Document {
        let id: CGWindowID
        let element: AXUIElement?

        func owns(
            _ window: AXUIElement, nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
        ) -> Bool {
            nativeID(window) == id && element.map { CFEqual($0, window) } != false
        }
    }

    enum Trigger {
        case click, confirmedContextMenu, addressedContextClick, text

        var requiresExactOrder: Bool {
            self == .addressedContextClick || self == .confirmedContextMenu
        }

        func acceptsObservation(_ observedPopup: Bool, dispatch: String) -> Bool {
            self != .confirmedContextMenu || observedPopup && dispatch == "dispatched"
        }
    }
    private let trigger: Trigger
    let document: Document
    let order: NativeUserWindowOrder
    var owner: NativeProcessIdentity { order.owner }
    var supportsPendingMenuOpen: Bool { trigger == .confirmedContextMenu }

    func needsPendingMenuOrderRestoration(_ rows: [[String: Any]]) -> Bool {
        supportsPendingMenuOpen
            && rows.contains { NativePresentedMenu.isPopup($0, of: owner.pid) }
            && NativeUserWindowOrder.expectedOrder(
                original: order.original, current: NativeUserWindowOrder.windows(rows),
                owner: owner.pid, opener: document.id, exactOriginal: true) != nil
    }

    static func capture(_ plan: NativeClickPlan, scopes: any NativeScopeAccess) -> Self? {
        guard !plan.command.foreground else { return nil }
        switch plan.target {
        case .element(let unit) where plan.pointer?.count == 1 && plan.pointer?.button == "left":
            return capture(app: unit.application) { buttonDocument(unit.element, in: unit.window) }
        case .captured(let unit) where plan.pointer?.count == 1 && plan.pointer?.button == "left":
            // A captured point already identifies its physical document. A canvas
            // can present a native menu without exposing any button at that point.
            return capture(app: unit.application) { Document(id: unit.window.id, element: nil) }
        case .action(_, let action, _):
            return capture(action: action, binding: plan.command.target, scopes: scopes)
        default: return nil
        }
    }

    static func capture(action: String, binding: [String: Any], scopes: any NativeScopeAccess) -> Self? {
        guard action == kAXPressAction, let source = scopes.retainedForegroundSource(binding) else { return nil }
        return capture(app: source.application) { source.element.flatMap { buttonDocument($0, in: nil) } }
    }

    static func captureContextMenu(binding: [String: Any], scopes: any NativeScopeAccess) -> Self? {
        guard binding["node"] is String, let source = scopes.retainedForegroundSource(binding), let element = source.element
        else { return nil }
        return capture(app: source.application, trigger: .confirmedContextMenu) {
            guard let fixed = try? scopes.fixedInputWindow(.live(binding)),
                fixed.application.isEqual(source.application)
            else { return nil }
            return contextualDocument(element, in: fixed.window)
        }
    }

    static func captureAddressedContextClick(
        app: NSRunningApplication, element: AXUIElement, window: AXUIElement
    ) -> Self? {
        capture(app: app, trigger: .addressedContextClick) { contextualDocument(element, in: window) }
    }

    static func captureCapturedContextClick(_ pointer: NativePointerUnit) -> Self? {
        guard pointer.nativeWindow != nil else { return nil }
        return capture(app: pointer.application, trigger: .addressedContextClick) {
            capturedContextDocument(pointer)
        }
    }

    static func capturedContextDocument(
        _ pointer: NativePointerUnit,
        subrole: (AXUIElement) -> String? = { AXAccess.read($0, kAXSubroleAttribute).value as? String },
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID,
        ownerPID: (AXUIElement) -> pid_t? = { window in
            var pid: pid_t = 0
            return AXUIElementGetPid(window, &pid) == .success ? pid : nil
        }
    ) -> Document? {
        let mapping = pointer.window
        guard let window = pointer.nativeWindow, mapping.id != 0,
            mapping.pid == pointer.application.processIdentifier, ownerPID(window) == mapping.pid,
            subrole(window) == kAXStandardWindowSubrole, nativeID(window) == mapping.id
        else { return nil }
        return Document(id: mapping.id, element: window)
    }

    private static func buttonDocument(_ element: AXUIElement, in suppliedWindow: AXUIElement?) -> Document? {
        guard AXAccess.read(element, kAXRoleAttribute).value as? String == kAXButtonRole,
            let document = AXAccess.element(element, kAXWindowAttribute),
            suppliedWindow.map({ CFEqual(document, $0) }) != false, let id = BackgroundEvents.nativeWindowID(document)
        else { return nil }
        return Document(id: id, element: document)
    }

    static func contextualDocument(
        _ element: AXUIElement, in window: AXUIElement,
        subrole: (AXUIElement) -> String? = { AXAccess.read($0, kAXSubroleAttribute).value as? String },
        parentWindow: (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXWindowAttribute) },
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> Document? {
        guard subrole(window) == kAXStandardWindowSubrole,
            let owner = parentWindow(element), CFEqual(owner, window), let id = nativeID(window)
        else { return nil }
        return Document(id: id, element: window)
    }

    static func restorationOrder(
        for proof: NativePresentedMenu.Proof, owner: NativeProcessIdentity, document: Document?,
        original: [Window], rows: [[String: Any]], exactOriginal: Bool = false,
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> (presenter: CGWindowID, expected: [Window])? {
        guard proof.process == owner, rows.contains(where: { NativePresentedMenu.isPopup($0, of: owner.pid)
            && ($0[kCGWindowNumber as String] as? CGWindowID) == proof.popup }),
            let presenter = nativeID(proof.document), document?.owns(proof.document, nativeID: { _ in presenter }) != false,
            let expected = NativeUserWindowOrder.expectedOrder(original: original, current: NativeUserWindowOrder.windows(rows),
                                                               owner: owner.pid, opener: presenter, exactOriginal: exactOriginal)
        else { return nil }
        return (presenter, expected)
    }

    static func captureText(app: NSRunningApplication, window: AXUIElement, delivery: NativeKeyboardDelivery) -> Self? {
        guard let recipient = delivery.processRecipient, recipient.pid == app.processIdentifier,
            recipient.presenter == recipient.pid, recipient.remoteRoute == nil, recipient.remoteElement == nil,
            let id = recipient.window else { return nil }
        return capture(app: app, trigger: .text) {
            guard BackgroundEvents.nativeWindowID(window) == id else { return nil }
            return Document(id: id, element: window)
        }
    }

    private static func capture(app: NSRunningApplication, trigger: Trigger = .click, target: () -> Document?) -> Self? {
        let pid = app.processIdentifier
        let exactOrder = trigger.requiresExactOrder
        guard NativeForegroundResponsibility.current?.hasForegroundObligation != true,
            let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, front != pid,
            let rows = NativeUserWindowOrder.rows(),
            !rows.contains(where: { NativePresentedMenu.isPopup($0, of: pid) })
        else { return nil }
        let ordered = NativeUserWindowOrder.windows(rows)
        guard ordered.first?.pid == front else { return nil }
        let activity = NativeUserWindowOrder.inputCounts()
        guard let document = target(), ordered.contains(where: { $0.pid == pid && $0.id == document.id }),
            let order = NativeUserWindowOrder.capture(
                pid: pid, front: front, ordered: ordered, activity: activity, exactUserContext: exactOrder)
        else { return nil }
        return Self(trigger: trigger, document: document, order: order)
    }

    static func dispatch(
        receipt: NativeExecutionReceipt, checkPossibleAction: Bool,
        cleanup: @MainActor () async -> Void, body: @MainActor () async throws -> Void
    ) async throws {
        do {
            try await body()
        } catch {
            // AX can time out while the provider tracks a newly opened menu.
            // Only inspect the resulting menu and order; retain the action's error.
            if checkPossibleAction, receipt.dispatch == "unknown",
                (error as? DriverError)?.effect == .possible
            {
                await cleanup()
            }
            throw error
        }
        await cleanup()
    }

    @discardableResult
    func afterCompletedInput(
        _ receipt: NativeExecutionReceipt, operation: NativeOperation, observed: NativePresentedMenu.Proof? = nil
    ) async -> Bool {
        // A local AXShowMenu may return after the popup has been tracking for
        // some time. Consume the caller's observation of that action, without
        // another popup wait or an action replay.
        guard receipt.cleanup == "complete",
            trigger.acceptsObservation(observed != nil, dispatch: receipt.dispatch)
        else { return false }
        return await restoreMenuOrder(receipt, operation: operation, observed: observed, isActive: { true })
    }

    func duringPendingMenuOpen(
        _ receipt: NativeExecutionReceipt, operation: NativeOperation, observed: NativePresentedMenu.Proof,
        isPending: @escaping @MainActor () -> Bool
    ) async -> Bool {
        guard supportsPendingMenuOpen, operation.inputStarted, receipt.dispatch == "unknown",
            receipt.cleanup == "complete", isPending() else { return false }
        return await restoreMenuOrder(receipt, operation: operation, observed: observed, isActive: isPending)
    }

    private func restoreMenuOrder(
        _ receipt: NativeExecutionReceipt, operation: NativeOperation, observed: NativePresentedMenu.Proof?,
        isActive: @escaping @MainActor () -> Bool
    ) async -> Bool {
        func check() throws {
            try operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
            guard isActive() else { throw CancellationError() }
        }
        let fresh: NativePresentedMenu.Proof?
        let exactOrder = trigger.requiresExactOrder
        let requiredDocument = trigger == .text ? nil : document
        // With no actual promotion yet there is no order to restore. Avoid
        // polling after unrelated ordinary clicks and text entry.
        if !exactOrder && observed == nil {
            guard let rows = NativeUserWindowOrder.rows(), NativeUserWindowOrder.expectedOrder(
                original: order.original, current: NativeUserWindowOrder.windows(rows), owner: owner.pid,
                opener: requiredDocument?.id, exactOriginal: false) != nil else { return false }
        }
        let localDocument = exactOrder ? document.element : nil
        if let observed {
            fresh = observed
        } else {
            // AXShowMenu returns before Chromium's popup exists. The original
            // field's matching popup was first proved about 65 ms after return.
            let wait = exactOrder ? 0.100 : 0.045
            do {
                fresh = try await NativeMenuUnit.waitForEvidence(seconds: wait, state: owner.pid, sample: { pid in
                    try check()
                    guard let rows = NativeUserWindowOrder.rows(), NativeUserWindowOrder.expectedOrder(
                        original: order.original, current: NativeUserWindowOrder.windows(rows),
                        owner: pid, opener: requiredDocument?.id, exactOriginal: exactOrder) != nil,
                        let popup = NativePresentedMenu.current(pid: pid, localDocument: localDocument, rows: { rows })
                    else { return nil }
                    return popup
                }, pause: { try await Task.sleep(for: .seconds($0)) })
            } catch { return false }
        }
        guard let fresh, let rows = NativeUserWindowOrder.rows(),
            let restoration = Self.restorationOrder(for: fresh, owner: owner, document: requiredDocument,
                                                    original: order.original, rows: rows, exactOriginal: exactOrder),
            order.stillOwned(), (try? check()) != nil
        else { return false }
        let detail = switch trigger {
        case .click: "raise the focused user window above the clicked menu document"
        case .confirmedContextMenu, .addressedContextClick:
            "raise the focused user window above the context menu's document"
        case .text: "return user window above the typing-triggered menu document"
        }
        let samePopup: (([[String: Any]]) -> Bool)? = exactOrder ? { rows in
            isActive() && NativePresentedMenu.current(pid: owner.pid, localDocument: localDocument, rows: { rows }) == fresh
        } : nil
        let outcome = await order.restore(restoration.expected, deadline: operation.deadline, check: check, samePopup: samePopup,
            onCall: { receipt.recordPreparation(detail) })
        guard let outcome else { return false }
        if !outcome.confirmed { receipt.recordCleanupUnknown() }
        if exactOrder {
            NativeInputActivity.current?.recordForegroundRestoration(
                outcome.confirmed ? "restored" : "failed", originalPID: order.user.pid, targetPID: owner.pid,
                windowOrderOnly: true)
        }
        diagnose(["kind": "presented_menu_window_order", "popup": fresh.popup, "document": restoration.presenter,
                  "userWindow": order.focused.id.map { $0 as Any } ?? NSNull(),
                  "status": outcome.status.rawValue, "restored": outcome.confirmed])
        return true
    }
}
