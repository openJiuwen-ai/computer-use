// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One addressed edit using the system WebKit provider's numeric text range.
enum NativeWebKitRangeInsertion {
    static let attribute = "AXReplaceRangeWithText"
    static let markedRange = NSAccessibility.Attribute.textInputMarkedRangeAttribute.rawValue

    static func activeMark(_ raw: CFTypeRef?) -> CFRange? {
        guard let raw, CFGetTypeID(raw) == AXValueGetTypeID() else { return nil }
        var span = CFRange()
        guard AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &span),
            span.location >= 0, span.length > 0, span.location <= Int.max - span.length
        else { return nil }
        return span
    }

    static func advertisesRangeEdit(_ parameters: [String]?) -> Bool {
        parameters?.contains(attribute) == true
    }

    static func permitsRange(
        provider: NativeSelectedTextProviderQualification.WebContentIdentity,
        role: String, subrole: String? = nil, value: String
    ) -> Bool {
        // A matching signed copy also exposes the ordinary single-line
        // implementation. Its empty field still needs a receiver and its
        // other editors keep the keyboard route.
        provider.isInstalled || role == kAXTextFieldRole && subrole == nil && !value.isEmpty
    }

    @MainActor static func selectedEditor(
        in document: AXUIElement, using query: NativeDocumentLocation.Query = .live
    ) -> AXUIElement? {
        // WebKit can attribute both selected markers to a static text leaf.
        // Use that provider's editable host, then independently test its
        // local focus, window, provider identity and marked range.
        guard let leaf = NativeChromiumPasteFocus.selectionOwner(in: document, query: query) else { return nil }
        guard let field = query.attribute(leaf, "AXEditableAncestor"),
            CFGetTypeID(field) == AXUIElementGetTypeID() else { return leaf }
        return unsafeDowncast(field, to: AXUIElement.self)
    }

    @MainActor static func currentEditor(
        _ state: NativeReceiverSnapshot, in window: AXUIElement, discover: () throws -> AXUIElement?
    ) rethrows -> AXUIElement? {
        // An AX edit needs the active editor of this exact surface. The
        // application need not be ready to receive synthetic key events.
        guard state.scopeRoute == "yes", state.window.map({ CFEqual($0, window) }) == true,
            let focused = state.focusedWindowRead?.value, CFGetTypeID(focused) == AXUIElementGetTypeID(),
            CFEqual(focused, window)
        else { return nil }
        return try NativeHostedKeyboardFocus.focusedEditor(state, in: window, discover: discover)
    }

    struct Contract: Equatable {
        let provider: NativeSelectedTextProviderQualification.WebContentIdentity
        let window: CGWindowID
        let role: String
        let replace: Bool
        var markedField: AXUIElement?
    }

    struct Selection {
        let value: String
        let range: NSRange
        var replacesMark = false

        func addressesInsertion(value: String, focused: () -> Bool) -> Bool {
            // On an empty control (0, 0) can still refer to the frame's other
            // active selection. Nonempty controls have their own numeric range.
            self.value.utf16.elementsEqual(value.utf16) && (!value.isEmpty || focused())
        }

        static func forKeyboardReplacement(
            value: String, plain: () -> Self?, body: () throws -> Self?
        ) rethrows -> Self? {
            // A host without an Edit menu can leave a partial selection intact
            // after Command-A. Use the complete literal, never that partial span.
            if !value.isEmpty, let full = plain()?.fullLiteral(matching: value) { return full }
            return try body()
        }

        static func forRangeReplacement(
            role: String, value: String, plain: () -> (NativeKeyboardTextEntry, Self)?,
            body: () throws -> Self?
        ) rethrows -> Self? {
            if role == kAXTextAreaRole { return try body() }
            // A zero-width full range on an empty field has the same ambiguous
            // owner as an empty insertion. Keep ordinary replacement available.
            guard role == kAXTextFieldRole, !value.isEmpty, let (field, current) = plain(),
                field.role == role, field.subrole == nil else { return nil }
            return current.fullLiteral(matching: value)
        }

        private func fullLiteral(matching expected: String) -> Self? {
            guard value.utf16.elementsEqual(expected.utf16) else { return nil }
            return Self(value: value, range: NSRange(location: 0, length: value.utf16.count))
        }

        static func whole(value: String, characterCount: Int, markerText: String) -> Self? {
            guard !markerText.isEmpty, characterCount == value.utf16.count,
                  markerText.utf16.elementsEqual(value.utf16) else { return nil }
            return .init(value: value, range: NSRange(location: 0, length: characterCount))
        }

        /// In the document a textarea can be represented by one object
        /// marker even when its own value is a line feed with no text leaf.
        /// Only that control's numeric selection supplies the literal.
        static func wrappedControl(
            value: String, characterCount: Int, markerText: String, ownsMarkers: Bool, current: () -> Self?
        ) -> Self? {
            guard ownsMarkers, markerText == "\u{fffc}", let selection = current() else { return nil }
            return whole(value: value, characterCount: characterCount, markerText: selection.value)
        }

        /// A final block can contribute layout line feeds to AXValue. The
        /// element marker can also stop inside a styled run. For keyboard
        /// selection require an independent final line and its exact text.
        static func paragraph(
            value: String, characterCount: Int, markerText: String, line: CFRange,
            throughEnd: String, terminalBreak: Bool
        ) -> Self? {
            let length = throughEnd.utf16.count
            guard characterCount == value.utf16.count, length > 0,
                line.location >= 0, line.location < characterCount,
                line.length > 0, line.length <= characterCount - line.location,
                markerText.utf16.count > line.location, value.utf16.starts(with: markerText.utf16),
                value.utf16.starts(with: throughEnd.utf16),
                (1...2).contains(characterCount - length),
                value.utf16.dropFirst(length).allSatisfy({ $0 == 10 })
            else { return nil }
            let end = line.location + line.length
            if terminalBreak {
                guard end == characterCount, length == end - 1, markerText.utf16.count == end else { return nil }
            } else {
                guard end == length, markerText.utf16.count <= end else { return nil }
            }
            return .init(value: value, range: NSRange(location: 0, length: length))
        }

        static func read(_ field: (String) -> AXRead<CFTypeRef>) -> Self? {
            guard let value = field(kAXValueAttribute).value as? String,
                let selectedText = field(kAXSelectedTextAttribute).value as? String,
                let selection = NativeTextSelection.readBeforeRanges(field, allowValueFallback: false),
                selection.count == value.utf16.count, selection.contiguous,
                let location = selection.location, let length = selection.length
            else { return nil }
            let string = value as NSString
            let range = NSRange(location: location, length: length)
            guard scalarBoundary(location, in: string), scalarBoundary(location + length, in: string),
                string.substring(with: range).utf16.elementsEqual(selectedText.utf16)
            else { return nil }
            return Self(value: value, range: range)
        }

        private static func scalarBoundary(_ index: Int, in string: NSString) -> Bool {
            index == string.length || !(0xdc00...0xdfff).contains(string.character(at: index))
        }

        // A WebKit field reports a composition range only for the element
        // that owns it. Its selection can be a caret at the end of the mark.
        func forInsertion(mark: @autoclosure () -> CFTypeRef?) -> Self {
            guard !value.isEmpty, let span = NativeWebKitRangeInsertion.activeMark(mark()) else { return self }
            let string = value as NSString
            guard span.location <= range.location, span.location + span.length <= string.length,
                NSMaxRange(range) <= span.location + span.length,
                Self.scalarBoundary(span.location, in: string),
                Self.scalarBoundary(span.location + span.length, in: string)
            else { return self }
            return Self(value: value, range: NSRange(location: span.location, length: span.length), replacesMark: true)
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

    static func representsFieldWithoutTextLeaf(
        value: String, field: NativeKeyboardTextEntry, subrole: @autoclosure () -> String?,
        ownedByField: @autoclosure () -> Bool
    ) -> Bool {
        // A single-line editor can publish its value and selection on the
        // field itself. Its only child is an empty layout group, even for text.
        value.isEmpty || field.role == kAXTextFieldRole && field.subrole == nil
            && subrole() == "AXEmptyGroup" && ownedByField()
    }

    @MainActor private static func hasPlainTextChildren(
        _ element: AXUIElement, field: NativeKeyboardTextEntry, provider: pid_t, value: String
    ) -> Bool {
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
        guard let text = contents.first else {
            return representsFieldWithoutTextLeaf(
                value: value, field: field, subrole: AXAccess.read(child, kAXSubroleAttribute).value as? String,
                ownedByField: AXAccess.element(child, "AXEditableAncestor").map { CFEqual($0, element) } == true)
        }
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

    /// Query only this editor's final rendered line. WebKit exposes the
    /// marker of a final block and that of its last visible run separately.
    @MainActor private static func finalLine(
        count: Int, end: AXTextMarker, terminalBreak: Bool,
        parameter: (String, CFTypeRef) -> CFTypeRef?
    ) -> (CFRange, AXTextMarker)? {
        let index = NSNumber(value: count - 1)
        var line = CFRange()
        guard let number = parameter(kAXLineForIndexParameterizedAttribute, index) as? NSNumber,
            number.intValue >= 0, let rawLine = parameter(kAXRangeForLineParameterizedAttribute, number),
            CFGetTypeID(rawLine) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(rawLine, to: AXValue.self), .cfRange, &line)
        else { return nil }

        let last: AXTextMarker
        if terminalBreak {
            // A trailing BR exposes its own marker. Select All stops
            // just before it, retaining any preceding blank paragraphs.
            guard let previous = parameter("AXPreviousTextMarkerForTextMarker", end),
                CFGetTypeID(previous) == AXTextMarkerGetTypeID()
            else { return nil }
            last = unsafeDowncast(previous, to: AXTextMarker.self)
        } else {
            guard let rawLine = parameter("AXLeftLineTextMarkerRangeForTextMarker", end),
                CFGetTypeID(rawLine) == AXTextMarkerRangeGetTypeID()
            else { return nil }
            last = AXTextMarkerRangeCopyEndMarker(unsafeDowncast(rawLine, to: AXTextMarkerRange.self))
        }
        return (line, last)
    }

    @MainActor private static func wholeBody(
        _ element: AXUIElement, window: AXUIElement, presenter: pid_t, provider: pid_t, value: String,
        singleLeafEdit: Bool, keyboardProvider: NativeSelectedTextProviderQualification.Proof? = nil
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
            let literal = parameter("AXStringForTextMarkerRange", extent) as? String
        else { return nil }

        var selection = Selection.whole(value: value, characterCount: count, markerText: literal)
        var endpoints = [startOwner, endOwner]
        var terminalBreak = false
        let keyboard = !singleLeafEdit && keyboardProvider?.process.pid == provider
        if keyboard, selection == nil {
            selection = Selection.wrappedControl(
                value: value, characterCount: count, markerText: literal,
                ownsMarkers: CFEqual(startOwner, element) && CFEqual(endOwner, element)
            ) {
                guard NativeKeyboardTextEntry.read(element)?.isPlainTextControl == true else { return nil }
                return Selection.read { AXAccess.read(element, $0) }
            }
        }
        if keyboard, value.utf16.last == 10 {
            terminalBreak = AXAccess.read(endOwner, kAXRoleAttribute).value as? String == kAXUnknownRole
            if selection == nil || terminalBreak {
                guard !terminalBreak || AXAccess.read(endOwner, kAXValueAttribute).value as? String == "",
                    let (line, last) = finalLine(count: count, end: end, terminalBreak: terminalBreak, parameter: parameter),
                    let owner = markerOwner(last), !terminalBreak || CFEqual(owner, endOwner),
                    let text = parameter("AXStringForTextMarkerRange", AXTextMarkerRangeCreate(nil, start, last)) as? String
                else { return nil }
                if !endpoints.contains(owner) { endpoints.append(owner) }
                guard endpoints.allSatisfy({ node in
                    AXAccess.element(node, "AXEditableAncestor").map { CFEqual($0, element) } == true
                }) else { return nil }
                selection = Selection.paragraph(
                    value: value, characterCount: count, markerText: literal,
                    line: line, throughEnd: text, terminalBreak: terminalBreak)
            }
        }
        guard let selection,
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
            for endpoint in endpoints {
                guard editorOwnsMarker(endpoint, editor: element, passiveParent: { child in
                    guard belongsToProvider(child), hasNoConflictingWindow(child),
                        let role = AXAccess.read(child, kAXRoleAttribute).value as? String,
                        [kAXStaticTextRole, kAXGroupRole].contains(role)
                            || terminalBreak && role == kAXUnknownRole && CFEqual(child, endOwner),
                        AXAccess.read(child, "AXEditable").value as? Bool != true
                    else { return nil }
                    return AXAccess.element(child, kAXParentAttribute)
                }) else { return nil }
            }
        }
        try RequestDiagnostics.checkCancellation()
        return selection
    }

    @MainActor private static func plainSelection(
        _ element: AXUIElement, provider: pid_t, value: String
    ) -> (NativeKeyboardTextEntry, Selection)? {
        guard let field = NativeKeyboardTextEntry.read(element), field.isPlainTextControl,
            hasPlainTextChildren(element, field: field, provider: provider, value: value),
            let current = Selection.read({ AXAccess.read(element, $0) })
        else { return nil }
        return (field, current)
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
        let proof = value.isEmpty ? nil : NativeSelectedTextProviderQualification.sampleSystemWebContent(
            element: element, presenterPID: presenter)
        let selection = try Selection.forKeyboardReplacement(value: value, plain: {
            guard proof?.process.pid == provider,
                let owner = WindowGeometry.owningWindow(element, pid: presenter, in: window),
                CFEqual(owner, window),
                let (field, current) = plainSelection(element, provider: provider, value: value),
                field.role == kAXTextAreaRole, BackgroundEvents.accessibilityProcessID(element) == provider
            else { return nil }
            return current
        }) {
            try wholeBody(element, window: window, presenter: presenter, provider: provider,
                          value: value, singleLeafEdit: false, keyboardProvider: proof)
        }
        try RequestDiagnostics.checkCancellation()
        return selection
    }

    @MainActor static func sample(
        element: AXUIElement, window: AXUIElement, presenter: pid_t,
        provider: NativeSelectedTextProviderQualification.WebContentIdentity,
        replace: Bool = false, currentMark: Bool = false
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
            guard !currentMark, let currentRole = AXAccess.read(element, kAXRoleAttribute).value as? String,
                permitsRange(provider: provider, role: currentRole, value: value),
                let whole = try Selection.forRangeReplacement(
                    role: currentRole, value: value, plain: {
                        plainSelection(element, provider: provider.process.pid, value: value)
                    }, body: {
                        try wholeBody(element, window: window, presenter: presenter, provider: provider.process.pid,
                                      value: value, singleLeafEdit: true)
                    })
            else { return nil }
            role = currentRole
            selection = whole
        } else {
            guard let (field, current) = plainSelection(element, provider: provider.process.pid, value: value),
                permitsRange(provider: provider, role: field.role, subrole: field.subrole, value: value),
                current.addressesInsertion(value: value, focused: {
                    // Sample both when offering the route and immediately before delivery.
                    let root = AXUIElementCreateApplication(presenter)
                    return AXAccess.element(root, kAXFocusedUIElementAttribute).map { CFEqual($0, element) } == true
                })
            else { return nil }
            role = field.role
            selection = role == kAXTextFieldRole && field.subrole == nil
                ? current.forInsertion(mark: AXAccess.read(element, markedRange).value) : current
            if currentMark, !selection.replacesMark { return nil }
        }
        guard BackgroundEvents.accessibilityProcessID(element) == provider.process.pid else { return nil }
        try RequestDiagnostics.checkCancellation()
        return (Contract(provider: provider, window: windowID, role: role, replace: replace,
                         markedField: currentMark ? element : nil), selection)
    }

    @MainActor static func deliver(
        sample: @escaping @MainActor () throws -> Selection, text: String,
        onDispatch: NativeUnitBoundary.Dispatch, onPosted: () -> Void,
        invoke: (CFDictionary) -> (AXError, CFTypeRef?), observe: () -> String?
    ) throws -> NativeElementControl.ActionResult {
        // Scope dependencies can call back into the application. Resolve the
        // live selection after them, while a refusal still permits another route.
        var edit: (Selection, CFDictionary)?
        try onDispatch {
            let selection = try sample()
            var range = CFRange(location: selection.range.location, length: selection.range.length)
            guard let axRange = AXValueCreate(.cfRange, &range) else {
                throw NativeRouteUnavailable(description: "the numeric text range could not be encoded")
            }
            edit = (selection, ["AXReplacementRange": axRange, "AXReplacementText": text as CFString] as CFDictionary)
        }
        guard let (selection, parameters) = edit else {
            throw DriverError("the WebKit dispatch boundary skipped its receiver check", code: .invalidRequest)
        }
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
        let expected = (selection.value as NSString).replacingCharacters(in: selection.range, with: text)
        let changed = !expected.utf16.elementsEqual(selection.value.utf16)
        let confirmed = changed && observe().map { $0.utf16.elementsEqual(expected.utf16) } == true
        if selection.replacesMark {
            // Replacing the range can end the composition with empty data.
            // A matching field value does not establish an input-method commit.
            let state = confirmed ? "Field value matched." : "Field value unconfirmed."
            return NativeElementControl.ActionResult(
                verified: false,
                detail: "WebKit acknowledged a marked range edit. \(state) Input method commit unconfirmed.")
        }
        return NativeElementControl.ActionResult(
            verified: confirmed, detail: confirmed ? "WebKit range edit verified in the original field."
                : "WebKit acknowledged the range edit; the resulting value was not confirmed.")
    }
}
