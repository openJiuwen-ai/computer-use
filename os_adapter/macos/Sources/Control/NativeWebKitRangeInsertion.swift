// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One addressed edit using the system WebKit provider's numeric text range.
enum NativeWebKitRangeInsertion {
    static let attribute = "AXReplaceRangeWithText"

    static func advertisesRangeEdit(_ parameters: [String]?) -> Bool {
        parameters?.contains(attribute) == true
    }

    struct Contract: Equatable {
        let provider: NativeSelectedTextProviderQualification.Proof
        let window: CGWindowID
        let role: String
        let replace: Bool
    }

    struct Selection {
        let value: String
        let range: NSRange

        static func whole(value: String, characterCount: Int, markerText: String) -> Self? {
            guard characterCount > 0, characterCount == value.utf16.count,
                markerText.utf16.elementsEqual(value.utf16)
            else { return nil }
            return .init(value: value, range: NSRange(location: 0, length: characterCount))
        }

        static func read(_ field: (String) -> AXRead<CFTypeRef>) -> Self? {
            guard let value = field(kAXValueAttribute).value as? String,
                let selectedText = field(kAXSelectedTextAttribute).value as? String,
                let selection = NativeTextSelection.readBeforeRanges(field, allowValueFallback: false),
                selection.count == value.utf16.count, selection.contiguous,
                let location = selection.location, let length = selection.length
            else { return nil }
            let string = value as NSString
            func scalarBoundary(_ index: Int) -> Bool {
                index == string.length || !(0xdc00...0xdfff).contains(string.character(at: index))
            }
            let range = NSRange(location: location, length: length)
            guard scalarBoundary(location), scalarBoundary(location + length),
                string.substring(with: range).utf16.elementsEqual(selectedText.utf16)
            else { return nil }
            return Self(value: value, range: range)
        }

        func isCurrent(_ field: (String) -> AXRead<CFTypeRef>) -> Bool {
            Self.read(field).map { current in
                current.range == range && current.value.utf16.elementsEqual(value.utf16)
            } == true
        }
    }

    static func coversWholeBody<Node: Equatable>(leaves: [Node], startOwner: Node, endOwner: Node) -> Bool {
        guard leaves.first == startOwner, leaves.last == endOwner else { return false }
        return leaves.indices.allSatisfy { index in !leaves[..<index].contains(leaves[index]) }
    }

    static func isPassiveTextControlGroup(role: String?, value: AXRead<CFTypeRef>, actions: [String]) -> Bool {
        guard role == kAXGroupRole, actions.allSatisfy({ ["AXScrollToVisible", "AXShowMenu"].contains($0) })
        else { return false }
        switch value {
        case .unsupported, .unavailable(.noValue): return true
        case .value(let raw): return (raw as? String)?.isEmpty == true
        default: return false
        }
    }

    static func mirrorsPlainText(role: String?, value: String?, fieldValue: String) -> Bool {
        guard role == kAXStaticTextRole, let value else { return false }
        return value.utf16.elementsEqual(fieldValue.utf16)
    }

    @MainActor private static func hasPlainTextChildren(_ element: AXUIElement, provider: pid_t, value: String) -> Bool {
        guard let children = AXAccess.elements(element, kAXChildrenAttribute, limit: 1) else { return false }
        guard let child = children.first else { return true }
        // A native textarea can expose a passive layout group containing
        // a static mirror of this field's complete value.
        var actions: CFArray?
        guard BackgroundEvents.accessibilityProcessID(child) == provider,
            AXUIElementCopyActionNames(child, &actions) == .success, let names = actions as? [String],
            isPassiveTextControlGroup(
                role: AXAccess.read(child, kAXRoleAttribute).value as? String,
                value: AXAccess.read(child, kAXValueAttribute), actions: names),
            let contents = AXAccess.elements(child, kAXChildrenAttribute, limit: 1)
        else { return false }
        guard let text = contents.first else { return value.isEmpty }
        return BackgroundEvents.accessibilityProcessID(text) == provider
            && AXAccess.elements(text, kAXChildrenAttribute, limit: 0) != nil
            && mirrorsPlainText(
                role: AXAccess.read(text, kAXRoleAttribute).value as? String,
                value: AXAccess.read(text, kAXValueAttribute).value as? String, fieldValue: value)
    }

    /// The provider may report an endpoint on the editor itself or in its
    /// layout descendants. An independently editable descendant owns its own range.
    static func editorOwnsMarker<Node: Equatable>(
        _ node: Node, editor: Node, passiveParent: (Node) -> Node?
    ) -> Bool {
        var current = node, visited = [Node]()
        while current != editor {
            guard visited.count < NativeReceiverEvidence.maximumFocusParentHops, !visited.contains(current),
                let parent = passiveParent(current) else { return false }
            visited.append(current)
            current = parent
        }
        return true
    }

    @MainActor private static func wholeBody(
        _ element: AXUIElement, window: AXUIElement, presenter: pid_t, provider: pid_t, value: String,
        singleLeafEdit: Bool
    ) throws -> Selection? {
        func belongsToProvider(_ node: AXUIElement) -> Bool {
            var pid: pid_t = 0
            return AXUIElementGetPid(node, &pid) == .success && pid == presenter
                && BackgroundEvents.accessibilityProcessID(node) == provider
        }
        func hasNoConflictingWindow(_ node: AXUIElement) -> Bool {
            [kAXWindowAttribute, kAXTopLevelUIElementAttribute].allSatisfy { attribute in
                switch AXAccess.read(node, attribute) {
                case .value(let raw):
                    guard CFGetTypeID(raw) == AXUIElementGetTypeID() else { return false }
                    return CFEqual(raw, window)
                case .unsupported, .unavailable(.noValue): return true
                default: return false
                }
            }
        }
        func parameter(_ name: String, _ argument: CFTypeRef) -> CFTypeRef? {
            var raw: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(element, name as CFString, argument, &raw) == .success
            else { return nil }
            return raw
        }

        guard let count = AXAccess.read(element, kAXNumberOfCharactersAttribute).value as? Int, count > 0,
            belongsToProvider(element), hasNoConflictingWindow(element),
            let mapping = BackgroundEvents.nativeWindowID(window),
            let owner = WindowGeometry.owningWindow(element, pid: presenter, in: window),
            BackgroundEvents.nativeWindowID(owner) == mapping,
            let raw = parameter("AXTextMarkerRangeForUIElement", element),
            CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID()
        else { return nil }
        let extent = unsafeDowncast(raw, to: AXTextMarkerRange.self)
        let start = AXTextMarkerRangeCopyStartMarker(extent)
        let end = AXTextMarkerRangeCopyEndMarker(extent)
        func markerOwner(_ marker: AXTextMarker) -> AXUIElement? {
            guard let raw = parameter("AXUIElementForTextMarker", marker), CFGetTypeID(raw) == AXUIElementGetTypeID()
            else { return nil }
            return unsafeDowncast(raw, to: AXUIElement.self)
        }
        guard !CFEqual(start, end),
            let startOwner = markerOwner(start), let endOwner = markerOwner(end),
            let literal = parameter("AXStringForTextMarkerRange", extent) as? String,
            let selection = Selection.whole(value: value, characterCount: count, markerText: literal),
            parameter("AXTextMarkerRangeForUIElement", element).map({ CFEqual($0, extent) }) == true,
            let current = AXAccess.read(element, kAXValueAttribute).value as? String,
            current.utf16.elementsEqual(value.utf16)
        else { return nil }
        if singleLeafEdit {
            // On a multi-leaf editable body WebKit's range-edit action can
            // append a line break. Keyboard selection below has no such effect.
            guard let children = AXAccess.elements(element, kAXChildrenAttribute, limit: 1), let leaf = children.first,
                coversWholeBody(leaves: children, startOwner: startOwner, endOwner: endOwner),
                AXAccess.read(leaf, kAXRoleAttribute).value as? String == kAXStaticTextRole,
                AXAccess.elements(leaf, kAXChildrenAttribute, limit: 0)?.isEmpty == true,
                AXAccess.element(leaf, kAXParentAttribute).map({ CFEqual($0, element) }) == true,
                belongsToProvider(leaf), hasNoConflictingWindow(leaf)
            else { return nil }
        } else {
            for endpoint in [startOwner, endOwner] {
                guard editorOwnsMarker(endpoint, editor: element, passiveParent: { child in
                    guard belongsToProvider(child), hasNoConflictingWindow(child),
                        let role = AXAccess.read(child, kAXRoleAttribute).value as? String,
                        [kAXStaticTextRole, kAXGroupRole].contains(role),
                        AXAccess.read(child, "AXEditable").value as? Bool != true
                    else { return nil }
                    return AXAccess.element(child, kAXParentAttribute)
                }) else { return nil }
            }
        }
        try RequestDiagnostics.checkCancellation()
        return selection
    }

    /// Setting the selection can precede ordinary keyboard editing in a
    /// multi-leaf body. The range-edit action on that same body adds a line break.
    @MainActor static func sampleKeyboardSelection(
        element: AXUIElement, window: AXUIElement, presenter: pid_t
    ) throws -> Selection? {
        guard let provider = BackgroundEvents.accessibilityProcessID(element), provider != presenter,
            AXAccess.read(element, kAXRoleAttribute).value as? String == kAXTextAreaRole,
            AXAccess.writable(element, kAXSelectedTextRangeAttribute).value == true,
            let value = AXAccess.read(element, kAXValueAttribute).value as? String
        else { return nil }
        return try wholeBody(element, window: window, presenter: presenter, provider: provider,
                             value: value, singleLeafEdit: false)
    }

    @MainActor static func sample(
        element: AXUIElement, window: AXUIElement, presenter: pid_t, provider: NativeSelectedTextProviderQualification.Proof,
        replace: Bool = false
    ) throws -> (Contract, Selection)? {
        try RequestDiagnostics.checkCancellation()
        guard AXAccess.enabled(element) == true, AXAccess.writable(element, kAXValueAttribute).value == true,
            let windowID = BackgroundEvents.nativeWindowID(window),
            let owner = WindowGeometry.owningWindow(element, pid: presenter, in: window),
            CFEqual(owner, window) || !replace && BackgroundEvents.nativeWindowID(owner) == windowID
        else { return nil }
        var parameters: CFArray?
        guard AXUIElementCopyParameterizedAttributeNames(element, &parameters) == .success,
            advertisesRangeEdit(parameters as? [String]),
            let value = AXAccess.read(element, kAXValueAttribute).value as? String
        else { return nil }

        let role: String
        let selection: Selection
        if replace {
            guard AXAccess.read(element, kAXRoleAttribute).value as? String == kAXTextAreaRole,
                let whole = try wholeBody(
                    element, window: window, presenter: presenter, provider: provider.process.pid,
                    value: value, singleLeafEdit: true)
            else { return nil }
            role = kAXTextAreaRole
            selection = whole
        } else {
            guard let field = NativeKeyboardTextEntry.read(element), field.isPlainTextControl,
                hasPlainTextChildren(element, provider: provider.process.pid, value: value),
                let current = Selection.read({ AXAccess.read(element, $0) }),
                current.value.utf16.elementsEqual(value.utf16)
            else { return nil }
            role = field.role
            selection = current
        }
        guard BackgroundEvents.accessibilityProcessID(element) == provider.process.pid else { return nil }
        try RequestDiagnostics.checkCancellation()
        return (Contract(provider: provider, window: windowID, role: role, replace: replace), selection)
    }

    @MainActor static func deliver(
        _ selection: Selection, text: String, onDispatch: () throws -> Void, onPosted: () -> Void,
        invoke: (CFDictionary) -> (AXError, CFTypeRef?), observe: () -> String?
    ) throws -> NativeElementControl.ActionResult {
        let original = selection.value as NSString
        let expected = original.replacingCharacters(in: selection.range, with: text)
        var range = CFRange(location: selection.range.location, length: selection.range.length)
        guard let axRange = AXValueCreate(.cfRange, &range) else {
            throw NativeRouteUnavailable(description: "the numeric text range could not be encoded")
        }
        let parameters = ["AXReplacementRange": axRange, "AXReplacementText": text as CFString] as CFDictionary
        try onDispatch()
        let (status, reply) = invoke(parameters)
        guard status == .success else {
            throw DriverError("WebKit range edit returned AX error \(status.rawValue); effect unknown",
                              code: .executionUnknown, effect: .possible)
        }
        guard let reply, CFGetTypeID(reply) == CFBooleanGetTypeID(), let accepted = reply as? Bool else {
            throw DriverError("WebKit range edit returned no Boolean acknowledgement; effect unknown",
                              code: .executionUnknown, effect: .possible)
        }
        guard accepted else {
            throw DriverError("WebKit returned false for the invoked range edit; effect unknown",
                              code: .executionUnknown, effect: .possible)
        }
        onPosted()
        // WebKit also returns true when beforeinput cancels the edit. A
        // Boolean acknowledgement must never confirm a content mutation.
        let changed = !expected.utf16.elementsEqual(selection.value.utf16)
        let confirmed = changed && observe().map { $0.utf16.elementsEqual(expected.utf16) } == true
        return NativeElementControl.ActionResult(
            verified: confirmed, detail: confirmed ? "WebKit range edit verified in the original field."
                : "WebKit acknowledged the range edit; the resulting value was not confirmed.")
    }
}
