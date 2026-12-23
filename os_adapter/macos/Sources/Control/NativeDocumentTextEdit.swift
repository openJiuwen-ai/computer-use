// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import UniformTypeIdentifiers

/// A native document owns a selection even while another window in its
/// process receives keystrokes. Asking it to become key would redirect the
/// user's input. A writable AXValue or an advertised range parameter alone
/// do not establish a document edit (including normal undo and saving).
@MainActor enum NativeDocumentTextEdit {
    struct Contract: Equatable {
        let pid: pid_t
        let window: AXUIElement
        let editor: AXUIElement
        let replace: Bool

        static func == (lhs: Self, rhs: Self) -> Bool {
            lhs.pid == rhs.pid && lhs.replace == rhs.replace && CFEqual(lhs.window, rhs.window)
                && CFEqual(lhs.editor, rhs.editor)
        }
    }

    static func plainDocument(_ document: String?) -> Bool {
        guard let document, let url = URL(string: document), url.isFileURL,
            let type = UTType(filenameExtension: url.pathExtension)
        else { return false }
        return type.conforms(to: .plainText)
    }

    private static func acceptsRange(_ field: AXRead<CFTypeRef>, test: (CFRange) -> Bool) -> Bool {
        switch field {
        case .unsupported, .unavailable(.noValue): return true
        case .value(let raw):
            var range = CFRange()
            return CFGetTypeID(raw) == AXValueGetTypeID()
                && AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range) && test(range)
        default: return false
        }
    }

    static func unmarked(_ field: (String) -> AXRead<CFTypeRef>) -> Bool {
        acceptsRange(field("AXTextInputMarkedRange"), test: { $0.length == 0 })
    }

    /// A numeric selection in a split text view can cover just one fragment.
    /// Do not take over marked text or treat that fragment as a whole document.
    /// No AXValue materialization is needed, even for a large document.
    static func selection(_ field: (String) -> AXRead<CFTypeRef>, wholeDocument: Bool = false) -> NativeTextSelection? {
        guard unmarked(field) else { return nil }
        let shared = wholeDocument ? field(kAXSharedCharacterRangeAttribute) : .unsupported
        guard let sample = NativeTextSelection.readBeforeRanges(field, allowValueFallback: false), sample.contiguous,
            sample.location != nil, sample.length != nil,
            acceptsRange(shared, test: { $0.location == 0 && $0.length == sample.count })
        else { return nil }
        return sample
    }

    static func editableSelection(
        replace: Bool, field: (String) -> AXRead<CFTypeRef>, writable: (String) -> AXRead<Bool>
    ) -> NativeTextSelection? {
        guard
            NativeKeyboardTextEntry.read(
                role: field(kAXRoleAttribute).value as? String, enabled: field(kAXEnabledAttribute), field: field)?.role
                == kAXTextAreaRole, writable(kAXSelectedTextAttribute).value == true,
            let current = selection(field, wholeDocument: replace),
            !replace || current.full || writable(kAXSelectedTextRangeAttribute).value == true
        else { return nil }
        return current
    }

    private static func selection(_ editor: AXUIElement, wholeDocument: Bool) -> NativeTextSelection? {
        selection({ AXAccess.read(editor, $0) }, wholeDocument: wholeDocument)
    }

    static func sample(_ unit: NativeKeyboardUnit, replace: Bool) throws -> Contract? {
        let pid = unit.application.processIdentifier
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { return nil }
        // Unrelated foreground controls do not need a second focus read or
        // native window lookup. Only qualifying documents reach this check.
        return try editor(unit, replace: replace) {
            guard let sibling = NativeForegroundWindow.focused(pid), !CFEqual(sibling.element, unit.window),
                let siblingID = sibling.id, let id = BackgroundEvents.nativeWindowID(unit.window)
            else { return false }
            return id != siblingID
        }?.0
    }

    static func editor(_ unit: NativeKeyboardUnit, replace: Bool, whenDocument: () -> Bool = { true }) throws -> (
        Contract, NativeTextSelection
    )? {
        let pid = unit.application.processIdentifier
        guard unit.receiverRelation == nil, unit.cellEditor == nil,
            unit.element != nil || (unit.windowCommandScope && !replace),
            plainDocument(AXAccess.read(unit.window, kAXDocumentAttribute).value as? String), whenDocument(),
            AXAccess.read(unit.window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            let editor = try NativeKeyboardTitleActivation.documentEditor(
                unit.window, pid: pid, matching: unit.element),
            unit.element != nil
                || AXAccess.element(unit.window, kAXFocusedUIElementAttribute).map({
                    CFEqual($0, editor) || CFEqual($0, unit.window)
                }) ?? true,
            let current = editableSelection(
                replace: replace, field: { AXAccess.read(editor, $0) }, writable: { AXAccess.writable(editor, $0) })
        else { return nil }
        return (Contract(pid: pid, window: unit.window, editor: editor, replace: replace), current)
    }

    static func route(_ context: NativeRouteContext, expected: Contract) throws -> SelectedNativeRoute {
        let command = context.command, contract = context.resolved.contract, operation = context.operation
        let request = try NativeObjectIntent(
            unit: command.kind, kind: operation.intent, parameters: operation.request.parameters)
        guard command.kind == "native_text_edit", operation.intent == (expected.replace ? "replace" : "insert"),
            contract.actuator == nil, contract.receiver == nil, contract.within.isEmpty,
            contract.node == operation.target["node"] as? String, !(command.target["capture"] is String),
            let text = request.value
        else { throw DriverError("addressed document edit contract mismatch", code: .invalidRequest) }
        let unit = try context.access.units.keyboardUnit(.live(command.target), actuator: nil, receiver: nil)
        let receipt = context.receipt, boundary = context.boundary
        return .dispatch {
            try validateText(text)
            try BackgroundTarget(unit.application).validate(input: true)
            try boundary.checkConditions()
            do {
                // The sibling key window motivated the choice. It is not a
                // dependency of a write addressed to the original text object.
                guard let (current, before) = try Self.editor(unit, replace: expected.replace), current == expected
                else { throw NativeRouteUnavailable(description: "the original document editor is unavailable") }
                let editor = current.editor
                let satisfied = try deliver(
                    before: before, replace: current.replace, text: text,
                    selectAll: {
                        try NativeReplacementUnit(element: editor).selectRange(
                            count: before.count, check: {
                                guard selection(editor, wholeDocument: true)?.count == before.count else {
                                    throw NativeRouteUnavailable(description: "document extent changed before selection")
                                }
                            }, onDispatch: boundary.markDispatchCheckingReceiver, onPosted: receipt.recordAccepted)
                    },
                    write: { selected in
                        try NativeSelectedTextUnit.write(
                            text, into: editor, check: {
                                // A full selection may itself change the document.
                                // Do not follow a replacement editor or stale extent.
                                let live: NativeTextSelection?
                                if selected {
                                    let now = try Self.editor(unit, replace: true)
                                    live = now?.0 == expected ? now?.1 : nil
                                } else {
                                    live = selection(editor, wholeDocument: current.replace)
                                }
                                try requireSelection(live, replace: current.replace, selected: selected)
                            }, onDispatch: { final in
                                if selected {
                                    try boundary.checkConditions()
                                    try boundary.checkSelection()
                                }
                                try boundary.markDispatchCheckingReceiver(final)
                            }, onPosted: receipt.recordAccepted)
                    })
                receipt.detail =
                    satisfied
                    ? "This edit required no input." : "Dispatched a selected-text edit to the original document."
                if satisfied { receipt.confirmation = "confirmed" }
                return satisfied
            } catch let unavailable as NativeRouteUnavailable {
                if receipt.dispatch == "notDispatched" { operation.recordAddressedRangeEditRefusal() }
                throw unavailable
            }
        }
    }

    static func requireSelection(_ current: NativeTextSelection?, replace: Bool, selected: Bool) throws {
        guard let current, !replace || current.full else {
            if selected {
                throw DriverError(
                    "The document selection changed. No replacement text was sent.", code: .inputUnavailable,
                    effect: .possible)
            }
            throw NativeRouteUnavailable(description: "document selection is unavailable")
        }
    }

    /// Never reselect or send a second copy after either setter may have run.
    static func deliver(
        before: NativeTextSelection, replace: Bool, text: String, selectAll: () throws -> Void,
        write: (_ selected: Bool) throws -> Void
    ) throws -> Bool {
        if text.isEmpty, !replace || before.count == 0 { return true }
        let select = replace && !before.full
        if select { try selectAll() }
        try write(select)
        return false
    }
}
