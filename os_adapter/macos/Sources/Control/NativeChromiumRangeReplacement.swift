// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// AppKit forwards this AX action to the foreground app's current text input client.
/// A background Chromium editor can report the exact AX focus and acknowledge the
/// action while its input client receives nothing.
@MainActor enum NativeChromiumRangeReplacement {
    struct Proof: Equatable {
        let presenter: pid_t
        let windowID: CGWindowID
        let editorNodeID: Int32
        let webAreaNodeID: Int32
    }

    private static let attribute = "AXReplaceRangeWithText"

    static func wholeValue(_ read: (String) -> AXRead<CFTypeRef>) -> String? {
        guard let value = read(kAXValueAttribute).value as? String,
            let count = read(kAXNumberOfCharactersAttribute).value as? NSNumber,
            CFGetTypeID(count) != CFBooleanGetTypeID(), Int(count.stringValue) == value.utf16.count
        else { return nil }
        // Chromium's AX marker string omits some paragraph separators and can
        // contain an attachment placeholder. The Cocoa IME takes numeric UTF-16 offsets.
        return value
    }

    private static func wholeValue(_ element: AXUIElement) -> String? {
        wholeValue { AXAccess.read(element, $0) }
    }

    static func ownsEditor<Node: Equatable>(element: Node, attributes: [String]?, ancestor: Node?, highest: Node?) -> Bool {
        // Chromium advertises this attribute for kEditable nodes. The getter
        // alone also works on descendants and on ARIA text-field lookalikes.
        // An enclosing editable host can give IME offsets a different origin.
        attributes?.contains("AXEditableAncestor") == true && ancestor == element && highest == element
    }

    static func ownsEditor(_ element: AXUIElement) -> Bool {
        var names: CFArray?
        guard AXUIElementCopyAttributeNames(element, &names) == .success, let attributes = names as? [String],
            attributes.contains("AXEditableAncestor"),
            !readOnly(explicit: AXAccess.read(element, "AXReadOnly").value as? Bool,
                      selectedTextWritable: attributes.contains(kAXSelectedTextAttribute)
                          ? AXAccess.writable(element, kAXSelectedTextAttribute).value : nil,
                      valueWritable: { attributes.contains(kAXValueAttribute)
                          ? AXAccess.writable(element, kAXValueAttribute).value : nil })
        else { return false }
        return ownsEditor(element: element, attributes: attributes,
                          ancestor: AXAccess.element(element, "AXEditableAncestor"),
                          highest: AXAccess.element(element, "AXHighestEditableAncestor"))
    }

    static func readOnly(explicit: Bool?, selectedTextWritable: Bool?, valueWritable: () -> Bool?) -> Bool {
        if let explicit { return explicit }
        // Chromium can omit AXReadOnly and still expose a writable selection
        // range on a readonly HTML field. Its Cocoa delegate explicitly denies
        // both content setters on that field; a missing answer is inconclusive.
        return selectedTextWritable == false && valueWritable() == false
    }

    static func ownsPosition<Node: Equatable>(_ node: Node, editor: Node, editableAncestor: (Node) -> Node?) -> Bool? {
        node == editor ? true : editableAncestor(node).map { $0 == editor }
    }

    static func selectionOwnership(start: Bool?, end: Bool?) -> Bool? {
        if start == false || end == false { return false }
        return start == true && end == true ? true : nil
    }

    static func sample(element: AXUIElement, window: AXUIElement, application: NSRunningApplication) throws -> Proof? {
        try RequestDiagnostics.checkCancellation()
        guard let web = try NativeSelectedTextProviderQualification.sampleChromiumWeb(element: element),
            web.actualPID == application.processIdentifier,
            let windowID = BackgroundEvents.nativeWindowID(window), BackgroundEvents.nativeWindowID(element) == windowID,
            AXAccess.enabled(element) == true,
            AXAccess.read(element, kAXSubroleAttribute).value as? String != kAXSecureTextFieldSubrole,
            AXAccess.read(element, "AXProtectedContent").value as? Bool != true
        else { return nil }
        var attributes: CFArray?
        guard ownsEditor(element),
            wholeValue(element) != nil,
            AXUIElementCopyParameterizedAttributeNames(element, &attributes) == .success,
            (attributes as? [String])?.contains(attribute) == true
        else { return nil }
        return Proof(presenter: web.actualPID, windowID: windowID,
                     editorNodeID: web.elementNodeID, webAreaNodeID: web.webAreaNodeID)
    }

    /// The browser may expose an ARIA active descendant as AX focus. IME uses
    /// the editing host of the actual document selection, including its caret.
    static func documentSelectionOwnership(_ element: AXUIElement) -> Bool? {
        guard let raw = AXAccess.read(element, NativeTextMarkerSelection.selectedAttribute).value,
            CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID() else { return nil }
        let range = unsafeDowncast(raw, to: AXTextMarkerRange.self)
        func owns(_ marker: AXTextMarker) -> Bool? {
            var owner: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(element, "AXUIElementForTextMarker" as CFString, marker, &owner)
                    == .success, let owner, CFGetTypeID(owner) == AXUIElementGetTypeID() else { return nil }
            let node = unsafeDowncast(owner, to: AXUIElement.self)
            return ownsPosition(node, editor: element) { AXAccess.element($0, "AXEditableAncestor") }
        }
        let start = AXTextMarkerRangeCopyStartMarker(range), end = AXTextMarkerRangeCopyEndMarker(range)
        let first = owns(start)
        return CFEqual(start, end) ? first : selectionOwnership(start: first, end: owns(end))
    }

    static func ownsFocusedSelection(element: AXUIElement, window: AXUIElement, root: AXUIElement) throws -> Bool {
        try RequestDiagnostics.checkCancellation()
        guard let id = BackgroundEvents.nativeWindowID(window),
            let focusedWindow = AXAccess.element(root, kAXFocusedWindowAttribute),
            BackgroundEvents.nativeWindowID(focusedWindow) == id,
            ownsEditor(element), documentSelectionOwnership(element) == true,
            let focused = AXAccess.element(root, kAXFocusedUIElementAttribute), CFEqual(focused, element)
        else { return false }
        return true
    }

    static func ready(element: AXUIElement, window: AXUIElement, application: NSRunningApplication) throws -> Bool {
        try RequestDiagnostics.checkCancellation()
        let pid = application.processIdentifier
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
            try ownsFocusedSelection(element: element, window: window, root: AXUIElementCreateApplication(pid))
        else { return false }
        return NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
    }

    static func deliver(
        _ proof: Proof, element: AXUIElement, window: AXUIElement, application: NSRunningApplication, text: String,
        onDispatch: NativeUnitBoundary.Dispatch, onPosted: () -> Void
    ) async throws -> NativeElementControl.ActionResult {
        try BackgroundTarget(application).validate(input: true)
        guard let original = wholeValue(element) else {
            throw NativeRouteUnavailable(description: "the Chromium editor's full UTF-16 text is unavailable")
        }
        var observationDeadline = 0.0
        var effect: NativeInputActivity.Effect?
        return try await commit(original: original, text: text, onDispatch: {
            // Impact sampling can query the desktop. Run it before the final
            // receiver check so that the AX edit immediately follows that check.
            guard AXMessaging.configure(element) == .success else {
                throw NativeRouteUnavailable(description: "the range edit could not configure the Chromium AX request")
            }
            effect = NativeInputActivity.beginAccessibility(
                element, mechanism: attribute, focus: false, window: proof.windowID)
            do {
                try onDispatch {
                    guard try sample(element: element, window: window, application: application) == proof,
                        let value = AXAccess.read(element, kAXValueAttribute).value as? String,
                        value.utf16.elementsEqual(original.utf16),
                        try ready(element: element, window: window, application: application)
                    else { throw NativeRouteUnavailable(description: "the original foreground Chromium editor changed") }
                }
            } catch {
                effect?.returned(nativeInvoked: false)
                throw error
            }
        }, onPosted: {
            onPosted()
            observationDeadline = min(ProcessInfo.processInfo.systemUptime + 0.30, RequestDiagnostics.deadline ?? .infinity)
        }, invoke: { arguments in
            var reply: CFTypeRef?
            let status = AXUIElementCopyParameterizedAttributeValue(element, attribute as CFString, arguments, &reply)
            effect?.returned(status: Int(status.rawValue))
            return (status, reply)
        }, observe: {
            // A successful edit may move focus in the page's input callback.
            // Read only the originally addressed element's value.
            try? AXMessaging.read(element, until: observationDeadline) {
                AXAccess.read(element, kAXValueAttribute).value as? String
            }
        }, wait: {
            let remaining = observationDeadline - ProcessInfo.processInfo.systemUptime
            guard remaining > 0 else { return false }
            try await Task.sleep(for: .seconds(min(remaining, 0.015)))
            return ProcessInfo.processInfo.systemUptime < observationDeadline
        })
    }

    static func commit(
        original: String, text: String, onDispatch: () throws -> Void, onPosted: () -> Void,
        invoke: (CFDictionary) -> (AXError, CFTypeRef?), observe: () -> String?, wait: () async throws -> Bool
    ) async throws -> NativeElementControl.ActionResult {
        var range = CFRange(location: 0, length: original.utf16.count)
        guard let encoded = AXValueCreate(.cfRange, &range) else {
            throw NativeRouteUnavailable(description: "the Chromium editor's full UTF-16 range could not be encoded")
        }
        let arguments = ["AXReplacementRange": encoded, "AXReplacementText": text as CFString] as CFDictionary
        try onDispatch()
        let (status, reply) = invoke(arguments)
        guard status == .success, let reply, CFGetTypeID(reply) == CFBooleanGetTypeID(), reply as? Bool == true else {
            // AppKit also returns false after catching an exception in insertText:.
            throw DriverError("Chromium range replacement returned no positive acknowledgement (AX \(status.rawValue))",
                              code: .executionUnknown, effect: .possible)
        }
        onPosted()
        if original.utf16.elementsEqual(text.utf16) {
            return .init(verified: false, detail: "Chromium acknowledged replacement of the same text.")
        }
        repeat {
            if observe()?.utf16.elementsEqual(text.utf16) == true {
                return .init(verified: true, detail: "Replacement verified in the original Chromium editor.")
            }
        } while try await wait()
        throw DriverError("Chromium acknowledged the edit, but the original field did not confirm the requested text",
                          code: .executionUnknown, effect: .possible)
    }
}
