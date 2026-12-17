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
    var permitsBackgroundRange: Bool { layoutText != nil || unicodeClient == .localEditingHost }
    var requiresForegroundTextClient: Bool { unicodeClient == .foreground }
    var layoutRefusal: String?
    var permitsQualifiedLocalInsertion: Bool { qualifiedLocalEditor != nil }
    var processTextUnavailable: Bool { interpreter.kind == .localWeb && !permitsQualifiedLocalInsertion }
    var unavailable: Bool { interpreter.kind == .observedWebOwnershipUnknown }

    static func isElectronEditingHost(_ editor: AXUIElement, _ area: AXUIElement, _ pid: pid_t) -> Bool {
        isChromiumEditingHost(editor, area, pid, allowPlainEditor: false)
    }

    static func distinctChromiumNodes(_ editor: AXUIElement, _ area: AXUIElement) -> Bool {
        guard let fieldID = NativeProviderTextValueEvidence.nodeID(AXAccess.read(editor, "ChromeAXNodeId").value as? String),
            let areaID = NativeProviderTextValueEvidence.nodeID(AXAccess.read(area, "ChromeAXNodeId").value as? String)
        else { return false }
        return fieldID != areaID
    }

    static func plainRendererField(_ field: NativeKeyboardTextEntry?, protected: @autoclosure () -> Bool) -> Bool {
        guard let field, field.isPlainTextControl, field.subrole == nil else { return false }
        return !protected()
    }

    static func supportsChromiumHost(
        allowPlainEditor: Bool, field: @autoclosure () -> NativeKeyboardTextEntry?,
        protected: @autoclosure () -> Bool, electron: @autoclosure () -> Bool
    ) -> Bool {
        // A command still requires its mapped host. Plain text input gets
        // a separate ownership check at the addressed renderer below.
        if allowPlainEditor, plainRendererField(field(), protected: protected()) { return true }
        return electron()
    }

    static func isChromiumEditingHost(
        _ editor: AXUIElement, _ area: AXUIElement, _ pid: pid_t, allowPlainEditor: Bool
    ) -> Bool {
        guard distinctChromiumNodes(editor, area), BackgroundEvents.accessibilityProcessID(editor) == pid,
            BackgroundEvents.accessibilityProcessID(area) == pid,
            let process = NativeProcessIdentity.read(pid),
            supportsChromiumHost(
                allowPlainEditor: allowPlainEditor, field: NativeKeyboardTextEntry.read(editor),
                protected: AXAccess.read(editor, "AXProtectedContent").value as? Bool == true,
                electron: NativeMappedInputProvider.electron.isLoaded(in: process))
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
                        return ([], true)
                    }
                }
                let children = AXAccess.read(parent, kAXChildrenAttribute).value
                try RequestDiagnostics.checkCancellation()
                return AXAccess.typedElements(children)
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

    func promptDrain(typingText: Bool, borrowingWindow: Bool) -> Bool {
        guard let recipient = processRecipient else { return false }
        // Only the actual text pairs use a qualified local layout plan.
        // A preceding Select All can carry the same recipient. Keep its
        // normal timing and preserve the minimum interval in either case.
        return borrowingWindow || typingText && recipient.layoutText != nil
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

    func post(_ event: CGEvent, checking check: () throws -> Void) rethrows {
        switch self {
        case .process(let recipient):
            BackgroundEvents.addressKey(event, to: recipient)
            try submitKey(event, checking: check) { event.postToPid(recipient.pid) }
        case .desktop:
            try submitKey(event, checking: check) { event.post(tap: .cghidEventTap) }
        }
    }

    func submitKey(_ event: CGEvent, checking check: () throws -> Void, post: () -> Void) rethrows {
        let activity: NativeInputActivity.Effect?
        switch self {
        case .process(let recipient):
            activity = NativeInputActivity.begin(
                device: .keyboard, transport: .process, mechanism: "CGEvent.postToPid", pid: recipient.pid,
                window: recipient.window, event: event, presenterPID: recipient.presenter)
        case .desktop:
            activity = NativeInputActivity.begin(
                device: .keyboard, transport: .globalHID, mechanism: "CGEvent.post.cghidEventTap", event: event)
        }
        // Activity sampling may call into the OS. Run the route's own
        // final check afterwards, right before posting the down.
        do { try check() } catch {
            activity?.returned(nativeInvoked: false)
            throw error
        }
        post()
        activity?.returned()
    }

    /// Release remains the captured process or session; no current-PID retarget.
    func canRelease(expectedProcess: NativeProcessIdentity?) -> Bool {
        switch self {
        case .process(let recipient): return NativeProcessIdentity.read(recipient.pid) == expectedProcess
        case .desktop: return true
        }
    }
}

/// Layout input can open a completion popup and let a later literal key
/// accept its selection. A local editor with its own text client can accept
/// a literal in one paired Unicode input, including the commit character.
@MainActor struct NativeCompletionText {
    struct Unavailable: Error {}
    let events: Input.AtomicTextEvents
    let delivery: NativeKeyboardDelivery

    static func prepare(
        _ text: String, editor: AXUIElement, delivery: NativeKeyboardDelivery,
        host: @MainActor (AXUIElement, AXUIElement, pid_t) -> Bool = {
            guard let field = NativeKeyboardTextEntry.read($0), field.role == kAXTextAreaRole,
                field.subrole == nil, AXAccess.read($0, "AXProtectedContent").value as? Bool != true,
                let mode = AXAccess.read($0, "AXAutocompleteValue").value as? String,
                mode == "list" || mode == "both" else { return false }
            return NativeKeyboardDeliveryProposal.isElectronEditingHost($0, $1, $2)
        },
        ready: @escaping @MainActor (AXUIElement, AXUIElement, pid_t) throws -> Bool = {
            let root = AXUIElementCreateApplication($2)
            return try NativeChromiumRangeReplacement.ownsFocusedSelection(element: $0, window: $1, root: root)
                && AXAccess.read($0, kAXFocusedAttribute).value as? Bool == true
                && AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == true
        },
        encode: @MainActor (String) throws -> Input.AtomicTextEvents? = {
            try Input.prepareAtomicText($0, foreground: false)
        }
    ) throws -> NativeCompletionText? {
        // The 20-unit split used for fields that advance between fragments
        // reintroduces the completion race here. Bound this optimization to
        // the tested payload size. The existing layout route remains available.
        guard (2...4_096).contains(text.utf8.count), text.utf8.allSatisfy({ (32...126).contains($0) }),
            case .process(var recipient) = delivery, recipient.layoutText != nil,
            recipient.pid == recipient.presenter, recipient.remoteElement == nil, recipient.remoteRoute == nil,
            !recipient.requiresForegroundTextClient, recipient.presentedMenu == nil,
            let local = recipient.expectedLocalFocus, let area = local.webArea, local.relation == nil,
            CFEqual(local.element, editor),
            host(editor, area, recipient.pid), try ready(editor, local.window, recipient.pid)
        else { return nil }
        let events: Input.AtomicTextEvents
        do {
            guard let encoded = try encode(text) else { return nil }
            events = encoded
        } catch let error as DriverError where error.code == .executionFailed && error.effect == nil {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
        let previous = recipient.editingHostReady, pid = recipient.pid
        recipient.layoutText = nil
        recipient.editingHostReady = {
            guard try previous?() != false else { return false }
            guard try ready(editor, local.window, pid) else { throw Unavailable() }
            return true
        }
        return Self(events: events, delivery: .process(recipient))
    }
}
