// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Darwin

/// Retain the original keyboard owner for one native primitive. Exact focus
/// can be supplemented by a typed cell-editor proof or that owner's explicitly
/// related popup active item. The registry owns cross-call editor association;
/// this primitive's continuity never transfers the semantic owner.
@MainActor struct NativeReceiverContinuity {
    struct Lost: ClassifiedFailure, CustomStringConvertible {
        let description: String
        let code: FailureCode
    }

    private var focus: AXUIElement?
    private let window: AXUIElement
    var hasConcreteReceiver: Bool { focus != nil }

    init?(element: AXUIElement?, window: AXUIElement, state: NativeReceiverSnapshot) {
        guard element == nil || CFEqual(element!, window) else { return nil }
        // Some providers expose only the window as AXFocusedUIElement. That
        // proves no control identity beyond the unit's existing window guard;
        // the first character may legitimately instantiate an editor.
        focus = state.focus.flatMap { CFEqual($0, window) ? nil : $0 }
        self.window = state.window ?? window
    }

    func diagnosePasteVisibilityLoss(
        _ state: NativeReceiverSnapshot, pid: pid_t, windowCommandScope: Bool,
        hasElement: Bool, originalAddressedElement: Bool, code: FailureCode
    ) {
        func receiver(_ element: AXUIElement?) -> [String: Any] {
            guard let element else { return ["present": false] }
            var fields: [String: Any] = ["present": true]
            fields["role"] = AXAccess.read(element, kAXRoleAttribute).value as? String
            fields["focused"] = AXAccess.read(element, kAXFocusedAttribute).value as? Bool
            fields["processMatches"] = BackgroundEvents.accessibilityProcessID(element).map { $0 == pid }
            fields["windowMatches"] = CFEqual(element, window) ? true
                : AXAccess.element(element, kAXWindowAttribute).map { CFEqual($0, window) }
            fields["chromeNodeID"] = NativeProviderTextValueEvidence.nodeID(
                AXAccess.read(element, "ChromeAXNodeId").value as? String)
            var attributes: CFArray?
            if AXUIElementCopyAttributeNames(element, &attributes) == .success, let names = attributes as? [String] {
                fields["selectedTextSupported"] = names.contains(kAXSelectedTextAttribute)
            }
            return fields
        }
        var fields: [String: Any] = [
            "kind": "paste_visibility_receiver_lost",
            "monotonicNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW),
            "code": code.rawValue,
            "retained": receiver(focus), "current": receiver(state.focus),
            "windowCommandScope": windowCommandScope, "hasElement": hasElement,
            "originalAddressedElement": originalAddressedElement,
        ]
        fields["rawLocalFocus"] = state.rawLocalFocus
        diagnose(fields)
    }

    /// Sharing can publish the editable receiver behind the window's
    /// structural focus projection. Bind it to the document's caret or the
    /// retained container's own descendant. Call only before the paste transaction.
    mutating func resolveSharedPasteFocus(
        _ state: NativeReceiverSnapshot, mapping: WindowGeometry.WindowMapping
    ) -> Bool {
        guard !state.foreground, state.localReceiverWindowID == mapping.id,
            state.rawLocalFocus == true, let focus, let editor = state.focus,
            state.rawFocus.map({ CFEqual($0, editor) }) == true,
            state.relatedEditor == nil,
            NativeKeyboardTextEntry.read(editor)?.isPlainTextControl == true, !CFEqual(focus, editor)
        else { return false }
        let role = AXAccess.read(focus, kAXRoleAttribute).value as? String
        let focused = AXAccess.read(focus, kAXFocusedAttribute).value as? Bool
        let editable: Bool?
        switch AXAccess.read(focus, "AXEditable") {
        case .unsupported, .unavailable(.noValue): editable = false
        case .value(let raw): editable = AXAccess.enabledValue(raw)
        default: editable = nil
        }
        let writable: Bool?
        switch AXAccess.writable(focus, kAXValueAttribute) {
        case .unsupported, .unavailable(.noValue): writable = false
        case .value(let value): writable = value
        default: writable = nil
        }
        var actions: CFArray?
        let actionNames = AXUIElementCopyActionNames(focus, &actions) == .success ? actions as? [String] : nil
        let resolved = Self.sharedPasteEditor(
            retained: focus, current: editor, retainedRole: role, retainedFocused: focused,
            retainedEditable: editable, retainedValueWritable: writable, retainedActions: actionNames,
            belongs: { node in
                BackgroundEvents.accessibilityProcessID(node) == mapping.pid
                    && AXAccess.element(node, kAXWindowAttribute).map { CFEqual($0, window) } == true
            },
            document: { BackgroundEvents.hostedWebArea($0, in: mapping, actual: mapping.pid) },
            ownsCaret: { document in
                switch AXAccess.read(document, NativeTextMarkerSelection.selectedAttribute) {
                case .value(let range):
                    return NativeChromiumPasteFocus.selectionOwner(in: document, range: range).map {
                        CFEqual($0, editor)
                    } == true
                case .unsupported, .unavailable(.noValue):
                    return state.ancestors.contains(where: { CFEqual($0, focus) })
                default: return false
                }
            })
        guard let resolved else { return false }
        self.focus = resolved
        return true
    }

    static func sharedPasteEditor<Node: Equatable>(
        retained: Node, current: Node, retainedRole: String?, retainedFocused: Bool?,
        retainedEditable: Bool?, retainedValueWritable: Bool?, retainedActions: [String]?, belongs: (Node) -> Bool,
        document: (Node) -> Node?, ownsCaret: (Node) -> Bool
    ) -> Node? {
        guard retainedRole == kAXGroupRole, retainedFocused == false,
            retainedEditable == false, retainedValueWritable == false,
            let retainedActions, retainedActions.allSatisfy({ [kAXShowMenuAction, "AXScrollToVisible"].contains($0) }),
            belongs(retained), belongs(current),
            let originalDocument = document(retained), document(current) == originalDocument, ownsCaret(originalDocument)
        else { return nil }
        return current
    }

    func validate(
        _ state: NativeReceiverSnapshot, ownedEditor: NativeCellEditorEvidence.OwnedEditor<AXUIElement>? = nil
    ) throws {
        // An initially unavailable AX receiver preserves the existing visual
        // window route. Never adopt a new object midway through this primitive.
        guard let focus else { return }
        guard let current = state.focus else {
            throw Lost(
                description: "the previously observed keyboard receiver is unavailable; remaining input was not sent",
                code: .inputUnavailable)
        }
        if CFEqual(current, focus) { return }
        if let ownedEditor, CFEqual(ownedEditor.owner, focus), CFEqual(ownedEditor.editor, current),
            CFEqual(ownedEditor.window, window)
        {
            return
        }
        guard try NativeReceiverRelation.ownsVirtualFocus(editor: focus, focused: current, window: window) else {
            // Keep the original editor even if its explicitly related popup
            // reports an active item. Unrelated siblings and new field editors
            // still cannot take over this input unit.
            throw Lost(
                description: "the keyboard receiver changed during this input; remaining input was not sent",
                code: .staleTarget)
        }
    }
}
