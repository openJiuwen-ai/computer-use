// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A sibling popup can leave its presenter key after a scalar has reached a
/// different editor. Select the original window again only at that same caret.
@MainActor struct NativeMenuTextContinuation {
    let editor: AXUIElement
    let window: AXUIElement
    let menu: NativePresentedMenu.Proof
    let value: String
    let caret: NativeTextSelection
    let desktop: NativeForegroundResponsibility.Snapshot

    static func capture(editor: AXUIElement?, window: AXUIElement, menu: NativePresentedMenu.Proof) -> Self? {
        guard let editor, !CFEqual(window, menu.document),
            AXAccess.element(editor, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            BackgroundEvents.accessibilityProcessID(editor) == menu.process.pid,
            let entry = NativeKeyboardTextEntry.read(editor), entry.isPlainTextControl,
            let value = AXAccess.read(editor, kAXValueAttribute).value as? String,
            let caret = entry.selection(editor), caret.location != nil, caret.length == 0
        else { return nil }
        let desktop = NativeForegroundResponsibility.desktopSnapshot()
        guard let front = desktop.foregroundPID, front != menu.process.pid else { return nil }
        return .init(editor: editor, window: window, menu: menu, value: value, caret: caret, desktop: desktop)
    }

    private func validatePosition() throws {
        let now = NativeForegroundResponsibility.desktopSnapshot()
        guard now.foregroundPID == desktop.foregroundPID, now.activity == desktop.activity,
            NativeProcessIdentity.read(menu.process.pid) == menu.process,
            AXAccess.element(editor, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            let current = AXAccess.read(editor, kAXValueAttribute).value as? String,
            current.utf16.elementsEqual(value.utf16), NativeKeyboardTextEntry.read(editor)?.selection(editor) == caret
        else { throw DriverError("the original editing position changed during menu tracking", code: .staleTarget) }
    }

    func resume(check: () throws -> Void, onPreparation: (String) -> Void) async throws {
        try check()
        try validatePosition()
        let application = AXUIElementCreateApplication(menu.process.pid)
        func focused() -> AXUIElement? { AXAccess.element(application, kAXFocusedUIElementAttribute) }
        guard let current = focused(), !CFEqual(current, editor),
            AXAccess.element(current, kAXWindowAttribute).map({ CFEqual($0, menu.document) }) == true,
            AXAccess.read(window, kAXMainAttribute).value as? Bool == false,
            AXAccess.read(window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            AXAccess.writable(window, kAXMainAttribute).value == true
        else { return }
        try check()
        onPreparation("reselect the original text window after its sibling menu closed")
        let status = NativeInputActivity.$stage.withValue(.preparation) {
            AXMessaging.setAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue)
        }
        if status == .success {
            _ = try await NativeMenuUnit.waitForEvidence(seconds: 0.1, state: editor, sample: { original in
                try check()
                return focused().map { CFEqual($0, original) } == true ? true : nil
            }, pause: { try await Task.sleep(for: .seconds($0)) })
        }
        try validatePosition()
    }
}
