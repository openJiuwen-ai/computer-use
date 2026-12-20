// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Retain the scope of one completed WebKit focus preparation only within
/// its text operation. No application-wide keyboard receipt is installed.
@MainActor struct NativePreparedWebEditor {
    let editor: AXUIElement
    let window: AXUIElement
    let provider: NativeProcessIdentity

    static func commandWindow(
        kind: NativeKeyboardIntent.Kind, replacement: NativeReplacementUnit.Selection?,
        local: CGWindowID?, web: CGWindowID?
    ) -> CGWindowID? {
        if let local { return local }
        return kind == .replace && replacement == .selectAll ? web : nil
    }

    /// A live active presenter and the same focused window leave no window
    /// preparation to perform. The actual receiver and delivery are still
    /// checked separately on each down, including when AX focus is absent.
    func confirmsWindow(
        for currentEditor: AXUIElement, in currentWindow: AXUIElement, focusedWindow: AXUIElement?,
        active: Bool?, awaitingTitle: Bool, currentProvider: @autoclosure () -> NativeProcessIdentity?
    ) -> Bool {
        active == true && !awaitingTitle && CFEqual(editor, currentEditor) && CFEqual(window, currentWindow)
            && focusedWindow.map { CFEqual(window, $0) } == true && currentProvider() == provider
    }
}

/// One fixed scope and one typed keyboard delivery. This unit follows only
/// proved native text continuations within that scope.
/// Python selects preparation; every dispatch samples the receiver again.
@MainActor struct NativeKeyboardUnit {
    let application: NSRunningApplication
    let window: AXUIElement
    let element: AXUIElement?
    var receiverRelation: NativeReceiverRelation? = nil
    var cellEditorState: NativeCellEditorState? = nil
    var cellEditor: NativeCellEditorHandoff? = nil
    /// Original App/Window scope, independent of a current-forward actuator.
    var windowCommandScope = false
    /// A window projection is useful only when this unit's full scope
    /// resolved without a known coverage gap.
    var boundaryCoverageComplete = false
    /// Only the qualified dispatch copy compares this immutable original ID.
    var dispatchExpectedNativeID: CGWindowID? = nil
    var keyboardInsertion: NativeKeyboardTextEntry? = nil
    var windowRead: (scope: String, updates: NativeChromiumWindowRead)?
    var coldCommand: NativeChromiumColdCommand?
    var preparedPasteEditor: AXUIElement? = nil
    var preparedWebEditor: NativePreparedWebEditor? = nil
    var preparePasteVisibility: (
        @MainActor ((PasteVisibilityLease) -> Void) async throws -> PasteVisibilityLease?
    )? = nil
    var geckoInsertion: NativeGeckoTextProvider.Proof? = nil
    var insertionSelection: NativeTextSelection? = nil
    var originalAddressedElement = false

    static func prepareScopedPasteboard(
        on pasteboard: NSPasteboard = .general, prepareReceiver: () async throws -> Void
    ) async throws -> PasteboardTransaction {
        try await prepareReceiver()
        try RequestDiagnostics.checkCancellation()
        // Only a snapshot taken after async receiver preparation belongs to
        // this ownership attempt. Install still rechecks its exact contents.
        return try PasteboardTransaction(pasteboard)
    }

    static func finishScopedPasteboard(
        _ transaction: PasteboardTransaction?, handoff: PasteboardTransaction.Handoff,
        observeEdit: (() -> Bool)? = nil, report: (PasteboardTransaction.RestoreResult, Bool, Bool) -> Void
    ) async {
        let restored = await transaction?.finish(handoff, observeEdit: observeEdit)
        // An interrupted release does not erase an edit seen during V.
        // The command's partial status still belongs to the caller.
        report(restored ?? .notUsed, transaction?.editObserved == true, handoff.mainKeyPosted)
    }

    typealias State = NativeReceiverSnapshot
    enum ReadinessUse { case admission, receiver }

    private var background: BackgroundTarget { BackgroundTarget(application) }

    private func checkEnabled() throws {
        if let element, AXAccess.read(element, kAXEnabledAttribute).value as? Bool == false {
            throw DriverError("the selected keyboard target is disabled", code: .inputUnavailable)
        }
    }

    func sample(includeAncestors: Bool = false) throws -> State {
        let context = try NativeReceiverSnapshot.read(
            application: application, window: window, receiverRelation: receiverRelation,
            includeAncestors: includeAncestors)
        let ownedEditor =
            try cellEditor.map { proof in
                try proof.association(context).map { owned in element.map { CFEqual($0, owned.editor) } == true }
                    == true
            } ?? true
        lazy var active = context.foreground ? true
            : AXAccess.read(AXUIElementCreateApplication(application.processIdentifier), kAXFrontmostAttribute).value as? Bool
        var localReceiverWindowID: CGWindowID?
        var preparedWebWindowID: CGWindowID?
        let deliveryReady = try NativeReadiness.probeRoute(check: RequestDiagnostics.checkCancellation) {
            let mapping = try NativeWindowUnit(application: application, window: context.window ?? window).mapping()
            if let expected = dispatchExpectedNativeID, mapping.id != expected {
                throw DriverError("original keyboard native window changed", code: .staleTarget)
            }
            let keyboardWindow = context.window ?? window
            let focusedWindow = context.focusedWindowRead?.value.flatMap { value -> AXUIElement? in
                guard CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
                return unsafeDowncast(value, to: AXUIElement.self)
            }
            let confirmed = NativeKeyboardReceiverReadiness.confirmedLocal(.init(
                windowRoute: context.windowRoute, scopeRoute: context.scopeRoute,
                concreteFocus: context.focus.map { !CFEqual($0, keyboardWindow) } == true,
                focusedWindowMatches: focusedWindow.map { CFEqual($0, keyboardWindow) } == true,
                focusOwnerMatches: context.rawFocusOwner.map { CFEqual($0, keyboardWindow) } == true,
                locallyFocused: context.rawLocalFocus,
                actualPID: context.focus.flatMap(BackgroundEvents.accessibilityProcessID),
                presenterPID: application.processIdentifier, nativeWindowKnown: mapping.id != 0))
            if confirmed { localReceiverWindowID = mapping.id }
            if confirmed || BackgroundEvents.keyboardPreparationIsCurrent(background, window: mapping) { return true }
            guard let preparedWebEditor, originalAddressedElement, receiverRelation == nil, cellEditor == nil,
                let element, context.windowRoute == "yes", context.scopeRoute == "yes", mapping.id != 0,
                CFEqual(window, keyboardWindow)
            else { return false }
            let confirmedWebWindow = preparedWebEditor.confirmsWindow(
                for: element, in: keyboardWindow, focusedWindow: focusedWindow, active: active,
                awaitingTitle: SyntheticFocusCoordinator.shared.isAwaitingTitleActivation(background, window: mapping.id),
                currentProvider: BackgroundEvents.accessibilityProcessID(element).flatMap(NativeProcessIdentity.read))
            if confirmedWebWindow { preparedWebWindowID = mapping.id }
            return confirmedWebWindow
        }
        return State(
            windowRoute: context.windowRoute == "yes" && !deliveryReady ? "no" : context.windowRoute,
            // Incomplete current association grants no Element receiver. Keep
            // window preparation available; only a later fresh proof can admit
            // focus on this editor or requested input after that preparation.
            focus: ownedEditor ? context.focus : nil, ancestors: ownedEditor ? context.ancestors : [],
            foreground: context.foreground, relatedEditor: ownedEditor ? context.relatedEditor : nil,
            window: context.window, surface: context.surface, scopeRoute: context.scopeRoute,
            windowRouteBeforeDelivery: context.windowRoute,
            reportedFocus: context.reportedFocus, focusReportAbsent: ownedEditor && context.focusReportAbsent,
            focusedWindowRead: context.focusedWindowRead, focusedWindowStatus: context.focusedWindowStatus,
            rawFocus: context.rawFocus, rawFocusOwner: context.rawFocusOwner, rawLocalFocus: context.rawLocalFocus,
            localReceiverWindowID: localReceiverWindowID,
            localApplicationActive: active, preparedWebWindowID: preparedWebWindowID)
    }

    /// An inactive document can interpret Option-arrow as viewport movement
    /// even when its local responder is correct. A window-only notification
    /// can leave the page commands disabled. Refresh the receiver after the
    /// process notice, before selecting a delivery or recording any key.
    static func documentNavigationState(
        key: String?, windowScope: Bool, sample: () throws -> State,
        subrole: (AXUIElement) -> String? = { AXAccess.read($0, kAXSubroleAttribute).value as? String },
        prepare: (CGWindowID) async throws -> Bool
    ) async throws -> State {
        let state = try sample()
        guard windowScope, key == "alt+Down" || key == "alt+Up",
              !state.foreground, state.localApplicationActive == false,
              let window = state.localReceiverWindowID, let focus = state.rawFocus,
              state.focus.map({ CFEqual($0, focus) }) == true,
              subrole(focus) == "AXSharedDocumentContainer",
              try await prepare(window) else { return state }
        return try sample()
    }

    func textProposal(
        kind: NativeKeyboardIntent.Kind, text: String?, state: State,
        textPolicy: NativeKeyboardInterpreterEvidence.Policy = .existing,
        localScope: (@MainActor (AXUIElement, AXUIElement, AXUIElement) throws
            -> NativeKeyboardInterpreterEvidence.LocalScopeFacts?)? = nil,
        textEditor: @MainActor (AXUIElement) -> Bool = { NativeKeyboardTextEntry.read($0)?.isPlainTextControl == true },
        layoutField: @MainActor (AXUIElement, String) -> AXRead<CFTypeRef> = AXAccess.read,
        backgroundEditingHost: @MainActor (AXUIElement, AXUIElement, pid_t, Bool) -> Bool =
            NativeKeyboardDeliveryProposal.isChromiumEditingHost,
        layoutPlan: @MainActor (String) -> Input.LayoutText? = { Input.LayoutText.plan($0) },
        read: @MainActor (AXUIElement?, AXUIElement, pid_t, NativeKeyboardInterpreterEvidence.Policy) throws
            -> NativeKeyboardDeliveryProposal = NativeKeyboardDeliveryProposal.read
    ) throws -> NativeKeyboardDeliveryProposal? {
        guard NativeKeyboardInterpreterEvidence.needsTextTransport(kind: kind.rawValue, text: text) else { return nil }
        let selectedWindow = state.window ?? window
        // Application focus can still belong to another document before preparation.
        // Its interpreter must not determine whether this window can receive text.
        let rawFocusIsSibling = state.rawFocusOwner.map { !CFEqual($0, selectedWindow) } == true
        let provisionalFocus = rawFocusIsSibling ? nil : state.rawFocus
        let editor =
            element.flatMap { CFEqual($0, window) ? nil : $0 } ?? state.relatedEditor ?? state.focus ?? provisionalFocus
        let observation = try read(editor, selectedWindow, application.processIdentifier, textPolicy)
        var evidence = observation.interpreter
        var provedTextEditor = false
        if kind == .insert, originalAddressedElement, receiverRelation == nil, cellEditor == nil, geckoInsertion == nil,
            let partial = evidence.localContinuation, let element, CFEqual(element, partial.editor),
            state.window.map({ CFEqual($0, window) }) == true,
            state.surface.map({ CFEqual($0, window) }) == true, state.scopeRoute == "yes",
            state.focus.map({ CFEqual($0, element) }) == true,
            state.rawFocus.map({ CFEqual($0, element) }) == true, state.rawLocalFocus != false,
            textEditor(element)
        {
            let scope: NativeKeyboardInterpreterEvidence.LocalScopeFacts?
            if let localScope {
                scope = try localScope(element, partial.area, window)
            } else {
                scope = try NativeKeyboardDeliveryProposal.localScopeFacts(
                    editor: element, area: partial.area, window: window,
                    canRevalidateMembership: partial.failedAtAreaWithNoValue)
            }
            if let scope {
                evidence = NativeKeyboardInterpreterEvidence.supplementLocal(evidence, facts: scope)
                provedTextEditor = evidence.kind == .localWeb
            }
        }
        let interpreter = NativeKeyboardInterpreterEvidence.applying(textPolicy, to: evidence)
        if geckoInsertion != nil && !matchesRetainedGeckoEditor(kind, window: selectedWindow, interpreter: interpreter) {
            return .init(interpreter: .init(kind: .observedWebOwnershipUnknown, area: interpreter.area))
        }
        func isFocusedEditingDocument(_ editor: AXUIElement) -> Bool {
            kind == .insert && state.scopeRoute == "yes" && interpreter.area.map { CFEqual($0, editor) } == true
                && state.focus.map { CFEqual($0, editor) } == true && state.rawFocus.map { CFEqual($0, editor) } == true
                && NativeKeyboardTextEntry.editingDocument(editor)
        }
        func acceptsFocusedLayoutKeys(_ editor: AXUIElement) -> Bool {
            guard kind == .insert, state.scopeRoute == "yes", !rawFocusIsSibling,
                let area = interpreter.area, !CFEqual(area, editor),
                state.focus.map({ CFEqual($0, editor) }) == true,
                state.rawFocus.map({ CFEqual($0, editor) }) != false
            else { return false }
            return NativeKeyboardTextEntry.acceptsFocusedLayoutKeys { layoutField(editor, $0) }
        }
        if interpreter.kind == .localWeb, interpreter.complete, let editor,
            let keyboardWindow = state.window, CFEqual(keyboardWindow, window), let text
        {
            let textHost = provedTextEditor || textEditor(editor) || isFocusedEditingDocument(editor)
            // Layout keys follow the focused receiver. Keep the stronger host
            // requirements for paths that use a text client or replace a range.
            if textHost || acceptsFocusedLayoutKeys(editor), let layout = layoutPlan(text) {
                return .init(interpreter: interpreter, qualifiedLocalEditor: editor, layoutText: layout)
            }
            guard textHost else { return .init(interpreter: interpreter) }
            // A live Gecko ChildView interprets the key through its own AppKit
            // input context. Its field's AXSelectedTextRange is the document's
            // current selection cropped to that editor. Dispatch checks the
            // pinned range before input and the local endpoint before each down.
            if geckoInsertion != nil, let selection = insertionSelection, selection.contiguous,
                selection.location != nil, selection.length != nil, state.localReceiverConfirmed,
                state.rawFocus.map({ CFEqual($0, editor) }) == true,
                state.focus.map({ CFEqual($0, editor) }) == true {
                return .init(interpreter: interpreter, qualifiedLocalEditor: editor)
            }
            // Replacement already has a separate selection contract. Its text phase can
            // use the same renderer client as insertion, only for the original editor.
            // Preparation can establish focus; delivery checks the live caret before every down.
            let addressedReplacement = kind == .replace && originalAddressedElement
                && element.map { CFEqual($0, editor) } == true
            if kind == .insert || addressedReplacement, !state.foreground, receiverRelation == nil, cellEditor == nil,
                let area = interpreter.area, backgroundEditingHost(editor, area, application.processIdentifier, true) {
                return .init(interpreter: interpreter, qualifiedLocalEditor: editor, unicodeClient: .localEditingHost)
            }
            // Other Unicode interpreters can route through the system's active
            // text input client. Bind those downs to the foreground recipient.
            guard state.foreground, state.scopeRoute == "yes",
                state.focus.map({ CFEqual($0, editor) }) == true else {
                return .init(interpreter: interpreter, layoutRefusal:
                    "The active layout cannot type the complete text into the addressed background editor.")
            }
            return .init(interpreter: interpreter, qualifiedLocalEditor: editor, unicodeClient: .foreground)
        }
        return .init(interpreter: interpreter)
    }

    private func matchesRetainedGeckoEditor(
        _ kind: NativeKeyboardIntent.Kind, window: AXUIElement,
        interpreter: NativeKeyboardInterpreterEvidence.Observation<AXUIElement>
    ) -> Bool {
        guard kind == .insert, originalAddressedElement, receiverRelation == nil, cellEditor == nil,
            keyboardInsertion?.isPlainTextControl == true, let element, let geckoInsertion,
            interpreter.kind == .localWeb, interpreter.complete, let document = interpreter.area
        else { return false }
        return geckoInsertion.pid == application.processIdentifier
            && CFEqual(geckoInsertion.element, element) && CFEqual(geckoInsertion.document, document)
            && CFEqual(geckoInsertion.window, window) && CFEqual(self.window, window)
    }

    static func needsGeckoInsertion(selection: NativeTextSelection?, retained: NativeTextSelection?) -> Bool {
        if let retained, retained != selection { return true }
        // A qualified provider's SelectedText can handle a proved empty
        // buffer or a collapsed selection at the very start. Every other
        // position belongs to the original text receiver's keyboard path.
        guard let selection else { return true }
        return !selection.contiguous || selection.location != 0 || selection.length != 0
    }

    func textTransportSupport(
        kind: NativeKeyboardIntent.Kind, key: String? = nil, text: String?, state: State,
        textPolicy: NativeKeyboardInterpreterEvidence.Policy
    ) throws -> (supported: Bool, webRefusal: String?) {
        let proposal = try textProposal(kind: kind, text: text, state: state, textPolicy: textPolicy)
        if let proposal, proposal.unavailable || proposal.processTextUnavailable {
            return (false, proposal.refusalReason)
        }
        // Focus preparation can reveal a different editing capability or event
        // endpoint. Do not probe an unrelated current receiver before that work.
        if kind == .focus || state.receiver(element) != "yes" { return (true, nil) }
        let supported = try Self.keyboardTransportSupported(
            requireTransport: {
                try BackgroundEvents.requireKeyboardRoute()
                return try NativeWindowUnit(application: application, window: state.window ?? window).mapping()
            },
            resolveCurrentRecipient: { mapping in _ = try BackgroundEvents.keyboardRecipient(mapping) },
            needsForeground: { mapping in
                try commandNeedsForeground(kind: kind, key: key, state: state, knownMapping: mapping)
            })
        return (supported, nil)
    }

    static func keyboardTransportSupported<Scope>(
        requireTransport: () throws -> Scope, resolveCurrentRecipient: (Scope) throws -> Void,
        needsForeground: (Scope) throws -> Bool
    ) throws -> Bool {
        var scope: Scope?
        let available = try NativeReadiness.probeRoute(check: RequestDiagnostics.checkCancellation) {
            scope = try requireTransport()
            return true
        }
        guard available, let scope else { return false }
        if try NativeReadiness.probeRoute(check: RequestDiagnostics.checkCancellation, probe: {
            try resolveCurrentRecipient(scope)
            return true
        }) { return true }

        // The current endpoint is not populated yet. Only a separate proof
        // that this exact command requires foreground keeps its offer alive.
        return try NativeReadiness.probeRoute(check: RequestDiagnostics.checkCancellation) {
            try needsForeground(scope)
        }
    }

    /// Fresh positive mechanism evidence, not a record of an attempted input.
    private func commandNeedsForeground(
        kind: NativeKeyboardIntent.Kind, key: String?, state: State, knownMapping: WindowGeometry.WindowMapping? = nil
    ) throws -> Bool {
        guard !state.foreground else { return false }
        let selectedWindow = state.window ?? window
        guard windowCommandScope, kind == .key, NativeKeyboardIntent.usesWindowCommand(kind, key: key) else {
            return false
        }
        let mapping = try knownMapping ?? NativeWindowUnit(application: application, window: selectedWindow).mapping()
        // An unrelated current focus cannot disprove the selected panel's
        // receiver. Use it only when it belongs to this exact window.
        if state.rawFocusOwner.map({ CFEqual($0, selectedWindow) }) == true, state.rawFocus != nil {
            do {
                if try NativeKeyboardCommandContext.isViewService(BackgroundEvents.keyboardRecipient(mapping)) {
                    return true
                }
            } catch let error as DriverError where error.code == .inputUnavailable {
                try RequestDiagnostics.checkCancellation()
            }
        }
        return try NativeKeyboardCommandContext.coldService(window: selectedWindow, mapping: mapping)
    }

    func requiresCellEditorActivation() throws -> Bool {
        guard cellEditorState != nil, cellEditor == nil, let element else { return false }
        return try NativeCellEditorHandoff.requiresActivation(
            element: element, window: window, pid: application.processIdentifier)
    }

    func selectedDelivery(
        _ request: NativeKeyboardIntent, textPolicy: NativeKeyboardInterpreterEvidence.Policy, state: State? = nil
    ) throws -> NativeKeyboardDelivery {
        try selectedDelivery(request, textPolicy: textPolicy, state: state, onSelection: nil)
    }

    func selectedDelivery(
        _ request: NativeKeyboardIntent, textPolicy: NativeKeyboardInterpreterEvidence.Policy, state: State? = nil,
        onSelection: ((NativeKeyboardBoundaryRouteFacts) -> Void)?
    ) throws -> NativeKeyboardDelivery {
        let state = try state ?? sample()
        let proposal = try textProposal(kind: request.kind, text: request.value, state: state, textPolicy: textPolicy)
        if let proposal {
            if proposal.unavailable {
                throw DriverError(
                    "observed Web keyboard ownership is unavailable; no requested text was sent",
                    code: .inputUnavailable)
            }
            if proposal.processTextUnavailable {
                throw NativeRouteUnavailable(description:
                    "local-Web process text isolation is unavailable; use explicit Computer input for the current desktop recipient")
            }
        }

        let mapping = try NativeWindowUnit(application: application, window: state.window ?? window).mapping()
        var recipient = try BackgroundEvents.keyboardRecipient(mapping)
        if let editor = proposal?.qualifiedLocalEditor {
            guard recipient.pid == application.processIdentifier, recipient.presenter == application.processIdentifier,
                recipient.window == mapping.id, recipient.remoteRoute == nil, recipient.remoteElement == nil
            else { throw NativeRouteUnavailable(description: "qualified local text receiver has a different event endpoint") }
            recipient.expectedLocalFocus = .init(
                element: editor, window: state.window ?? window, relation: receiverRelation,
                literalInsertion: request.kind == .insert && proposal?.layoutText != nil,
                webArea: proposal?.interpreter.area)
            if proposal?.requiresForegroundTextClient == true {
                guard state.foreground else {
                    throw NativeRouteUnavailable(description: "the addressed Unicode text client needs foreground preparation")
                }
                recipient.requiresForegroundTextClient = true
            }
            let originalWindow = state.window ?? window
            let ready: (@MainActor () throws -> Bool)?
            if proposal?.unicodeClient == .localEditingHost {
                ready = { [application] in
                    let root = AXUIElementCreateApplication(application.processIdentifier)
                    return try NativeChromiumRangeReplacement.ownsFocusedSelection(
                        element: editor, window: originalWindow, root: root)
                        && AXAccess.read(editor, kAXFocusedAttribute).value as? Bool == true
                        && AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == true
                }
            } else if originalAddressedElement, let area = proposal?.interpreter.area,
                NativeProviderTextValueEvidence.nodeID(AXAccess.read(editor, "ChromeAXNodeId").value as? String) != nil,
                NativeProviderTextValueEvidence.nodeID(AXAccess.read(area, "ChromeAXNodeId").value as? String) != nil {
                if recipient.requiresForegroundTextClient {
                    ready = { [application] in
                        try NativeChromiumRangeReplacement.ready(element: editor, window: originalWindow, application: application)
                    }
                } else {
                    // Physical layout keys follow the current caret. An editable
                    // descendant of another host can still legitimately own it.
                    ready = { NativeTextMarkerSelection.ownership(of: editor) != false }
                }
            } else { ready = nil }
            if let ready {
                guard try ready() else {
                    throw NativeRouteUnavailable(description: "the original field does not own the document's text input client")
                }
                recipient.editingHostReady = ready
            }
            recipient.layoutText = proposal?.layoutText
        }
        try bindPasteSelection(kind: request.kind, recipient: &recipient)
        let recipientRoute: String
        switch recipient.remoteRoute {
        case .some(.hostedWeb(_, _)): recipientRoute = "hostedWeb"
        case .some(.ordinaryApplication(_)): recipientRoute = "ordinaryApplication"
        case .some(.viewService(_)): recipientRoute = "service"
        case .none: recipientRoute = recipient.remoteElement == nil ? "local" : "service"
        }
        diagnose(
            [
                "kind": "keyboard_delivery_plan", "delivery": "process",
                "interpreter": proposal?.interpreter.kind.rawValue ?? "textless", "recipientRoute": recipientRoute,
                "presenterPID": recipient.presenter, "recipientPID": recipient.pid,
                "window": recipient.window as Any? ?? NSNull(),
                "qualifiedLocalInsertion": proposal?.permitsQualifiedLocalInsertion == true,
                "layoutText": recipient.layoutText != nil
            ] as [String: Any])
        let local = recipient.pid == application.processIdentifier && recipient.presenter == application.processIdentifier
            && recipient.remoteElement == nil && recipient.remoteRoute == nil
        let sameSurface = CFEqual(state.window ?? window, window)
        if let onSelection, boundaryCoverageComplete {
            let localBoundaryEvidence = try proposal.map { $0.interpreter.kind == .noObservedWeb }
                ?? (local && sameSurface && ordinaryKeyBoundaryEvidence(request, state: state, textPolicy: textPolicy))
            onSelection(.init(
                localProcess: local, localBoundaryEvidence: localBoundaryEvidence,
                sameKeyboardSurface: sameSurface, nativeID: recipient.window))
        }
        return .process(recipient)
    }

    /// A paste chord uses the document selection, even if AX reports focus on
    /// the active descendant of a different editing host.
    func bindPasteSelection(
        kind: NativeKeyboardIntent.Kind, recipient: inout NativeKeyboardRecipient,
        chromiumEditorPID: (AXUIElement) throws -> pid_t? = { field in
            guard NativeKeyboardTextEntry.read(field)?.isPlainTextControl == true else { return nil }
            return try NativeSelectedTextProviderQualification.sampleChromiumWeb(element: field)?.actualPID
        }, ownership: @escaping @MainActor (AXUIElement) -> Bool? = {
            NativeTextMarkerSelection.ownership(of: $0)
        }
    ) throws {
        guard kind == .paste, originalAddressedElement, let field = element, !CFEqual(field, window),
            recipient.remoteRoute == nil, recipient.remoteElement == nil,
            recipient.pid == application.processIdentifier, recipient.presenter == recipient.pid,
            try chromiumEditorPID(field) == recipient.pid else { return }
        let ready: @MainActor () -> Bool = { ownership(field) != false }
        guard ready() else {
            throw NativeRouteUnavailable(description: "the original field does not own the document's paste selection")
        }
        recipient.editingHostReady = ready
    }

    func ordinaryKeyBoundaryEvidence(
        _ request: NativeKeyboardIntent, state: State? = nil, textPolicy: NativeKeyboardInterpreterEvidence.Policy
    ) throws -> Bool {
        guard request.kind == .key, windowCommandScope, element == nil, receiverRelation == nil,
            boundaryCoverageComplete, textPolicy == .existing
        else { return false }
        let state = try state ?? sample()
        guard state.localReceiverConfirmed, let focus = state.focus,
            state.window.map({ CFEqual($0, window) }) == true
        else { return false }
        let ancestry = try NativeKeyboardDeliveryProposal.read(
            element: focus, window: window, pid: application.processIdentifier).interpreter
        return NativeKeyboardBoundaryPolicy.ordinaryKeyEvidence(
            confirmedLocalFocus: state.localReceiverConfirmed, ancestry: ancestry)
    }

    private struct ColdListKey {
        let process: NativeProcessIdentity
        let target: CGWindowID
        let sibling: CGWindowID
    }

    private func hasExactListReceiver(_ state: State, process: NativeProcessIdentity, target: CGWindowID) -> Bool {
        guard let element, state.window.map({ CFEqual($0, window) }) == true,
            state.surface.map({ CFEqual($0, window) }) == true,
            state.localReceiverWindowID == target, state.reportedFocusWindowID == target,
            state.rawFocus.map({ CFEqual($0, element) }) == true,
            state.rawFocusOwner.map({ CFEqual($0, window) }) == true,
            state.rawLocalFocus == true, BackgroundEvents.accessibilityProcessID(element) == process.pid,
            BackgroundEvents.nativeWindowID(window) == target, NativeProcessIdentity.read(process.pid) == process,
            AXAccess.read(element, kAXRoleAttribute).value as? String == kAXListRole,
            AXAccess.element(element, kAXWindowAttribute).map({ CFEqual($0, window) }) == true
        else { return false }
        return true
    }

    private func coldListKey(
        kind: NativeKeyboardIntent.Kind, key: String?, state: State, awaitingTitle: (CGWindowID) -> Bool
    ) throws -> ColdListKey? {
        guard kind == .key, !NativeKeyboardIntent.usesWindowCommand(kind, key: key), originalAddressedElement,
            receiverRelation == nil, cellEditor == nil, !state.foreground,
            let target = state.localReceiverWindowID,
            state.localApplicationActive == false || awaitingTitle(target),
            let process = background.capturedProcessIdentity, let element,
            hasExactListReceiver(state, process: process, target: target),
            AXAccess.read(window, kAXFocusedAttribute).value as? Bool == false
        else { return nil }
        func standard(_ candidate: AXUIElement, id: CGWindowID) -> Bool {
            guard BackgroundEvents.accessibilityProcessID(candidate) == process.pid,
                let native = WindowServerInfo.window(id).flatMap(NativeInputWindowQuery.row),
                native.id == id, native.pid == process.pid,
                AXAccess.read(candidate, kAXRoleAttribute).value as? String == kAXWindowRole,
                AXAccess.read(candidate, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
            else { return false }
            switch AXAccess.read(candidate, kAXModalAttribute) {
            case .value(let modal): return modal as? Bool == false
            case .unsupported, .unavailable(.noValue): return true
            case .invalid, .unavailable: return false
            }
        }
        let root = AXUIElementCreateApplication(process.pid)
        guard let main = AXAccess.element(root, kAXMainWindowAttribute), !CFEqual(main, window),
            let sibling = BackgroundEvents.nativeWindowID(main), sibling != target,
            standard(window, id: target), standard(main, id: sibling),
            AXAccess.read(main, kAXFocusedAttribute).value as? Bool == false
        else { return nil }
        let ancestry = try NativeKeyboardDeliveryProposal.read(element: element, window: window, pid: process.pid)
        guard ancestry.interpreter.complete, ancestry.interpreter.kind == .noObservedWeb else { return nil }
        return ColdListKey(process: process, target: target, sibling: sibling)
    }

    private func confirmColdListKey(_ proof: ColdListKey, check: () throws -> Void) async throws {
        let root = AXUIElementCreateApplication(proof.process.pid)
        try await Self.awaitColdListKey(
            target: proof.target, sibling: proof.sibling, check: check,
            sample: {
                let current = try sample()
                let main = AXAccess.element(root, kAXMainWindowAttribute)
                return (
                    main.flatMap(BackgroundEvents.nativeWindowID),
                    main.map({ CFEqual($0, window) }) == true
                        && hasExactListReceiver(current, process: proof.process, target: proof.target)
                )
            }, settle: { try await Task.sleep(for: .milliseconds(15)) })
    }

    static func awaitColdListKey(
        target: CGWindowID, sibling: CGWindowID, check: () throws -> Void,
        sample: () throws -> (mainID: CGWindowID?, exactReceiver: Bool), settle: () async throws -> Void
    ) async throws {
        for attempt in 0..<4 {
            try check()
            let (mainID, exactReceiver) = try sample()
            try check()
            if mainID == target, exactReceiver { return }
            if let mainID, mainID != target, mainID != sibling { break }
            if attempt < 3 { try await settle() }
        }
        throw NativePreparationUnavailable(
            description: "the original list window did not confirm the prepared keyboard context")
    }

    func readiness(
        kind: NativeKeyboardIntent.Kind, key: String? = nil, text: String? = nil,
        replacement: NativeReplacementUnit.Selection? = nil, prepared: Bool = false, state: State? = nil,
        includeDelivery: Bool = true, textPolicy: NativeKeyboardInterpreterEvidence.Policy = .existing,
        use: ReadinessUse = .admission,
        replacementSnapshot: (AXUIElement, NativeReplacementUnit.Selection) -> NativeReplacementUnit.Snapshot? = {
            NativeReplacementUnit(element: $0).snapshot($1)
        }, selectionKeyReady: Bool? = nil, compositeKeyReady: Bool? = nil,
        titleActivationPending: ((CGWindowID) -> Bool)? = nil,
        coldListKeyPending: (() throws -> Bool)? = nil
    ) throws -> NativeReadiness {
        let state = try state ?? sample()
        var exact = keyboardInsertion != nil || replacement?.keyboardEntry != nil
            ? exactTextEntryReceiver(state) : state.receiver(element)
        if use == .receiver, kind == .insert, exact != "yes", state.windowRoute == "yes", state.scopeRoute == "yes",
            let element, let focused = state.focus, let keyboardWindow = state.window,
            try NativeReceiverRelation.ownsVirtualFocus(
                editor: element, focused: focused, window: keyboardWindow, literalInsertion: true) {
            exact = "yes"
        }
        let rangeReady: Bool
        if let selectionKeyReady { rangeReady = selectionKeyReady }
        else if use == .admission && exact != "yes" {
            rangeReady = try selectionKeyReceiver(kind: kind, key: key, state: state) != nil
        } else { rangeReady = false }
        let compositeReady: Bool
        if let compositeKeyReady { compositeReady = compositeKeyReady }
        else if use == .admission && exact != "yes" && !rangeReady {
            compositeReady = try compositeKeyReceiver(kind: kind, key: key, state: state) != nil
        } else { compositeReady = false }
        let receiver = rangeReady || compositeReady ? "yes" : exact
        let windowCommand = NativeKeyboardIntent.usesWindowCommand(
            kind, key: key, replacementShortcut: replacement?.usesWindowCommand == true)
        // A proved window-local editor can already receive commands while the user works
        // elsewhere. An explicitly inactive interpreter needs local preparation for text,
        // even when AX still reports the editor focused.
        let coldText = state.localApplicationActive == false
            && NativeKeyboardInterpreterEvidence.needsTextTransport(kind: kind.rawValue, text: text)
        let awaitingTitle = titleActivationPending ?? {
            SyntheticFocusCoordinator.shared.isAwaitingTitleActivation(background, window: $0)
        }
        let commandWindow = NativePreparedWebEditor.commandWindow(
            kind: kind, replacement: replacement, local: state.localReceiverWindowID, web: state.preparedWebWindowID)
        let warmCommand = state.localApplicationActive != false && commandWindow.map {
            !awaitingTitle($0)
        } == true
        let pendingColdList = try coldListKeyPending?()
            ?? (coldListKey(kind: kind, key: key, state: state, awaitingTitle: awaitingTitle) != nil)
        let needsWindow = pendingColdList || !state.foreground && !prepared && (coldText || windowCommand && !warmCommand)
        var receiverReadiness = receiver == "yes" && needsWindow ? "unknown" : receiver
        var conditions: [(String, String)] = []
        var preparationAllowed = true
        if use == .admission, let keyboardInsertion, let element {
            let selection = keyboardInsertion.selection(element)
            let confirmed = selection != nil && (insertionSelection == nil || selection == insertionSelection)
            if !confirmed {
                conditions.append(("selection", "unknown"))
                // An unresolved receiver may publish its own selection after
                // preparation. An already focused object needs that evidence
                // now, and a proved changed selection cannot be reprepared.
                preparationAllowed = receiver != "yes" && insertionSelection == nil
            }
        }
        var needsForeground = try use == .admission && commandNeedsForeground(kind: kind, key: key, state: state)
        // A preparation receipt records this operation's native window setup,
        // not application consumption. Live receiver checks still apply at
        // every dispatch; it never authorizes activation or replay afterwards.
        if kind == .replace {
            if use == .admission {
                let selection = element.flatMap { node in replacement.flatMap { replacementSnapshot(node, $0) } }
                conditions.append(("selection", selection == nil ? "unknown" : "yes"))
                if replacement?.keyboardEntry != nil, selection == nil, receiver == "yes" {
                    preparationAllowed = false
                }
            }
            if try requiresCellEditorActivation(), let element,
                try NativeCellEditorHandoff.activationNeedsForeground(
                    element: element, application: application, window: window)
            {
                needsForeground = true
            }
        }
        if includeDelivery,
            let proposal = try textProposal(kind: kind, text: text, state: state, textPolicy: textPolicy)
        {
            if proposal.unavailable || proposal.processTextUnavailable {
                if receiverReadiness == "yes" { receiverReadiness = "unknown" }
                preparationAllowed = false
            }
        }
        if use == .admission, receiverReadiness != "yes", preparationAllowed, !needsForeground,
            try NativeKeyboardWindowHandoff.nativeEditor(self, kind: kind, state: state) != nil {
            // The selected native key route can prepare and return this sibling
            // document within dispatch. Every actual key still checks its receiver.
            receiverReadiness = "yes"
        }
        if needsForeground { conditions.append(("foreground", "unknown")) }
        return NativeReadiness(
            [("receiver", receiverReadiness)] + conditions, preparationOptions: preparationAllowed && !needsForeground ? [.background] : [])
    }

    func exactTextEntryReceiver(_ state: State) -> String {
        guard let element, state.windowRoute == "yes", state.scopeRoute == "yes",
            let keyboardWindow = state.window, CFEqual(state.surface ?? keyboardWindow, window)
        else { return "unknown" }
        if let reported = state.rawFocus, !CFEqual(reported, element) { return "no" }
        if state.rawLocalFocus == false || state.rawFocusOwner.map({ CFEqual($0, keyboardWindow) }) == false {
            return "no"
        }
        // The normal exact-target receiver policy includes the independent
        // local proof when the application focus report is explicitly absent.
        return state.receiver(element)
    }

    private func selectionKeyReceiver(
        kind: NativeKeyboardIntent.Kind, key: String?, state: State
    ) throws -> NativeSelectionKeyReceiver? {
        guard let element, NativeSelectionKeyReceiver.accepts(kind, key: key) else { return nil }
        return try NativeSelectionKeyReceiver.capture(
            original: element, state: state, window: window, pid: application.processIdentifier)
    }

    private func compositeKeyReceiver(
        kind: NativeKeyboardIntent.Kind, key: String?, state: State
    ) throws -> NativeCompositeTextKeyReceiver? {
        guard NativeCompositeTextKeyReceiver.accepts(kind, key: key),
            originalAddressedElement, receiverRelation == nil, let element else { return nil }
        return try NativeCompositeTextKeyReceiver.capture(
            field: element, state: state, window: window, pid: application.processIdentifier)
    }

    /// Selection is sampled for admission; the replacement owner alone proves
    /// its full selection before content. Per-fragment receiver validation must
    /// not resample a selection that normal editing/autocompletion can change.
    func receiverReadiness(
        _ request: NativeKeyboardIntent, replacement: NativeReplacementUnit.Selection?, prepared: Bool, state: State,
        replacementSnapshot: (AXUIElement, NativeReplacementUnit.Selection) -> NativeReplacementUnit.Snapshot? = {
            NativeReplacementUnit(element: $0).snapshot($1)
        }, selectionKeyReady: Bool? = nil, compositeKeyReady: Bool? = nil,
        titleActivationPending: ((CGWindowID) -> Bool)? = nil
    ) throws -> NativeReadiness {
        try readiness(
            kind: request.kind, key: request.key, text: request.value, replacement: replacement, prepared: prepared,
            state: state, includeDelivery: false, use: .receiver, replacementSnapshot: replacementSnapshot,
            selectionKeyReady: selectionKeyReady, compositeKeyReady: compositeKeyReady)
    }

    /// Check the retained editor independently of the optional app focus object.
    private func focusedRemoteWebEditor(
        _ interpreter: NativeKeyboardInterpreterEvidence.Observation<AXUIElement>, state: State,
        mapping: WindowGeometry.WindowMapping
    ) -> (process: NativeProcessIdentity, area: AXUIElement)? {
        guard originalAddressedElement, receiverRelation == nil, let element,
            interpreter.kind == .remoteWeb, interpreter.complete, let area = interpreter.area,
            state.scopeRoute == "yes",
            let scopeWindow = state.window, CFEqual(scopeWindow, window),
            state.reportedFocusWindowID == mapping.id,
            state.rawFocus.map({ CFEqual($0, element) }) ?? state.focusReportAbsent,
            AXAccess.read(element, kAXFocusedAttribute).value as? Bool == true,
            let actual = BackgroundEvents.accessibilityProcessID(element), actual != mapping.pid,
            BackgroundEvents.accessibilityProcessID(area) == actual,
            let process = NativeProcessIdentity.read(actual)
        else { return nil }
        return (process, area)
    }

    /// An explicit focus request already selects its document in receiver
    /// preparation. Borrowing it first would restore the sibling in between.
    static func needsTemporaryKeyWindow(
        _ kind: NativeKeyboardIntent.Kind, addressed: Bool, foreground: Bool, active: Bool?,
        otherMainDocument: () -> Bool
    ) -> Bool {
        !(kind == .focus && addressed && foreground && active == true && otherMainDocument())
    }

    func canDiscoverReceiverFirst(
        _ request: NativeKeyboardIntent, replacement: NativeReplacementUnit.Selection?, windowKey: Bool
    ) -> Bool {
        if windowKey { return true }
        // A directly addressed numeric editor only queries cell activation
        // and its keyboard window before the full boundary below. No initial
        // receiver sample, handoff or preparation runs in between.
        guard request.kind == .replace, replacement?.selectionAction == .range,
            originalAddressedElement, receiverRelation == nil, cellEditor == nil, let element
        else { return false }
        return !CFEqual(element, window)
    }

    func prepare(
        _ request: NativeKeyboardIntent, replacement: NativeReplacementUnit.Selection? = nil,
        textPolicy: NativeKeyboardInterpreterEvidence.Policy, handoff: NativeReceiverFocusHandoff?,
        check boundary: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
        onNonRepeatablePreparation: @escaping @MainActor (String) -> Void,
        onReplacementFocus: @escaping @MainActor (AXUIElement) -> Void
    ) async throws {
        let windowScope = windowCommandScope && element == nil && receiverRelation == nil
        let ordinaryWindowKey = request.kind == .key && windowScope
        let receiverFirst = canDiscoverReceiverFirst(request, replacement: replacement, windowKey: ordinaryWindowKey)
        if receiverFirst {
            // Read-only receiver discovery precedes the check below. No
            // preparation or input intervenes between these initial queries.
            try RequestDiagnostics.checkCancellation()
        } else {
            try boundary()
        }
        let activateCell = try request.kind == .replace && requiresCellEditorActivation()
        let originalKeyboardWindow = try WindowGeometry.keyboardWindow(window, pid: application.processIdentifier)
        // Window input preserves an already confirmed attached text-root
        // receiver. Preparing the parent document would end that editing UI.
        // An addressed Element still prepares its own requested receiver.
        let initial = try (element == nil || element.map { CFEqual($0, window) } == true) ? sample() : nil
        let keyboardWindow = initial?.window ?? originalKeyboardWindow
        let attached = !CFEqual(keyboardWindow, originalKeyboardWindow)
        let continuity =
            attached ? initial.flatMap { NativeReceiverContinuity(element: element, window: window, state: $0) } : nil
        let check: @MainActor () throws -> Void = {
            try boundary()
            if attached {
                let current = try NativeReceiverSnapshot.read(
                    application: application, window: window, receiverRelation: receiverRelation)
                guard current.window.map({ CFEqual($0, keyboardWindow) }) == true else {
                    throw DriverError("the attached keyboard receiver changed during preparation", code: .staleTarget)
                }
                try continuity?.validate(current)
            } else {
                guard
                    try CFEqual(
                        WindowGeometry.keyboardWindow(window, pid: application.processIdentifier), keyboardWindow)
                else {
                    throw DriverError(
                        "the selected surface changed its keyboard window during preparation", code: .staleTarget)
                }
            }
        }
        try check()
        try checkEnabled()
        let start = try initial ?? sample()
        handoff?.observe(start)
        let list = try coldListKey(kind: request.kind, key: request.key, state: start, awaitingTitle: {
            SyntheticFocusCoordinator.shared.isAwaitingTitleActivation(background, window: $0)
        })
        let requiresForeground = try commandNeedsForeground(kind: request.kind, key: request.key, state: start)
        if requiresForeground {
            throw NativePreparationUnavailable(
                description: "the selected command requires the original foreground window; no requested input was sent")
        }
        let proposal = try textProposal(
            kind: request.kind, text: request.value, state: start, textPolicy: textPolicy)
        if proposal?.unavailable == true {
            throw NativePreparationUnavailable(
                description: "observed Web keyboard ownership is unavailable; no requested input was sent")
        }
        if proposal?.processTextUnavailable == true {
            throw NativeRouteUnavailable(description:
                "local-Web process text isolation is unavailable; use explicit Computer input for the current desktop recipient")
        }
        if list == nil, try readiness(
            kind: request.kind, key: request.key, text: request.value, replacement: replacement,
            state: ordinaryWindowKey ? start : nil, textPolicy: textPolicy
        ).ready {
            handoff?.discard()
            return
        }
        let mapping = try NativeWindowUnit(application: application, window: keyboardWindow).mapping()
        if let list {
            guard try await NativeFocusPipeline.prepareKeyboardTitle(
                background, window: mapping, element: keyboardWindow, previousKeyWindow: nil,
                check: check, onPreparation: onPreparation, onNonRepeatablePreparation: onNonRepeatablePreparation,
                onCleanupUnknown: onCleanupUnknown,
                confirmKeyWindow: { try await confirmColdListKey(list, check: check) }
            ).keyWindowPrepared else {
                throw NativePreparationUnavailable(description: "the original list window has no qualified passive title")
            }
        } else {
            do {
                let foreground = background.isForeground
                let backgroundWindowCommand = request.kind == .key && request.usesWindowCommand()
                    && !attached && !foreground
                let addressedTitleTarget: AXUIElement?
                if originalAddressedElement, receiverRelation == nil, cellEditor == nil,
                    CFEqual(window, keyboardWindow)
                {
                    addressedTitleTarget = element
                } else {
                    addressedTitleTarget = nil
                }
                let previousKeyWindow = try NativeKeyboardTitleActivation.previousKeyWindow(
                    request, windowScoped: windowScope, addressedElement: addressedTitleTarget != nil,
                    replacement: replacement,
                    attached: attached, foreground: foreground,
                    active: start.localApplicationActive, target: mapping.id,
                    nativeTextTarget: {
                        try NativeKeyboardTitleActivation.hasNativeTextTarget(
                            keyboardWindow, pid: mapping.pid, matching: addressedTitleTarget)
                    },
                    current: { start.localKeyWindowID(pid: mapping.pid) },
                    hosted: { try NativeHostedKeyboardFocus.capture(start, application: application, target: mapping) })
                // A window command also has a title candidate when the original
                // window is positively reported and the app exposes no focus object.
                let coldTitleCandidate = backgroundWindowCommand && NativeKeyboardTitleActivation.coldCommandCandidate(
                    active: start.localApplicationActive,
                    awaitingTitleActivation: SyntheticFocusCoordinator.shared.isAwaitingTitleActivation(
                        background, window: mapping.id),
                    localReceiverConfirmed: start.localReceiverConfirmed,
                    reportsOriginalWindowWithoutFocus: start.scopeRoute == "yes" && start.focusReportAbsent
                        && start.reportedFocusWindowID == mapping.id)
                let elementTitle: (process: NativeProcessIdentity, area: AXUIElement)?
                if coldTitleCandidate && !ordinaryWindowKey, originalAddressedElement, let element {
                    let interpreter = try NativeKeyboardDeliveryProposal.read(
                        element: element, window: keyboardWindow, pid: mapping.pid, policy: textPolicy).interpreter
                    elementTitle = focusedRemoteWebEditor(interpreter, state: start, mapping: mapping)
                } else {
                    elementTitle = nil
                }
                let titleCandidate = previousKeyWindow != nil
                    || coldTitleCandidate && (ordinaryWindowKey || elementTitle != nil)
                let titlePrepared: Bool
                if titleCandidate {
                    titlePrepared = try await NativeFocusPipeline.prepareKeyboardTitle(
                        background, window: mapping, element: keyboardWindow, previousKeyWindow: previousKeyWindow,
                        check: check,
                        onPreparation: onPreparation, onNonRepeatablePreparation: onNonRepeatablePreparation,
                        onCleanupUnknown: onCleanupUnknown).keyWindowPrepared
                    if titlePrepared, let elementTitle {
                        let current = try sample()
                        let interpreter = try NativeKeyboardDeliveryProposal.read(
                            element: element, window: keyboardWindow, pid: mapping.pid, policy: textPolicy).interpreter
                        guard let focused = focusedRemoteWebEditor(interpreter, state: current, mapping: mapping),
                            focused.process == elementTitle.process, CFEqual(focused.area, elementTitle.area)
                        else {
                            throw NativePreparationUnavailable(
                                description: "the original Web editor changed after window title preparation")
                        }
                    }
                } else {
                    titlePrepared = false
                }
                if !titlePrepared {
                    // Plain text uses the original window's key-focus notice
                    // without making the host locally active.
                    let localWebFocus = !attached && request.kind == .insert && start.localApplicationActive == false
                        && start.focusReportAbsent && proposal.map {
                            focusedRemoteWebEditor($0.interpreter, state: start, mapping: mapping) != nil
                        } == true
                    let temporaryKeyWindow = Self.needsTemporaryKeyWindow(
                        request.kind, addressed: addressedTitleTarget != nil, foreground: foreground,
                        active: start.localApplicationActive
                    ) {
                        guard let current = start.reportedFocusWindowID, current != mapping.id else { return false }
                        return AXAccess.read(keyboardWindow, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                            && AXAccess.writable(keyboardWindow, kAXMainAttribute).value == true
                            && AXAccess.writable(keyboardWindow, kAXFocusedAttribute).value == false
                    }
                    let planFromContext = !attached && receiverFirst && (ordinaryWindowKey
                        ? request.key?.contains("+") == false : addressedTitleTarget != nil && !activateCell)
                    try await NativeFocusPipeline.prepare(
                        background, window: mapping, nativeWindow: keyboardWindow, needsKeyWindow: temporaryKeyWindow,
                        onPreparation: onPreparation,
                        onCleanupUnknown: onCleanupUnknown, beforeAction: check,
                        preparesApplicationActivity: !localWebFocus,
                        preparesWindowCommand: ordinaryWindowKey && backgroundWindowCommand, coldCommand: coldCommand,
                        planUsingApplicationState: planFromContext)
                }
            } catch let error as DriverError where error.code == .inputUnavailable {
                // An unavailable boundary, disabled control,
                // cancellation or expired operation is not fallback permission.
                try check()
                try checkEnabled()
                throw NativePreparationUnavailable(description: error.description)
            }
        }
        let preparingRange = request.kind == .replace && originalAddressedElement && !start.foreground
            && proposal?.permitsBackgroundRange == true && (replacement == .range || replacement == .selectedArea)
        // Receiver preparation starts with this check and the enabled check.
        let receiver = NativeReceiverPreparation(
            application: application, window: window, element: element, receiverRelation: receiverRelation,
            cellEditor: cellEditor, handoff: handoff)
        try await receiver.prepare(
            check: {
                try check()
                try checkEnabled()
            },
            ready: {
                if activateCell {
                    return try NativeReceiverSnapshot.read(
                        application: application, window: window, receiverRelation: receiverRelation
                    ).receiver(element) == "yes"
                }
                return try readiness(
                    kind: request.kind, key: request.key, text: request.value, replacement: replacement, prepared: true,
                    textPolicy: textPolicy
                ).ready
            }, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
            onElementFocused: preparingRange ? onReplacementFocus : nil)
        if activateCell, let element, let cellEditorState {
            try await NativeCellEditorPreparationPipeline.run(
                element: element, application: application, window: window, state: cellEditorState,
                check: check, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown)
        }
    }

    func deliver(
        _ request: NativeKeyboardIntent, delivery selected: NativeKeyboardDelivery,
        dispatchFocus: NativeKeyboardRecipient.DispatchFocus,
        replacement: NativeReplacementUnit.Selection? = nil, prepared: Bool = false,
        check: @escaping @MainActor () throws -> Void,
        onDispatch: @escaping NativeUnitBoundary.Dispatch, onPosted: @escaping @MainActor () -> Void,
        onPreparation: @escaping @MainActor (String) -> Void,
        onClipboardRestore: (PasteboardTransaction.RestoreResult, NativeTextPasteObservation.Evidence?, Bool) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void,
        earlierMenu: NativePresentedMenu.Proof? = nil, allowsAttachedEditorHandoff: Bool = false,
        onMenuDuringInsertion: (@MainActor (NativePresentedMenu.Proof) async -> Void)? = nil,
        checkSavePanelPath: (@MainActor (NativeSavePanelPathContinuation.Proof) throws -> Void)? = nil,
        pasteObserverBaseline: (@MainActor () -> NativeAppObserver.Stamp?)? = nil,
        waitForPasteEdit: (@MainActor (Int) async -> Bool)? = nil
    ) async throws -> Bool {
        try checkEnabled()
        let canCheckAutocomplete = request.kind == .insert && !originalAddressedElement && receiverRelation == nil
            && selected.processRecipient?.layoutText != nil
        let delivery = selected.followingLocalReceiver(dispatchFocus, allowsAutocomplete: canCheckAutocomplete)
        try delivery.requireAdmission()
        let initial = try sample()
        let rowSelection = try initial.receiver(element) == "yes"
            ? nil : selectionKeyReceiver(kind: request.kind, key: request.key, state: initial)
        let recipient = delivery.processRecipient
        let compositeReceiver = try initial.receiver(element) != "yes" && rowSelection == nil
            && recipient?.pid == application.processIdentifier && recipient?.presenter == application.processIdentifier
            && recipient?.remoteElement == nil && recipient?.remoteRoute == nil
            ? compositeKeyReceiver(kind: request.kind, key: request.key, state: initial) : nil
        let use: ReadinessUse = keyboardInsertion != nil || replacement?.keyboardEntry != nil ? .receiver : .admission
        guard
            try readiness(
                kind: request.kind, key: request.key, text: request.value, replacement: replacement, prepared: prepared,
                state: initial, includeDelivery: false, use: use, selectionKeyReady: rowSelection != nil,
                compositeKeyReady: compositeReceiver != nil
            ).ready
        else { throw DriverError("the selected keyboard unit is not ready before dispatch", code: .inputUnavailable) }
        let keyboardWindow = initial.window ?? window
        let cellEditor =
            try request.kind == .insert
            ? NativeCellEditorHandoff.capture(
                element: element, window: keyboardWindow, focus: initial.focus, pid: application.processIdentifier)
            : nil
        // Explicit cell input shares the same retained owner only when capture
        // proved that exact element was the original focused cell.
        var continuity = NativeReceiverContinuity(
            element: cellEditor == nil ? element : nil, window: window, state: initial)
        let target = background
        let process = target.capturedProcessIdentity
        let serviceCommand = windowCommandScope && request.kind == .key && request.usesWindowCommand()
            && NativeKeyboardCommandContext.isViewService(recipient)
        @MainActor func validateState(
            _ current: inout State, afterPasteVisibility: Bool = false, continuingLayoutInsertion: Bool = false
        ) throws {
            try coldCommand?.validate(keyboardWindow, pid: application.processIdentifier)
            if let preparedPasteEditor, !current.receivesPreparedPasteEditor(preparedPasteEditor) {
                throw DriverError("the original prepared paste editor changed", code: .staleTarget)
            }
            guard current.window.map({ CFEqual($0, keyboardWindow) }) == true else {
                throw DriverError(
                    "the surface's keyboard window changed; remaining input was not sent", code: .staleTarget)
            }
            if serviceCommand && !current.foreground {
                throw DriverError("the service command's original receiving window is no longer foreground",
                                  code: .inputUnavailable)
            }
            let ownedEditor = try cellEditor?.prove(current)
            if ownedEditor != nil, let cellEditor { cellEditorState?.retain(cellEditor) }
            // This copy belongs only to this final validation. The explicit
            // proof, not an observation hint, authorizes the retained owner.
            if let ownedEditor { current.relatedEditor = ownedEditor.owner }
            var autocompleteEditor: AXUIElement?
            do {
                try continuity?.validate(current, ownedEditor: ownedEditor,
                                         literalInsertion: request.kind == .insert && recipient?.layoutText != nil)
            } catch let error as NativeReceiverContinuity.Lost {
                if continuingLayoutInsertion, error.code == .staleTarget, let editor = initial.focus,
                    let suggestion = current.focus,
                    try NativeReceiverRelation.matchesAutocompleteCaret(
                        editor: editor, focused: suggestion, window: keyboardWindow, pid: application.processIdentifier)
                {
                    autocompleteEditor = editor
                } else {
                    if afterPasteVisibility && WindowGeometry.inputDiagnosticsEnabled {
                        continuity?.diagnosePasteVisibilityLoss(
                            current, pid: application.processIdentifier, windowCommandScope: windowCommandScope,
                            hasElement: element != nil, originalAddressedElement: originalAddressedElement,
                            code: error.code)
                    }
                    guard afterPasteVisibility, error.code == .staleTarget, windowCommandScope,
                        element == nil, !originalAddressedElement, receiverRelation == nil, self.cellEditor == nil,
                        ownedEditor == nil, preparedPasteEditor == nil, !initial.foreground,
                        CFEqual(window, keyboardWindow), let recipient, let mapping = recipient.localKeyboardWindow,
                        recipient.pid == application.processIdentifier, recipient.presenter == recipient.pid,
                        recipient.window == mapping.id, mapping.pid == recipient.pid, recipient.remoteElement == nil,
                        recipient.remoteRoute == nil, recipient.endpoint == nil, recipient.expectedLocalFocus == nil,
                        continuity?.resolveSharedPasteFocus(current, mapping: mapping) == true
                    else { throw error }
                    if WindowGeometry.inputDiagnosticsEnabled {
                        diagnose(["kind": "paste_visibility_receiver_resolved", "pid": mapping.pid, "window": mapping.id])
                    }
                }
            }
            if let rowSelection,
                try !rowSelection.matches(selectionKeyReceiver(kind: request.kind, key: request.key, state: current))
            {
                throw DriverError("the original selected row range changed before its key command", code: .staleTarget)
            }
            if let compositeReceiver,
                try !compositeReceiver.matches(compositeKeyReceiver(kind: request.kind, key: request.key, state: current))
            {
                throw DriverError("the original compound text receiver changed before its key", code: .staleTarget)
            }
            guard try self.receiverReadiness(
                request, replacement: replacement, prepared: prepared, state: current,
                selectionKeyReady: rowSelection != nil, compositeKeyReady: compositeReceiver != nil).ready
            else {
                throw DriverError(
                    "keyboard unit readiness changed; remaining key events were not sent", code: .inputUnavailable)
            }
            if let autocompleteEditor {
                dispatchFocus.updateAutocomplete(editor: autocompleteEditor, window: keyboardWindow)
                diagnose(["kind": "keyboard_autocomplete_continuation", "window": recipient?.window as Any? ?? NSNull()])
            } else {
                dispatchFocus.update(current, addressed: element, relation: receiverRelation, continuity: continuity)
            }
        }
        @MainActor func sampleReceiverState(afterPasteVisibility: Bool = false) throws -> State {
            var current = try self.sample()
            try validateState(&current, afterPasteVisibility: afterPasteVisibility)
            return current
        }
        @discardableResult
        @MainActor func validateReceiverState(afterPasteVisibility: Bool = false) throws -> State {
            try check()
            try self.checkEnabled()
            return try sampleReceiverState(afterPasteVisibility: afterPasteVisibility)
        }
        let validateReceiver: @MainActor () async throws -> Void = {
            try validateReceiverState()
        }
        @MainActor func blockingMenu(_ earlier: NativePresentedMenu.Proof?) -> NativePresentedMenu.Proof? {
            guard let recipient, recipient.pid == application.processIdentifier, recipient.presenter == recipient.pid,
                recipient.remoteRoute == nil, recipient.remoteElement == nil, let process else { return nil }
            return NativePresentedMenuKey.blockingMenu(
                current: NativePresentedMenu.current(pid: recipient.pid), earlier: earlier,
                window: keyboardWindow, element: self.element, process: process)
        }
        let handoffBeforeFirstKeyDown: @MainActor () async throws -> Void = {
            // Preparation can activate an application after its native step
            // returned. The operation still owns that excursion. Return before
            // the first requested down, with the already fixed local receiver;
            // neither a new field nor a replacement selection is chosen here.
            guard initial.localReceiverConfirmed, let originalFocus = initial.focus,
                let recipient, !recipient.requiresForegroundTextClient, recipient.pid == application.processIdentifier,
                recipient.presenter == application.processIdentifier, recipient.remoteElement == nil,
                recipient.remoteRoute == nil, let process,
                let responsibility = NativeForegroundResponsibility.current,
                let original = responsibility.original, original.pid != process.pid
            else { return }
            let ownership = responsibility.state(target: process)
            guard responsibility.hasForegroundObligation,
                !ownership.externalActivation,
                ownership.foregroundPID == process.pid, responsibility.activityState(ownership.activity) == .settled
            else { return }
            @MainActor func checkOriginal() throws {
                try check()
                try self.checkEnabled()
                guard NativeProcessIdentity.read(application.processIdentifier) == process else {
                    throw DriverError("keyboard process changed before foreground return", code: .staleTarget)
                }
                var fresh = try self.sample()
                try validateState(&fresh)
                let mapping = try NativeWindowUnit(application: application, window: keyboardWindow).mapping()
                guard fresh.localReceiverConfirmed,
                    fresh.focus.map({ CFEqual($0, originalFocus) }) == true,
                    mapping.pid == recipient.pid, mapping.id == recipient.window
                else {
                    throw DriverError("keyboard receiver changed before foreground return", code: .staleTarget)
                }
                try recipient.validateFocus()
            }
            try checkOriginal()
            diagnose(["kind": "keyboard_foreground_handoff", "phase": "beforeFirstKeyDown",
                      "presenterPID": application.processIdentifier, "recipientPID": recipient.pid,
                      "window": recipient.window as Any? ?? NSNull(), "requestedKeyDownAttempted": false])
            try await NativeInputActivity.$stage.withValue(.preparation) {
                try await NativeForegroundRestorationScope.perform(
                    target: target, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown
                ) { try checkOriginal() }
            }
            // Fresh first-responder facts survive expected AX deactivation.
            // Do not send another activity notification or renew a cache lease:
            // either would undo the return and can erase a previous selection.
            try checkOriginal()
            let after = responsibility.state(target: process)
            diagnose(["kind": "keyboard_foreground_handoff", "phase": "afterReturn",
                      "recipientPID": recipient.pid, "window": recipient.window as Any? ?? NSNull(),
                      "foregroundPID": after.foregroundPID as Any? ?? NSNull(),
                      "externalActivation": after.externalActivation, "requestedKeyDownAttempted": false,
                      "replayedKeyEvents": 0])
        }
        var noChange = false
        var replacementPosts: ClosedRange<TimeInterval>?
        switch request.kind {
        case .focus: throw DriverError("focus is preparation, not keyboard delivery", code: .invalidRequest)
        case .key:
            let hostCommand = try NativeHostedSelectAll.capture(
                key: request.value!, unit: self, state: initial, recipient: recipient)
            // Select one endpoint before the first modifier. PairedInput retains it for all releases.
            let keyDelivery = hostCommand.map { NativeKeyboardDelivery.process($0.recipient) } ?? delivery
            try await Input.preparedKey(
                request.value!, delivery: keyDelivery, validate: {
                    let current = try validateReceiverState()
                    try hostCommand?.requireCurrent(current)
                    if blockingMenu(earlierMenu) != nil {
                        throw NativeRouteUnavailable(description: "a native menu is receiving keys addressed to another target")
                    }
                }, onDispatch: onDispatch,
                onPosted: onPosted, onCleanupUnknown: onCleanupUnknown,
                beforeFirstKeyDown: handoffBeforeFirstKeyDown)
        case .insert:
            let inputText = request.value!
            var started = false
            let mayContinueLayoutInsertion =
                canCheckAutocomplete && continuity?.hasConcreteReceiver == true
                && cellEditor == nil && recipient?.remoteRoute == nil
                && recipient?.remoteElement == nil && recipient?.pid == application.processIdentifier
            var continuationState: State?
            func validateInsertionSelection() throws {
                guard let keyboardInsertion, let element,
                    NativeKeyboardTextEntry.read(element) == keyboardInsertion,
                    let selection = keyboardInsertion.selection(element),
                    insertionSelection == nil || selection == insertionSelection
                else {
                    throw DriverError("original keyboard selection is unconfirmed; no text sent", code: .inputUnavailable)
                }
            }
            var insertionMenu = earlierMenu
            let validateInsertionEditor: @MainActor () async throws -> Void = {
                if !started, let geckoInsertion, let element {
                    guard try NativeGeckoTextProvider.prove(
                        element: element, presenterPID: application.processIdentifier, originalWindow: { keyboardWindow }
                    ) == geckoInsertion else {
                        throw NativeRouteUnavailable(description: "the original process text provider is unconfirmed")
                    }
                }
                @MainActor func checkedSample(_ existing: State? = nil) throws -> State {
                    try check()
                    try self.checkEnabled()
                    return try existing ?? self.sample()
                }
                var state = try checkedSample(continuationState)
                do { try validateState(&state, continuingLayoutInsertion: started && mayContinueLayoutInsertion) }
                catch let failure as NativeReceiverContinuity.Lost {
                    guard started, let cellEditor else { throw failure }
                    try await cellEditor.settleMovingEditor(state, failure: failure, resample: { try checkedSample() },
                                                            validate: { try validateState(&$0) })
                }
                if !started, keyboardInsertion != nil {
                    try validateInsertionSelection()
                    // The qualified recipient checks the exact original
                    // focus after this range read, before every scalar down.
                    if geckoInsertion == nil { try await validateReceiver() }
                }
            }
            let resolveSavePanelPath: (@MainActor (String) throws -> NativeSavePanelPathContinuation.Proof?)?
            if let checkSavePanelPath, cellEditor == nil, receiverRelation == nil,
                let path = try NativeSavePanelPathContinuation.capture(
                    window: keyboardWindow, element: element, text: inputText, state: initial, delivery: delivery)
            {
                resolveSavePanelPath = { posted in
                    guard !posted.isEmpty else { return nil }
                    let state = try self.sample()
                    continuationState = state
                    if let proof = try path.resolve(postedPrefix: posted, state: state) {
                        try checkSavePanelPath(proof)
                        return proof
                    }
                    guard !path.transitioned else {
                        throw DriverError("the Go To path field changed before the remaining input", code: .staleTarget)
                    }
                    return nil
                }
            } else { resolveSavePanelPath = nil }
            let resolveAttachedEditor: (@MainActor () throws -> NativeAppEditorHandoff.Proof?)?
            if allowsAttachedEditorHandoff, element == nil, receiverRelation == nil,
                let handoff = try NativeAppEditorHandoff.capture(
                    application: application, window: window, state: initial, delivery: delivery)
            {
                resolveAttachedEditor = {
                    let state = try self.sample()
                    continuationState = state
                    if let proof = try handoff.resolve(state) {
                        try check()
                        return proof
                    }
                    guard !handoff.transitioned else {
                        throw DriverError("the attached text receiver changed; remaining input was not sent", code: .staleTarget)
                    }
                    return nil
                }
            } else { resolveAttachedEditor = nil }
            try await Input.preparedText(
                inputText, delivery: delivery, applicationPID: application.processIdentifier,
                validate: {
                    let continuation:
                        (@MainActor (NativePresentedMenu.Proof) throws -> (@MainActor () async throws -> Void)?)?
                    if started {
                        continuation = { menu in
                            try check()
                            try self.checkEnabled()
                            guard let original = NativeMenuTextContinuation.capture(
                                editor: self.element ?? initial.focus, window: keyboardWindow, menu: menu)
                            else { return nil }
                            return { try await original.resume(check: check, onPreparation: onPreparation) }
                        }
                    } else { continuation = nil }
                    try await NativePresentedMenuKey.validateTextReceiver(
                        earlier: &insertionMenu, editor: validateInsertionEditor, blocking: blockingMenu,
                        wait: { menu in
                            if started { await onMenuDuringInsertion?(menu) }
                            try await NativePresentedMenuKey.allowTrackingToEnd(menu, for: keyboardWindow)
                        }, continuation: continuation)
                }, onDispatch: onDispatch, onPosted: {
                    started = true
                    onPosted()
                },
                onCleanupUnknown: onCleanupUnknown, beforeFirstKeyDown: handoffBeforeFirstKeyDown,
                savePanelPath: resolveSavePanelPath, attachedEditor: resolveAttachedEditor,
                preserveCharacters: resolveSavePanelPath == nil && resolveAttachedEditor == nil && earlierMenu == nil
                    && cellEditor == nil && receiverRelation == nil && recipient?.presentedMenu == nil
                    && recipient?.permitsComposedCharacters(inputText, owner: application.processIdentifier) == true,
                completionEditor: originalAddressedElement && !initial.foreground && earlierMenu == nil
                    && receiverRelation == nil && cellEditor == nil ? element : nil)
        case .replace:
            guard let element, let replacement else {
                throw DriverError("replacement requires an addressed editing/selection contract", code: .invalidRequest)
            }
            let windowReceiver: NativeReplacementWindowReceiver?
            if originalAddressedElement, replacement == .range, self.cellEditor == nil, receiverRelation == nil,
                initial.foreground, initial.focus.map({ CFEqual($0, element) }) == true,
                let process, let recipient, recipient.pid == process.pid, recipient.presenter == process.pid,
                recipient.remoteElement == nil, recipient.remoteRoute == nil, let windowID = recipient.window
            {
                let desktop = NativeForegroundResponsibility.desktopSnapshot()
                func desktopUnchanged() -> Bool {
                    let current = NativeForegroundResponsibility.desktopSnapshot()
                    return desktop.foregroundPID == process.pid && current.foregroundPID == process.pid
                        && current.activity == desktop.activity
                }
                func windowOnly() throws -> Bool {
                    try check()
                    try self.checkEnabled()
                    guard NativeProcessIdentity.read(process.pid) == process else {
                        throw DriverError("replacement receiver process changed", code: .staleTarget)
                    }
                    // A Window-only sample cannot prove the usual concrete
                    // keyboard endpoint. Check the same original local
                    // transport separately without preparing a new endpoint.
                    let state = try NativeReceiverSnapshot.read(application: application, window: window)
                    guard NativeReplacementWindowReceiver.isWindowOnly(state, original: element, window: keyboardWindow)
                    else { return false }
                    let mapping = try NativeWindowUnit(application: application, window: keyboardWindow).mapping()
                    guard mapping.pid == process.pid, mapping.id == windowID else { return false }
                    try RequestDiagnostics.checkCancellation()
                    return desktopUnchanged()
                }
                windowReceiver = .init(
                    windowOnly: windowOnly,
                    canSetFocus: { AXAccess.writable(element, kAXFocusedAttribute).value == true },
                    focusOriginal: {
                        onPreparation("native replacement receiver recovery")
                        let status = NativeInputActivity.$stage.withValue(.preparation) {
                            AXMessaging.setAttributeValue(element, kAXFocusedAttribute as CFString, kCFBooleanTrue)
                        }
                        guard status == .success else {
                            throw DriverError(
                                "replacement receiver recovery returned AX error \(status.rawValue)",
                                code: .inputUnavailable)
                        }
                    }, desktopUnchanged: desktopUnchanged)
            } else { windowReceiver = nil }
            let trackContent = windowRead != nil && recipient?.layoutText != nil && replacement.selectionAction == .range
            let recordPost: @MainActor () -> Void = {
                let now = ProcessInfo.processInfo.systemUptime
                replacementPosts = (replacementPosts?.lowerBound ?? now)...now
            }
            noChange = try await NativeReplacementUnit(element: element).deliver(
                text: request.value!, selection: replacement, delivery: delivery,
                applicationPID: application.processIdentifier,
                check: {
                    try check()
                    try self.checkEnabled()
                }, sampleReceiver: { _ = try sampleReceiverState() }, onDispatch: onDispatch, onPosted: onPosted,
                onCleanupUnknown: onCleanupUnknown, windowReceiver: windowReceiver,
                addressedWindow: originalAddressedElement && cellEditor == nil ? window : nil,
                background: !initial.foreground,
                onContentPosted: trackContent ? recordPost : nil)
        case .paste:
            var transaction: PasteboardTransaction?
            var visibility: PasteVisibilityLease?
            var handoff: PasteboardTransaction.Handoff = .unposted
            var checkedReceiver: AXUIElement?
            var releasedAt: TimeInterval?
            var observeEdit: (() -> Bool)?
            let receiptWindow: CGWindowID?
            if let process, let recipient, recipient.pid == process.pid, recipient.presenter == process.pid,
                recipient.remoteElement == nil, recipient.remoteRoute == nil, recipient.presentedMenu == nil,
                CFEqual(keyboardWindow, window)
            {
                receiptWindow = recipient.window
            } else { receiptWindow = nil }
            let pasteObservation: NativeTextPasteObservation?
            if let receiptWindow, initial.localReceiverWindowID == receiptWindow, let editor = initial.focus,
                let text = request.value
            {
                pasteObservation = try NativeTextPasteObservation.capture(self, receiver: editor, text: text)
            } else { pasteObservation = nil }
            func report(_ result: PasteboardTransaction.RestoreResult, observed: Bool, posted: Bool) {
                let matched = NativeTextPasteObservation.observedBeforeReturn(
                    alreadyObserved: observed, mainKeyPosted: posted, restoration: result,
                    borrowed: NativeForegroundRestorationScope.current?.borrowingLocalWindow == true
                ) {
                    pasteObservation?.matchesEdit(in: checkedReceiver) == true
                }
                onClipboardRestore(result, matched ? pasteObservation?.change.evidence : nil, posted)
            }
            func finishVisibility() async {
                if let visibility, !(await visibility.stop()) { onCleanupUnknown() }
            }
            // Cleanup stays inside this selected unit and its operation lease,
            // on success, cancellation and partial/unknown input alike.
            do {
                let preparedTransaction = try await Self.prepareScopedPasteboard {
                    try await validateReceiver()
                    if let preparePasteVisibility,
                        let ready = try await preparePasteVisibility({ visibility = $0 })
                    {
                        visibility = ready
                        onPreparation("temporarily share the original window for paste")
                        try validateReceiverState(afterPasteVisibility: true)
                    }
                }
                transaction = preparedTransaction
                try await Input.preparedKey(
                    "super+v", delivery: delivery,
                    validate: {
                        let current = try validateReceiverState()
                        checkedReceiver = receiptWindow.flatMap { id in
                            current.localReceiverWindowID == id ? current.focus : nil
                        }
                    }, onDispatch: { checkEndpoint in
                        // Selection and the endpoint check can call into the
                        // target. Verify clipboard ownership after both reads.
                        try onDispatch {
                            try checkEndpoint()
                            try preparedTransaction.validateOwnership()
                        }
                        if handoff == .unposted, let windowRead, let process, let receiptWindow {
                            windowRead.updates.recentPaste.discard(
                                scope: windowRead.scope, process: process, window: receiptWindow)
                        }
                    },
                    onPosted: {
                        handoff = .modifierOnly
                        onPosted()
                    }, onCleanupUnknown: onCleanupUnknown,
                    beforeFirstKeyDown: {
                        try await preparedTransaction.publishAfterHandoff(
                            request.value!, handoff: handoffBeforeFirstKeyDown,
                            didMutate: { onPreparation("temporary clipboard payload") })
                    },
                    preciseRelease: pasteObservation != nil, onMainKeyPosted: { focus in
                        handoff = .chordStarted
                        // The final transport check belongs to V. Record its
                        // agreement now even if release is cancelled later.
                        if let checked = checkedReceiver, focus.map({ CFEqual($0, checked) }) != true {
                            checkedReceiver = nil
                        }
                    }, duringHold: { cutoff in
                        guard let pasteObservation, let checkedReceiver,
                            CFEqual(pasteObservation.editor, checkedReceiver) else { return }
                        preparedTransaction.finishDuringHold(by: cutoff) {
                            pasteObservation.observed(in: checkedReceiver)
                        }
                    },
                    onReleased: {
                        handoff = .scopedChordCompleted
                        releasedAt = ProcessInfo.processInfo.systemUptime
                        if let pasteObservation, let checkedReceiver, CFEqual(pasteObservation.editor, checkedReceiver)
                        {
                            let inspect = { pasteObservation.observed(in: checkedReceiver) }
                            observeEdit = inspect
                            preparedTransaction.waitForEditHint = waitForPasteEdit
                            preparedTransaction.finishAtRelease(inspect)
                        }
                    })
                if let windowRead, let process, let receiptWindow, let checkedReceiver, let releasedAt {
                    windowRead.updates.recentPaste.record(
                        .init(receiver: checkedReceiver, postedAt: releasedAt, observerStamp: pasteObserverBaseline?()),
                        scope: windowRead.scope, process: process, window: receiptWindow)
                }
            } catch {
                await Self.finishScopedPasteboard(transaction, handoff: handoff, report: report)
                await finishVisibility()
                throw error
            }
            await Self.finishScopedPasteboard(
                transaction, handoff: handoff, observeEdit: observeEdit, report: report)
            await finishVisibility()
        }
        if let windowRead, let recipient,
            NativeChromiumWindowRead.afterKeyboard(
                request.kind, localWebEditor: recipient.expectedLocalFocus?.webArea != nil,
                foreground: initial.foreground, noChange: noChange),
            recipient.pid == application.processIdentifier, let id = recipient.window,
            let process = target.capturedProcessIdentity, process.pid == recipient.pid {
            var input = NativeChromiumWindowRead.Input(process: process, window: id)
            if let posted = replacementPosts,
                let focus = recipient.expectedLocalFocus, let element, CFEqual(element, focus.element),
                let text = request.value, !text.isEmpty
            {
                input.replacement = .init(editor: element, length: text.utf16.count, posted: posted)
            }
            windowRead.updates.record(input, scope: windowRead.scope)
        }
        return noChange
    }
}
