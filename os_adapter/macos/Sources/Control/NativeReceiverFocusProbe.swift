// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Local evidence for waiting on one accepted element focus request. A
/// successful probe means only that the old receiver is still present.
@MainActor struct NativeReceiverFocusProbe {
    let root: AXUIElement
    let window: AXUIElement
    let previous: AXUIElement
    let field: AXUIElement

    /// A slow or missing answer is distinct from seeing another receiver.
    func unchanged() throws -> Bool? {
        let sample = RequestDiagnostics.metrics?.start(.receiverProbe)
        defer { sample?.end() }
        let end = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.025)
        func sampleFact(_ node: AXUIElement, _ fact: () -> Bool?) throws -> Bool? {
            // Even a late answer can reveal a real transition. Never let
            // another sample undo it after the short read expires.
            var changed = false
            let result = try AXMessaging.read(node, until: end) {
                let matches = fact()
                changed = matches == false
                return matches
            }
            return changed ? false : result
        }
        func matches(_ name: String, _ expected: AXUIElement) throws -> Bool? {
            try sampleFact(root) { AXAccess.element(root, name).map { CFEqual($0, expected) } }
        }
        let active = try sampleFact(root) { AXAccess.read(root, kAXFrontmostAttribute).value as? Bool }
        guard active == true else { return active }
        let sameWindow = try matches(kAXFocusedWindowAttribute, window)
        guard sameWindow == true else { return sameWindow }
        let sameReceiver = try matches(kAXFocusedUIElementAttribute, previous)
        guard sameReceiver == true else { return sameReceiver }
        let focused = try sampleFact(previous) { AXAccess.read(previous, kAXFocusedAttribute).value as? Bool }
        guard focused == true else { return focused }
        return try sampleFact(field) { (AXAccess.read(field, kAXFocusedAttribute).value as? Bool).map { !$0 } }
    }

    /// Compare what the user could see after the first missed focus check
    /// and just before changing routes. No editing or press capability is
    /// inferred from an unchanged view.
    struct EditorState: Equatable {
        let value: String?
        let selection: NativeTextSelection
    }

    static func editorState(_ field: (String) -> AXRead<CFTypeRef>) -> EditorState? {
        guard
            let entry = NativeKeyboardTextEntry.read(
                role: field(kAXRoleAttribute).value as? String, enabled: field(kAXEnabledAttribute), field: field),
            NativeKeyboardTextEntry.permitsContentRead(field), NativeDocumentTextEdit.unmarked(field)
        else { return nil }
        let count: Int?
        switch field(kAXNumberOfCharactersAttribute) {
        case .value(let raw):
            guard let size = NativeTextSelection.characterCount(raw) else { return nil }
            count = size
        case .unsupported, .unavailable(.noValue): count = nil
        default: return nil
        }
        // Never materialize a document just to decide how long to wait.
        var value: String?
        if entry.role != kAXTextAreaRole, (count ?? 0) <= NativeKeyboardTextEntry.observationLimit {
            switch field(kAXValueAttribute) {
            case .value(let raw):
                guard let text = raw as? String, count == nil || count == text.utf16.count else { return nil }
                value = text
            case .unsupported, .unavailable(.noValue): break
            default: return nil
            }
        }
        guard let size = count ?? value?.utf16.count,
            let selection = NativeTextSelection.readRanges(textUTF16Count: size, field), selection.contiguous,
            value != nil || selection.location != nil
        else { return nil }
        return EditorState(value: value, selection: selection)
    }

    func editorState() throws -> EditorState? {
        try RequestDiagnostics.checkCancellation()
        let result = AXMessaging.sample(for: 0.025) { Self.editorState { AXAccess.read(field, $0) } }
        try RequestDiagnostics.checkCancellation()
        return result
    }
}
