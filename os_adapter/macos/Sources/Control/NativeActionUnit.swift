// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A single addressed AX action, without focus/pointer/keyboard fallbacks.
/// AppKit target/action may also resolve through the selected document responder chain.
/// An observed local popup retains its own context and uses the addressed action.
extension NativeElementControl {
    struct ActionFacts {
        enum DocumentEvidence { case standard(any NativeActionDocumentInput), windowClose(AXUIElement), other, unknown }
        let role: String?
        let actions: [NativeAction.Item]?
        let enabled: Bool?
        let applicationMenuContext: Bool
        let foreground: Bool
        var submenu: @MainActor () -> Bool? = { nil }
        // Only an explicit, resolved window AXRaise needs a desktop-order proof.
        var windowRaiseObservation: (@MainActor () -> NativeWindowOrder.RaiseObservation)?
        var displayFieldPress = false

        @MainActor var ordinaryClickAction: String? {
            guard let actions else { return nil }
            let names = actions.filter(\.permitsInferredClick).map(\.name)
            if names.contains(kAXPressAction) {
                if role == kAXCellRole || role == kAXTextFieldRole && !displayFieldPress { return nil }
                return kAXPressAction
            }
            if role == kAXMenuItemRole, names.filter({ $0 == "AXPick" }).count == 1, submenu() == false { return "AXPick" }
            if [kAXPopUpButtonRole, kAXMenuButtonRole, kAXComboBoxRole].contains(role ?? ""), names.contains(kAXShowMenuAction) {
                return kAXShowMenuAction
            }
            return nil
        }

        @MainActor var openMenuAction: String? {
            if actions?.contains(where: { $0.name == kAXShowMenuAction }) == true { return kAXShowMenuAction }
            if actions?.contains(where: { $0.name == kAXPressAction }) == true, submenu() == true { return kAXPressAction }
            return nil
        }

        var clippedTextPress: NativeClippedTextPress?
        var tabGroup: AXUIElement?
        var focusWritable: Bool = false
        var windowCloseCandidate: AXUIElement?
        var documentEvidence = DocumentEvidence.unknown
        var dialogContext: NativeApplicationContextUnit?
        var hasObservedDocumentSurface = false
        var windowCloseOwner: AXUIElement? {
            if case .windowClose(let value) = documentEvidence { return value }
            return nil
        }
        // close_window already has a dedicated press for the original standard
        // window's close control. Keep mouse delivery eligible without ranking
        // it above that offer. Clicking the same control remains an ordinary click.
        func isOrdinaryButton(for request: NativeIntent) -> Bool {
            role == kAXButtonRole && (!request.windowCloseControl || windowCloseOwner == nil)
        }
        var document: (any NativeActionDocumentInput)? {
            if case .standard(let value) = documentEvidence { return value }
            return nil
        }
        /// Borrowed immutable observation constraints, never action authority.
        var popupContext: NativePopupOwnerStamp<AXUIElement, NativeProcessIdentity>? = nil
        /// Current native leaf membership, separate from the observed owner.
        var popupElementWindowID: UInt32? = nil
        var qtComboChoice: NativeQtComboChoice? = nil
        var choiceAncestors = [AXUIElement]()
        var buttonMenu: (@MainActor () -> WindowGeometry.WindowMapping?)?
        var qtPopupOpener: NativeQtPopupOpener? = nil

        func permitsAction(_ name: String) -> Bool {
            enabled != false || name == kAXPressAction && displayFieldPress
        }

        func permitsDisplayFieldClick(_ name: String) -> Bool {
            name == kAXPressAction && displayFieldPress
        }

        func enabledForAction(_ name: String) -> Bool? {
            permitsAction(name) ? enabled.map { _ in true } : false
        }

        @MainActor mutating func observeDocument(
            _ window: AXUIElement?, application: NSRunningApplication, comboDisclosure: () -> Bool
        ) {
            if dialogContext != nil {
                hasObservedDocumentSurface = true
                documentEvidence = .other
                return
            }
            hasObservedDocumentSurface = window != nil
            // Ordinary document targets have no retained interaction surface.
            // Resolve the control's own disclosure before the live window
            // fallback can turn its press into a document command.
            if role == kAXButtonRole, actions?.contains(where: { $0.name == kAXPressAction }) == true,
                comboDisclosure()
            {
                documentEvidence = .other
                return
            }
            guard let window, let subrole = AXAccess.read(window, kAXSubroleAttribute).value as? String,
                !subrole.isEmpty else { return }
            if subrole == kAXStandardWindowSubrole {
                documentEvidence = .standard(NativeDocumentContext(application: application, window: window))
            } else {
                documentEvidence = .other
            }
        }

        /// Ordinary physical windows are now resolved from the stable scope,
        /// rather than retained AXWindow ancestors. Only a document-dependent
        /// action asks for this evidence; explicit logical surfaces retain their
        /// original classification and never fall through to a parent document.
        @MainActor func resolvingDocument(
            _ resolve: () throws -> NativeFixedInputWindow?,
            subrole: (AXUIElement) -> String? = { AXAccess.read($0, kAXSubroleAttribute).value as? String },
            closeButton: (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXCloseButtonAttribute) }
        ) throws -> Self {
            guard case .unknown = documentEvidence, !hasObservedDocumentSurface, !applicationMenuContext,
                actions?.contains(where: { $0.name == kAXPressAction }) == true,
                let fixed = try NativeFixedInputWindow.available(resolve),
                let value = subrole(fixed.window), !value.isEmpty
            else { return self }
            var result = self
            if value != kAXStandardWindowSubrole {
                result.documentEvidence = .other
            } else if let candidate = windowCloseCandidate,
                closeButton(fixed.window).map({ CFEqual($0, candidate) }) == true
            {
                // The standard close control addresses its owning window.
                // A document responder-chain press can be prepared separately.
                result.documentEvidence = .windowClose(fixed.window)
            } else {
                result.documentEvidence = .standard(
                    NativeDocumentContext(application: fixed.application, window: fixed.window))
            }
            return result
        }

        @MainActor func documentPreparation(_ action: String) throws -> NativeActionDocumentPolicy.Preparation {
            NativeActionDocumentPolicy.preparation(
                action: action, exactStandardWindow: document != nil,
                otherDocument: try action == kAXPressAction && document?.focus() == .other)
        }

        func requireWindowClosePress(relationChecked: Bool = false) throws {
            let closeControl = relationChecked ? windowCloseCandidate : windowCloseOwner
            guard closeControl != nil, NativeAction.matches(actions, name: kAXPressAction, description: nil) else {
                throw DriverError("the original window close control changed", code: .staleTarget)
            }
            guard permitsAction(kAXPressAction) else {
                throw DriverError("the original window close control is disabled", code: .inputUnavailable)
            }
        }
    }

    func nativeActionFacts(_ ref: String, explicitRequest: String? = nil) throws -> ActionFacts {
        guard let target = registry.target(ref) else {
            throw DriverError("element reference expired", code: .staleTarget)
        }
        try BackgroundTarget(target.application).validate()
        try inspection.validateTargetIdentity(target)
        let role = inspection.attribute(target.element, kAXRoleAttribute) as? String
        let actions: [NativeAction.Item]?
        if let explicitRequest {
            actions = try explicitAction(target.element, request: explicitRequest).map { [$0] } ?? []
        } else {
            actions = try declaredActions(target.element)
        }
        let explicitRaise = explicitRequest != nil && actions?.first?.name == kAXRaiseAction
        let actionRole = explicitRaise ? role ?? target.role : role
        var facts = ActionFacts(
            role: actionRole, actions: actions,
            enabled: AXAccess.enabled(target.element),
            applicationMenuContext: registry.isApplicationMenuScope(target.scope, owner: target.application),
            foreground: BackgroundTarget(target.application).isForeground)
        if explicitRaise, actionRole == kAXWindowRole {
            facts.windowRaiseObservation = {
                let owner = target.application.processIdentifier
                let mapped = BackgroundEvents.readNativeWindowID(target.element)
                let original = mapped.status == 0 && mapped.id != kCGNullWindowID ? mapped.id : nil
                let front = NSWorkspace.shared.frontmostApplication?.processIdentifier
                let focused = front == owner ? NativeForegroundWindow.focused(owner) : nil
                let order = NativeWindowOrder.snapshot()
                let evidence = NativeWindowOrder.RaiseObservation(
                    owner: owner, original: original, frontOwner: NSWorkspace.shared.frontmostApplication?.processIdentifier,
                    focused: focused?.id, sameFocusedObject: focused.map { CFEqual(target.element, $0.element) } ?? false,
                    windows: order)
                diagnose(["kind": "native_window_raise_observation", "pid": owner,
                          "targetWindowID": original as Any? ?? NSNull(), "mappingStatus": mapped.status as Any? ?? NSNull(),
                          "frontPID": evidence.frontOwner as Any? ?? NSNull(), "focusedWindowID": focused?.id as Any? ?? NSNull(),
                          "sameFocusedObject": evidence.sameFocusedObject, "rank": evidence.rank as Any? ?? NSNull(),
                          "firstWindowID": order?.first?.id as Any? ?? NSNull(), "firstPID": order?.first?.pid as Any? ?? NSNull(),
                          "result": evidence.refusal ?? "confirmed"])
                return evidence
            }
        } else if explicitRaise, actionRole?.isEmpty != false || actionRole == kAXUnknownRole {
            throw DriverError("cannot establish whether the declared AXRaise raises a window", code: .inputUnavailable)
        }
        if explicitRequest == nil, role == kAXMenuItemRole || role == kAXMenuBarItemRole,
           actions?.contains(where: { $0.name == "AXPick" || $0.name == kAXPressAction }) == true {
            facts.submenu = { NativeMenuCommandPolicy.hasSubmenu(target.element) }
        }
        if NativeQtPopupOpener.roles.contains(role ?? "") {
            let openerActions = try explicitRequest == nil ? actions : declaredActions(target.element)
            facts.qtPopupOpener = NativeQtPopupOpener.query(
                opener: target.element, role: role, actions: openerActions, process: target.application.processIdentifier)
        }
        // AXPress can resolve a nil-target AppKit action through the key/main
        // document, even though the AX object itself is addressed exactly.
        // Other explicit actions retain their independent object semantics.
        if explicitRequest != nil && actions?.first?.name != kAXPressAction { return facts }
        if !facts.applicationMenuContext, actions?.contains(where: { $0.name == kAXPressAction }) == true {
            facts.displayFieldPress = try NativeDisplayField.sample(
                target.element, role: role, enabled: facts.enabled, declaredPress: true)
            facts.tabGroup = NativeToggleClickPolicy.tabGroup(of: target.element, role: role)
            if explicitRequest == nil, role == kAXButtonRole,
                inspection.attribute(target.element, kAXSubroleAttribute) as? String == kAXCloseButtonSubrole
            {
                facts.windowCloseCandidate = target.element
            }
        }
        // A dialog can be published under both its parent document and its
        // own AXWindow. Its button still dispatches to the dialog. Selecting
        // the parent as a document prerequisite steals that receiver.
        if role == kAXButtonRole, facts.windowCloseCandidate == nil,
            !facts.applicationMenuContext, facts.ordinaryClickAction == kAXPressAction,
            let dialog = AXAccess.element(target.element, kAXWindowAttribute),
            NativeApplicationContextUnit.isDialog(dialog),
            let id = BackgroundEvents.nativeWindowID(dialog),
            id != 0, BackgroundEvents.nativeWindowID(target.element) == id,
            BackgroundEvents.accessibilityProcessID(dialog) == target.application.processIdentifier {
            facts.dialogContext = NativeApplicationContextUnit(
                application: target.application, commandWindow: id, use: .dialog(dialog))
        }
        facts.observeDocument(target.observedInteractionSurface, application: target.application) {
            guard let parent = target.ancestors.last else { return false }
            if let last = target.context.last, let node = last.native.element, CFEqual(node, parent),
                let known = last.identity.attributes[kAXRoleAttribute], known != kAXComboBoxRole { return false }
            return NativeComboListChoice.isDisclosure(
                target.element, parent: parent, same: CFEqual,
                role: { inspection.attribute($0, kAXRoleAttribute) as? String },
                expanded: { inspection.attribute($0, kAXExpandedAttribute) as? Bool },
                owner: { AXAccess.element($0, kAXParentAttribute) },
                children: { AXAccess.elements($0, kAXChildrenAttribute, limit: 16) })
        }
        if role == kAXMenuItemRole {
            let path = target.ancestors, pid = target.application.processIdentifier
            facts.buttonMenu = {
                NativePopupClickPolicy.buttonMenu(
                    path, role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
                    popup: { NativeMenuSurfaces.mapping($0, pid: pid) })
            }
        }
        if explicitRequest != nil { return facts }
        if role == kAXTextFieldRole { facts.choiceAncestors = target.ancestors }
        facts.clippedTextPress = NativeClippedTextPress.sample(target.element, role: role, actions: actions)
        facts.focusWritable = AXAccess.writable(target.element, kAXFocusedAttribute).value == true
        // Qt owns its two-path popup proof. A nil generic nested surface is
        // not absence of the original window in the retained observation path.
        facts.qtComboChoice = try NativeQtComboChoice.query(
            element: target.element, role: role, observedWindow: target.observedInteractionSurface,
            ancestors: target.ancestors, pid: target.application.processIdentifier)
        if let context = target.popupOwner, context.matchesForwardPath(target.ancestors, same: { CFEqual($0, $1) }),
            let observed = target.observedInteractionSurface,
            CFEqual(observed, context.popup)
        {
            facts.popupContext = context
            if role == "AXStaticText" || context.kind == .submenu {
                try RequestDiagnostics.checkCancellation()
                facts.popupElementWindowID = BackgroundEvents.nativeWindowID(target.element)
                try RequestDiagnostics.checkCancellation()
            }
        }
        return facts
    }

    private func validateNativeAction(
        _ ref: String, action: String, description: String?, explicitRequest: String?,
        requirement: NativeClickContract.ActionRequirement?
    ) throws -> (target: Target, facts: ActionFacts, background: BackgroundTarget) {
        let target = try inputTarget(ref)
        let facts = try nativeActionFacts(ref, explicitRequest: explicitRequest)
        guard !facts.applicationMenuContext else {
            throw DriverError(
                "application menu actions require the menu-context preparation unit", code: .inputUnavailable)
        }
        let matches =
            explicitRequest != nil
            ? facts.actions?.count == 1 && facts.actions?.first?.name == action
            : NativeAction.matches(facts.actions, name: action, description: description)
        guard matches else {
            throw DriverError("the selected native action is no longer declared", code: .inputUnavailable)
        }
        // A provider role can change after route selection. A real window is
        // handled by observation before preparation; never send it AXRaise here.
        guard facts.windowRaiseObservation == nil else {
            throw DriverError("an addressed action cannot raise a window over the user's window", code: .inputUnavailable)
        }
        let background = BackgroundTarget(target.application)
        guard facts.permitsAction(action) else { throw DriverError("element is disabled", code: .inputUnavailable) }
        switch requirement {
        case .ordinaryElementClick:
            guard facts.ordinaryClickAction == action else {
                throw NativeRouteUnavailable(description: "the control no longer declares the selected primary click")
            }
        case .exposedTextRow(let row):
            guard action == kAXPressAction, CFEqual(target.element, row.element), row.exposure() == true else {
                throw DriverError("the original selectable row is no longer exposed for AXPress", code: .inputUnavailable)
            }
        case .displayField:
            guard facts.permitsDisplayFieldClick(action) else {
                throw DriverError(
                    "the original display field no longer offers an editor-opening press", code: .inputUnavailable)
            }
        case .tabGroup(let original):
            guard action == kAXPressAction, let current = facts.tabGroup, CFEqual(current, original) else {
                throw DriverError(
                    "the original tab no longer belongs to its enabled tab group", code: .inputUnavailable)
            }
        case .windowCloseButton:
            guard action == kAXPressAction, facts.windowCloseCandidate != nil else {
                throw DriverError("the original window close control changed", code: .staleTarget)
            }
        case nil: break
        }
        try inspection.validateTargetIdentity(target)
        try background.validate(input: true)
        try RequestDiagnostics.checkCancellation()
        return (target, facts, background)
    }

    func executeNativeAction(
        _ ref: String, action: String, description: String?, explicitRequest: String? = nil,
        requirement: NativeClickContract.ActionRequirement? = nil, diagnosticWindow: CGWindowID? = nil,
        onDispatch: @MainActor () throws -> Void, onReturned: @MainActor () -> Void = {}
    ) throws {
        let (target, facts, background) = try validateNativeAction(
            ref, action: action, description: description, explicitRequest: explicitRequest, requirement: requirement)
        let before =
            [kAXCheckBoxRole, kAXRadioButtonRole].contains(facts.role ?? "") && action == kAXPressAction
            ? NativeTogglePress.value(inspection.attribute(target.element, kAXValueAttribute)) : nil
        try onDispatch()  // Final window guard and barrier BEFORE the native call.
        var called = false
        let status = AXMessaging.performAction(
            target.element, action as CFString, window: diagnosticWindow, onCall: { called = true })
        if called { onReturned() }
        guard status == .success else {
            if called, requirement == nil || requirement == .ordinaryElementClick, NativeTogglePress.mayConfirm(status),
                NativeTogglePress.canObserve(action: action, role: facts.role, before: before), let role = facts.role,
                let before
            {
                throw NativeTogglePress.Unconfirmed(role: role, before: before, status: status) { [inspection] in
                    try inspection.validateTargetIdentity(target)
                    try background.validate(input: true)
                    // A control may disable itself after handling the press.
                    // Readback needs its identity and role, not input readiness.
                    guard inspection.attribute(target.element, kAXRoleAttribute) as? String == role else { return nil }
                    return NativeTogglePress.value(inspection.attribute(target.element, kAXValueAttribute))
                }
            }
            throw Self.unknownActionResult(
                status, invokedMenuOpen: called && action == kAXShowMenuAction && explicitRequest == nil)
        }
    }

    func executePendingMenuOpen(
        _ ref: String, onDispatch: NativeUnitBoundary.Dispatch, onReturned: @MainActor () -> Void,
        whilePending: @MainActor (_ isPending: @escaping @MainActor () -> Bool) async -> Void
    ) async throws {
        let target = try inputTarget(ref)
        let (status, called) = try await AXMessaging.performPendingMenuAction(
            target.element, validate: {
                let (current, _, _) = try validateNativeAction(
                    ref, action: kAXShowMenuAction, description: nil, explicitRequest: nil, requirement: nil)
                guard CFEqual(target.element, current.element) else {
                    throw DriverError("the original menu opener changed before dispatch", code: .staleTarget)
                }
            }, beforeCall: onDispatch, whilePending: whilePending)
        guard called else { throw NativeRouteUnavailable(description: "The native menu action was not started.") }
        onReturned()
        guard status == .success else { throw Self.unknownActionResult(status, invokedMenuOpen: true) }
    }

    private static func unknownActionResult(_ status: AXError, invokedMenuOpen: Bool) -> DriverError {
        DriverError(
            "native action returned AX error \(status.rawValue); effect unknown, not retried",
            code: .executionUnknown, effect: .possible,
            nativeMenuOpenStatus: invokedMenuOpen && status == .cannotComplete ? status : nil)
    }
}
