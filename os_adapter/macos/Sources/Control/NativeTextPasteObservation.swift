// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A completed paste in a concrete native text control can be observed without
/// choosing or changing a keyboard receiver. Only the regular command edits.
@MainActor struct NativeTextPasteObservation {
    enum Evidence { case wholeValue, editedRange }
    enum EditorScope { case document, field }

    struct Change {
        let value: String
        let caret: Int
        let count: Int
        let range: CFRange?
        var evidence: Evidence { range == nil ? .wholeValue : .editedRange }

        init?(before: String, selection: NativeTextSelection, text: String) {
            guard !text.isEmpty, selection.contiguous, selection.count == before.utf16.count,
                let start = selection.location, let length = selection.length, start >= 0, length >= 0,
                start <= selection.count, length <= selection.count - start
            else { return nil }
            let original = before as NSString
            func boundary(_ offset: Int) -> Bool {
                offset == original.length || !(0xdc00...0xdfff).contains(original.character(at: offset))
            }
            guard boundary(start), boundary(start + length) else { return nil }
            let result = original.replacingCharacters(in: NSRange(location: start, length: length), with: text)
            guard !before.utf16.elementsEqual(result.utf16) else { return nil }
            value = result
            caret = start + text.utf16.count
            count = result.utf16.count
            range = nil
        }

        /// Translate a bounded edit to and from document UTF-16 offsets.
        /// An unchanged replacement cannot distinguish a paste from a
        /// selection collapse. It keeps the ordinary clipboard handoff.
        init?(paste text: String, selection: NativeTextSelection, readRange: (CFRange) -> CFTypeRef?) {
            let size = text.utf16.count
            guard size > 0, size <= 4096, selection.contiguous,
                let offset = selection.location, offset >= 0, offset <= selection.count,
                let replaced = selection.length, replaced >= 0, replaced <= 4096,
                replaced <= selection.count - offset, selection.count - replaced <= Int.max - size
            else { return nil }
            let left = min(32, offset)
            let right = min(32, selection.count - offset - replaced)
            let before = CFRange(location: offset - left, length: left + replaced + right)
            guard let context = decode(readRange(before), range: before, contextIn: selection.count),
                let edit = Change(before: context.value, selection: .init(
                    count: context.value.utf16.count, location: offset - context.location, length: replaced), text: text)
            else { return nil }
            value = edit.value
            caret = offset + size
            count = selection.count - replaced + size
            range = CFRange(location: context.location, length: edit.count)
        }

        func matches(_ literal: String, selection: NativeTextSelection) -> Bool {
            selection == NativeTextSelection(count: count, location: caret, length: 0)
                && literal.utf16.elementsEqual(value.utf16)
        }
    }

    let pid: pid_t
    let window: AXUIElement
    let editor: AXUIElement
    let change: Change
    let scope: EditorScope

    /// A form field can be a direct window child. Only an actual text area
    /// can use the standalone document's response and focus semantics.
    static func editorScope(
        _ receiver: AXUIElement, role: String, in window: AXUIElement, pid: pid_t,
        directlyFocused: @autoclosure () -> Bool, query: NativeKeyboardTitleActivation.Query = .init()
    ) throws -> EditorScope? {
        if role == kAXTextAreaRole,
            try NativeKeyboardTitleActivation.documentEditor(window, pid: pid, matching: receiver, query: query) != nil
        {
            return .document
        }
        guard directlyFocused(), query.actualPID(receiver) == pid,
            query.element(receiver, kAXWindowAttribute).map({ CFEqual($0, window) }) == true
        else { return nil }
        return .field
    }

    static func capture(_ unit: NativeKeyboardUnit, receiver: AXUIElement, text: String) throws -> Self? {
        // Reading a local editor is optional. This evidence is only
        // for handback, never authority for an edit or a change of receiver.
        let pid = unit.application.processIdentifier
        var scope: EditorScope?
        guard unit.receiverRelation == nil, unit.cellEditor == nil,
            unit.element.map({ CFEqual($0, receiver) }) ?? unit.windowCommandScope,
            let change = try baseline(
                text,
                isEditor: { role in
                    scope = try editorScope(
                        receiver, role: role, in: unit.window, pid: pid,
                        directlyFocused: (unit.element == nil || unit.originalAddressedElement)
                            && AXAccess.read(receiver, kAXFocusedAttribute).value as? Bool == true)
                    return scope != nil
                }, field: { AXAccess.read(receiver, $0) }, readRange: { string(receiver, range: $0) }), let scope
        else { return nil }
        return Self(pid: pid, window: unit.window, editor: receiver, change: change, scope: scope)
    }

    static func literal(_ field: (String) -> AXRead<CFTypeRef>) -> String? {
        NativeKeyboardTextEntry.permitsContentRead(field) ? field(kAXValueAttribute).value as? String : nil
    }

    /// The fixed context can split a pair at an artificial edge. Narrow
    /// that edge by one unit only on the initial read. Never repair or trim
    /// a document endpoint, the selected text or the post-paste evidence.
    nonisolated static func decode(
        _ raw: CFTypeRef?, range: CFRange, contextIn count: Int? = nil
    ) -> (value: String, location: Int)? {
        guard let raw, CFGetTypeID(raw) == CFStringGetTypeID(), range.length > 0 else { return nil }
        let value = unsafeDowncast(raw, to: CFString.self)
        guard CFStringGetLength(value) == range.length else { return nil }
        var units = [UInt16](repeating: 0, count: range.length)
        CFStringGetCharacters(value, CFRange(location: 0, length: range.length), &units)
        var slice = units[...]
        if let count {
            if range.location > 0, (0xdc00...0xdfff).contains(units[0]) { slice = slice.dropFirst() }
            if range.length < count - range.location, (0xd800...0xdbff).contains(units[range.length - 1]) {
                slice = slice.dropLast()
            }
        }
        let text = String(decoding: slice, as: UTF16.self)
        guard !slice.isEmpty, text.utf16.elementsEqual(slice) else { return nil }
        return (text, range.location + slice.startIndex)
    }

    private static func string(_ receiver: AXUIElement, range: CFRange) -> CFTypeRef? {
        AXMessaging.optionalObservation(receiver, unavailable: nil) {
            var range = range
            guard let parameter = AXValueCreate(.cfRange, &range) else { return nil }
            var value: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(
                receiver, kAXStringForRangeParameterizedAttribute as CFString, parameter, &value) == .success
            else { return nil }
            return value
        }
    }

    private static func wholeExtent(_ count: Int, _ field: (String) -> AXRead<CFTypeRef>) -> Bool {
        guard let raw = field(kAXSharedCharacterRangeAttribute).value,
            CFGetTypeID(raw) == AXValueGetTypeID() else { return false }
        var range = CFRange()
        return AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range)
            && range.location == 0 && range.length == count
    }

    static func baseline(
        _ text: String, isEditor: (String) throws -> Bool, field: (String) -> AXRead<CFTypeRef>,
        readRange: (CFRange) -> CFTypeRef? = { _ in nil }
    ) rethrows -> Change? {
        let limit = NativeKeyboardTextEntry.observationLimit
        guard !text.isEmpty, text.utf16.count <= limit else { return nil }
        return try AXMessaging.sample(for: PasteboardTransaction.pollInterval) {
            // Qualify a local editor with an unmarked, contiguous selection
            // before reading any value. A value getter can move the caret,
            // so use the range sampled after the read for the predicted edit.
            // The keyboard performs the edit. Observing the resulting text
            // and caret needs no AXSelectedText setter.
            guard
                let entry = NativeKeyboardTextEntry.read(
                    role: field(kAXRoleAttribute).value as? String, enabled: field(kAXEnabledAttribute), field: field),
                try isEditor(entry.role), field(kAXRoleAttribute).value as? String == entry.role,
                let initial = NativeDocumentTextEdit.selection(field)
            else { return nil }
            if initial.count > limit {
                // A large document must never be copied just to shorten a
                // clipboard lease. Preserve ordinary handoff on missing data.
                guard entry.role == kAXTextAreaRole, wholeExtent(initial.count, field),
                    NativeKeyboardTextEntry.permitsContentRead(field),
                    let edit = Change(paste: text, selection: initial, readRange: readRange),
                    NativeDocumentTextEdit.selection(field) == initial
                else { return nil }
                return edit
            }
            guard let before = literal(field), let selection = NativeDocumentTextEdit.selection(field),
                selection.count == initial.count
            else { return nil }
            return Change(before: before, selection: selection, text: text)
        }
    }

    /// An interrupted V can skip the ordinary release observation. At EOF
    /// the only remaining consumer is cleanup of a borrowed local window.
    /// Inspect once after the existing handoff, never poll or send input.
    static func observedBeforeReturn(
        alreadyObserved: Bool, mainKeyPosted: Bool, restoration: PasteboardTransaction.RestoreResult,
        borrowed: Bool, inspect: () -> Bool
    ) -> Bool {
        if alreadyObserved { return true }
        guard borrowed, mainKeyPosted, restoration == .restored || restoration == .unchanged,
            RequestDiagnostics.lifetime?.disconnected == true else { return false }
        let now = ProcessInfo.processInfo.systemUptime
        let limit = min(now + 0.05, RequestDiagnostics.deadline ?? .infinity,
                        RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity)
        guard now < limit else { return false }
        let budget = ObservationBudget(deadline: limit, startedAt: now, boundsAXReads: true)
        return RequestDiagnostics.$observationBudget.withValue(budget) {
            inspect() && budget.canCollect()
        }
    }

    func observed(in receiver: AXUIElement?) -> Bool {
        guard (try? RequestDiagnostics.checkCancellation()) != nil else { return false }
        return matchesEdit(in: receiver)
    }

    func matchesEdit(in receiver: AXUIElement?) -> Bool {
        guard let receiver, CFEqual(receiver, editor),
            BackgroundEvents.accessibilityProcessID(receiver) == pid else { return false }
        return Self.observed(change, field: { AXAccess.read(receiver, $0) }, sameWindow: {
            AXAccess.element(receiver, kAXWindowAttribute).map { CFEqual($0, window) } == true
        }, readRange: { Self.string(receiver, range: $0) })
    }

    static func observed(
        _ change: Change, field: (String) -> AXRead<CFTypeRef>, sameWindow: () -> Bool, readRange: (CFRange) -> CFTypeRef?
    ) -> Bool {
        // Cheap negative for delayed consumers. Reading text can move the
        // selection. Always read the live caret again after the text.
        guard let count = field(kAXNumberOfCharactersAttribute).value as? NSNumber,
            count.intValue == change.count, sameWindow() else { return false }
        let content: String?
        if let range = change.range {
            guard wholeExtent(change.count, field), NativeKeyboardTextEntry.permitsContentRead(field) else {
                return false
            }
            content = decode(readRange(range), range: range)?.value
        } else {
            content = literal(field)
        }
        guard let content, let selection = NativeDocumentTextEdit.selection(field),
            change.matches(content, selection: selection)
        else { return false }
        return sameWindow()
    }
}
