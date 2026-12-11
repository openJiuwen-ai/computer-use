// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import Carbon

/// A call-local proposal. It is not an input permission or a text-client proof.
@MainActor struct NativeKeyboardDeliveryProposal {
    enum UnicodeClient { case foreground, localEditingHost }
    let interpreter: NativeKeyboardInterpreterEvidence.Observation<AXUIElement>
    var qualifiedLocalEditor: AXUIElement?
    var layoutText: Input.LayoutText?
    var unicodeClient: UnicodeClient?
    var requiresForegroundTextClient: Bool { unicodeClient == .foreground }
    var layoutRefusal: String?
    var permitsQualifiedLocalInsertion: Bool { qualifiedLocalEditor != nil }
    var processTextUnavailable: Bool { interpreter.kind == .localWeb && !permitsQualifiedLocalInsertion }
    var unavailable: Bool { interpreter.kind == .observedWebOwnershipUnknown }

    static func isElectronEditingHost(_ editor: AXUIElement, _ area: AXUIElement, _ pid: pid_t) -> Bool {
        guard let fieldID = NativeProviderTextValueEvidence.nodeID(AXAccess.read(editor, "ChromeAXNodeId").value as? String),
            let areaID = NativeProviderTextValueEvidence.nodeID(AXAccess.read(area, "ChromeAXNodeId").value as? String),
            fieldID != areaID, BackgroundEvents.accessibilityProcessID(editor) == pid,
            BackgroundEvents.accessibilityProcessID(area) == pid,
            let process = NativeProcessIdentity.read(pid), NativeMappedInputProvider.electron.isLoaded(in: process)
        else { return false }
        return NativeChromiumRangeReplacement.ownsEditor(editor)
    }

    var refusalReason: String? {
        if let layoutRefusal { return layoutRefusal }
        if processTextUnavailable { return "Scoped Unicode typing is unavailable for the selected local Web receiver." }
        if unavailable { return "Scoped Unicode typing could not verify the selected Web receiver's text interpreter." }
        return nil
    }

    static func localScopeFacts(
        editor: AXUIElement, area: AXUIElement, window: AXUIElement, canRevalidateMembership: Bool = false
    ) throws -> NativeKeyboardInterpreterEvidence.LocalScopeFacts? {
        func identity(_ node: AXUIElement, permitsMissingWindow: Bool = false) throws
            -> NativeKeyboardInterpreterEvidence.DirectWindowFacts?
        {
            try RequestDiagnostics.checkCancellation()
            var owner: pid_t = 0
            guard AXUIElementGetPid(node, &owner) == .success,
                let actual = BackgroundEvents.accessibilityProcessID(node)
            else { return nil }
            let (id, status) = BackgroundEvents.readNativeWindowID(node)
            if status == 0, id != 0 { return .init(id: id, publicPID: owner, actualPID: actual) }
            // In Chromium the direct lookup shares the missing WebArea parent edge.
            guard permitsMissingWindow, status == AXError.illegalArgument.rawValue, id == 0 else { return nil }
            return .init(id: nil, publicPID: owner, actualPID: actual)
        }
        func linksAgree(_ node: AXUIElement, requireBoth: Bool) throws -> Bool {
            for name in [kAXWindowAttribute, kAXTopLevelUIElementAttribute] {
                try RequestDiagnostics.checkCancellation()
                switch AXAccess.read(node, name) {
                case .unsupported, .unavailable(.noValue):
                    if requireBoth { return false }
                case .value(let raw):
                    guard CFGetTypeID(raw) == AXUIElementGetTypeID(),
                        CFEqual(unsafeDowncast(raw, to: AXUIElement.self), window)
                    else { return false }
                default: return false
                }
            }
            return true
        }
        guard let role = AXAccess.read(window, kAXRoleAttribute).value as? String,
            [kAXWindowRole, kAXSheetRole].contains(role),
            let original = try identity(window), let originalID = original.id,
            let editorIdentity = try identity(editor, permitsMissingWindow: canRevalidateMembership),
            let areaIdentity = try identity(area, permitsMissingWindow: canRevalidateMembership)
        else { return nil }
        let needsForwardMembership = editorIdentity.id == nil || areaIdentity.id == nil
        let linksMatch = try linksAgree(editor, requireBoth: needsForwardMembership)
            && linksAgree(area, requireBoth: needsForwardMembership)
        var provedForwardMembership = false
        if needsForwardMembership, linksMatch,
            [editorIdentity, areaIdentity].allSatisfy({ identity in
                (identity.id == nil || identity.id == originalID) && identity.publicPID == original.publicPID
                    && identity.actualPID == original.actualPID
            })
        {
            provedForwardMembership = try revalidateEditorMembership(editor, area: area, window: window)
        }
        return .init(original: original, editor: editorIdentity, area: areaIdentity,
                     linksAgree: linksMatch, provedForwardMembership: provedForwardMembership)
    }

    private static func revalidateEditorMembership(
        _ editor: AXUIElement, area: AXUIElement, window: AXUIElement
    ) throws -> Bool {
        // Focusing a window can replace an intermediate Chromium container.
        // Recheck the same window, WebArea, and field using current child edges.
        return try NativeContainment.check(
            leaf: editor, within: [window, area], same: { CFEqual($0, $1) }, parent: { _ in nil },
            children: { parent in
                guard RequestDiagnostics.deadline.map({ ProcessInfo.processInfo.systemUptime < $0 }) ?? true else {
                    return nil
                }
                if !CFEqual(parent, window), !CFEqual(parent, area) {
                    guard let role = AXAccess.read(parent, kAXRoleAttribute).value as? String else { return nil }
                    if [kAXApplicationRole, kAXWindowRole, kAXSheetRole, "AXPopover", "AXWebArea"].contains(role) {
                        return []
                    }
                }
                let children = AXAccess.read(parent, kAXChildrenAttribute).value as? [AXUIElement]
                try RequestDiagnostics.checkCancellation()
                return children
            }, check: RequestDiagnostics.checkCancellation) == .confirmed
    }

    static func read(
        element: AXUIElement?, window: AXUIElement, pid: pid_t,
        policy: NativeKeyboardInterpreterEvidence.Policy = .existing
    ) throws -> Self {
        func owner(_ object: AXUIElement) -> pid_t? {
            var value: pid_t = 0
            return AXUIElementGetPid(object, &value) == .success ? value : nil
        }
        var observation = try NativeKeyboardInterpreterEvidence.classify(
            editor: element, window: window, presenter: pid, same: { CFEqual($0, $1) },
            role: { AXAccess.read($0, kAXRoleAttribute).value as? String }, owner: owner,
            actualPID: BackgroundEvents.accessibilityProcessID,
            parent: { object in
                switch AXAccess.read(object, kAXParentAttribute) {
                case .value(let value) where CFGetTypeID(value) == AXUIElementGetTypeID():
                    return .value(unsafeDowncast(value, to: AXUIElement.self))
                case .unsupported: return .queryUnavailable(.unsupported)
                case .unavailable(.noValue): return .queryUnavailable(.noValue)
                case .unavailable(.cannotComplete): return .queryUnavailable(.cannotComplete)
                default: return .unavailable
                }
            }, check: RequestDiagnostics.checkCancellation)
        if policy != .localWebNoProcess, let partial = observation.remoteContinuation {
            // Reuse the existing explicit membership algorithm on both original
            // objects. Only this typed remote/query-unavailable edge pays for it.
            try RequestDiagnostics.checkCancellation()
            let editorWindow = WindowGeometry.owningWindow(partial.editor, pid: pid, in: window)
            try RequestDiagnostics.checkCancellation()
            let areaWindow = WindowGeometry.owningWindow(partial.area, pid: pid, in: window)
            func scope(_ result: AXUIElement?) -> NativeKeyboardInterpreterEvidence.ContinuationScope {
                guard let result else { return .unavailable }
                return CFEqual(result, window) ? .original : .other
            }
            observation = NativeKeyboardInterpreterEvidence.supplementRemote(
                observation, policy: policy,
                facts: .init(
                    editorScope: scope(editorWindow), areaScope: scope(areaWindow),
                    editorPublicPID: owner(partial.editor), areaPublicPID: owner(partial.area),
                    editorActualPID: BackgroundEvents.accessibilityProcessID(partial.editor),
                    areaActualPID: BackgroundEvents.accessibilityProcessID(partial.area)))
            try RequestDiagnostics.checkCancellation()
        }
        return .init(interpreter: observation)
    }
}

/// Object input retains an addressed process recipient. Explicit Computer
/// input posts directly to the session without an object or focus contract.
@MainActor enum NativeKeyboardDelivery {
    case process(BackgroundEvents.KeyboardRecipient)
    case desktop

    var processRecipient: BackgroundEvents.KeyboardRecipient? {
        if case .process(let value) = self { return value }
        return nil
    }
    var isGlobal: Bool {
        if case .desktop = self { return true }
        return false
    }

    func followingLocalReceiver(_ current: NativeKeyboardRecipient.DispatchFocus, allowsAutocomplete: Bool = false)
        -> Self
    {
        guard case .process(var recipient) = self, recipient.localKeyboardWindow != nil,
            recipient.expectedLocalFocus == nil || allowsAutocomplete else { return self }
        recipient.dispatchFocus = current
        return .process(recipient)
    }

    func requireAdmission() throws {
        switch self {
        case .process: try BackgroundEvents.requireKeyboardRoute()
        case .desktop: try Input.requireDesktopInput()
        }
    }

    func post(_ event: CGEvent) {
        switch self {
        case .process(let recipient): BackgroundEvents.postKey(event, to: recipient)
        case .desktop:
            let activity = NativeInputActivity.begin(
                device: .keyboard, transport: .globalHID, mechanism: "CGEvent.post.cghidEventTap", event: event)
            event.post(tap: .cghidEventTap)
            activity?.returned()
        }
    }

    /// Release remains the captured process or session; no current-PID retarget.
    func canRelease(expectedProcess: NativeProcessIdentity?) -> Bool {
        switch self {
        case .process(let recipient): return NativeProcessIdentity.read(recipient.pid) == expectedProcess
        case .desktop: return true
        }
    }
}
