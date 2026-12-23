// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A tracking menu can own the next key while AX still reports the opener as the
/// document's focused element. Its AX window number can also be the document's.
@MainActor enum NativePresentedMenuKey {
    enum Destination: Equatable {
        case popup(NativePresentedMenu.Proof), conflictingTarget(NativePresentedMenu.Proof), ordinary
    }

    static func destination(
        for kind: NativeKeyboardIntent.Kind, key: String?, in lookup: @autoclosure () -> NativePresentedMenu.Proof?,
        window: AXUIElement, element: AXUIElement?, documentCommand: Bool,
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> Destination {
        // Menu type-ahead also consumes Unicode keystrokes sent to another
        // editor. Native Edit/Paste and AX text replacement have other receivers.
        guard kind == .key || kind == .insert, let menu = lookup() else { return .ordinary }
        if kind == .key, documentCommand, CFEqual(menu.document, window), accepts(key) { return .popup(menu) }
        if conflicts(menu, window: window, element: element, nativeID: nativeID) { return .conflictingTarget(menu) }
        return .ordinary
    }

    static func accepts(_ key: String?) -> Bool {
        guard let key else { return false }
        if ["Escape", "Up", "Down", "Return", "space"].contains(key) { return true }
        // A bare title-search key navigates the open menu. Shortcuts retain
        // their existing command routes and layout validation stays in Input.
        guard key.count == 1, let character = key.first, character.isASCII else { return false }
        return character.isLowercase || character.isNumber
    }

    static func otherWindow(
        _ proof: NativePresentedMenu.Proof, than window: AXUIElement,
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> Bool {
        guard !CFEqual(proof.document, window), let owner = nativeID(proof.document), let requested = nativeID(window)
        else { return false }
        return owner != requested
    }

    static func conflicts(
        _ proof: NativePresentedMenu.Proof, window: AXUIElement, element: AXUIElement?,
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID,
        parent: @MainActor (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXParentAttribute) }
    ) -> Bool {
        if !CFEqual(proof.document, window) { return otherWindow(proof, than: window, nativeID: nativeID) }
        // A window command follows its presented surface. For an explicitly
        // addressed control, prove that its path to the document bypasses the menu.
        guard let element, !CFEqual(element, window) else { return false }
        var current: AXUIElement? = element, seen = Set<AXUIElement>()
        while let node = current, seen.count < 48, seen.insert(node).inserted {
            if CFEqual(node, proof.menu) { return false }
            if CFEqual(node, window) { return true }
            current = parent(node)
        }
        return false
    }

    static func blockingMenu(
        current: NativePresentedMenu.Proof?, earlier: NativePresentedMenu.Proof?, window: AXUIElement,
        element: AXUIElement? = nil, process: NativeProcessIdentity,
        visible: () -> Set<CGWindowID>? = { WindowServerInfo.onScreenWindows() },
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> NativePresentedMenu.Proof? {
        if let current {
            guard current.process == process, conflicts(current, window: window, element: element, nativeID: nativeID)
            else { return nil }
            return current
        }
        // AX hit testing may become unavailable while the exact popup is still
        // onscreen. Only the original process and that same window's outstanding
        // tracking session can carry this evidence across receiver preparation.
        guard let earlier, earlier.process == process, conflicts(earlier, window: window, element: element, nativeID: nativeID) else {
            return nil
        }
        return visible()?.contains(earlier.popup) == false ? nil : earlier
    }

    /// Called before each unposted scalar. A request retains the popup already
    /// considered during preparation across the entire insertion.
    static func validateTextReceiver(
        earlier: inout NativePresentedMenu.Proof?, editor: @MainActor () async throws -> Void,
        blocking: @MainActor (NativePresentedMenu.Proof?) -> NativePresentedMenu.Proof?,
        wait: @MainActor (NativePresentedMenu.Proof) async throws -> Void,
        continuation: (@MainActor (NativePresentedMenu.Proof) throws -> (@MainActor () async throws -> Void)?)? = nil
    ) async throws {
        var editorFailure: Error?
        do {
            try await editor()
        } catch let failure as any ClassifiedFailure
            where earlier == nil && continuation != nil && [.staleTarget, .inputUnavailable].contains(failure.code)
        {
            // The live sibling menu can move focus before this check. Only
            // the original caret proof can recover that temporary failure.
            editorFailure = failure
        }
        guard let menu = blocking(earlier) else {
            if let editorFailure { throw editorFailure }
            return
        }
        if earlier == nil {
            let resume = try continuation?(menu)
            if let editorFailure, resume == nil { throw editorFailure }
            earlier = menu
            try await wait(menu)
            if blocking(earlier) == nil {
                try await resume?()
                try await editor()
                if blocking(earlier) == nil { return }
            }
        }
        throw NativeRouteUnavailable(description: "a native menu is receiving keys addressed to another target")
    }

    /// The tracking loop can consume process-directed keys even after a sibling
    /// became key. Allow the loop to end without acting on the other document.
    static func allowTrackingToEnd(_ observed: NativePresentedMenu.Proof, for window: AXUIElement) async throws {
        let kind = CFEqual(observed.document, window) ? "keyboard_element_menu_wait" : "keyboard_sibling_menu_wait"
        diagnose(["kind": kind, "presenterPID": observed.process.pid, "popup": observed.popup])
        _ = try await NativeMenuUnit.waitForEvidence(seconds: 0.35, state: observed.popup, sample: { popup in
            try RequestDiagnostics.checkCancellation()
            return WindowServerInfo.onScreenWindows()?.contains(popup) == false ? true : nil
        }, pause: { try await Task.sleep(for: .seconds($0)) })
    }

    static func route(_ context: NativeRouteContext, proof: NativePresentedMenu.Proof) throws -> SelectedNativeRoute {
        let command = context.command
        let request = try NativeKeyboardIntent(
            unit: command.kind, kind: context.operation.intent, parameters: context.operation.request.parameters,
            foreground: command.foreground)
        let contract = context.resolved.contract
        guard command.kind == "key_sequence", request.kind == .key, let key = request.key, accepts(key),
            contract.node == nil, contract.within.isEmpty, contract.actuator == nil, contract.receiver == nil,
            !(command.target["capture"] is String)
        else { throw DriverError("key does not match the selected native menu", code: .invalidRequest) }
        let unit = try context.access.units.keyboardUnit(.live(command.target), actuator: nil, receiver: nil)
        guard unit.windowCommandScope, unit.element == nil, unit.application.processIdentifier == proof.process.pid,
            CFEqual(unit.window, proof.document)
        else { throw DriverError("the document owning the selected menu changed", code: .staleTarget) }
        return .dispatch {
            let pid = proof.process.pid
            let recipient = NativeKeyboardRecipient(
                pid: pid, window: proof.popup, remoteElement: nil, presenter: pid, process: nil,
                axWindow: nil, remoteRoute: nil, endpoint: nil, endpointProcess: nil, presentedMenu: proof)
            try await Input.preparedKey(
                key, delivery: .process(recipient), validate: { try context.boundary.checkConditions() },
                onDispatch: context.boundary.markDispatchCheckingReceiver, onPosted: context.receipt.recordAccepted,
                onCleanupUnknown: context.receipt.recordCleanupUnknown)
            context.receipt.detail = "Key dispatched to the document's presented native menu."
            return false
        }
    }
}
