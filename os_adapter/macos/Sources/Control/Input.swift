// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import Carbon

@MainActor enum Input {
    // These ANSI positions enumerate the main typing area; the active layout
    // determines which position sends a requested printable key.
    private static let printableKeys: [String: CGKeyCode] = [
        "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13,
        "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26,
        "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
        "-": CGKeyCode(kVK_ANSI_Minus), "=": CGKeyCode(kVK_ANSI_Equal), "[": CGKeyCode(kVK_ANSI_LeftBracket),
        "]": CGKeyCode(kVK_ANSI_RightBracket), "\\": CGKeyCode(kVK_ANSI_Backslash), ";": CGKeyCode(kVK_ANSI_Semicolon),
        "'": CGKeyCode(kVK_ANSI_Quote), ",": CGKeyCode(kVK_ANSI_Comma), ".": CGKeyCode(kVK_ANSI_Period),
        "/": CGKeyCode(kVK_ANSI_Slash), "`": CGKeyCode(kVK_ANSI_Grave),
    ]
    private static let namedKeys: [String: CGKeyCode] = [
        "Return": 36, "Tab": 48, "space": 49, "Escape": 53,
        "Delete": CGKeyCode(kVK_Delete), "BackSpace": CGKeyCode(kVK_Delete),
        "ForwardDelete": CGKeyCode(kVK_ForwardDelete),
        "Home": 115, "End": 119, "Page_Up": 116, "Page_Down": 121,
        "Left": 123, "Right": 124, "Down": 125, "Up": 126, "F1": CGKeyCode(kVK_F1), "F2": CGKeyCode(kVK_F2),
        "F3": CGKeyCode(kVK_F3), "F4": CGKeyCode(kVK_F4), "F5": CGKeyCode(kVK_F5), "F6": CGKeyCode(kVK_F6),
        "F7": CGKeyCode(kVK_F7), "F8": CGKeyCode(kVK_F8), "F9": CGKeyCode(kVK_F9), "F10": CGKeyCode(kVK_F10),
        "F11": CGKeyCode(kVK_F11), "F12": CGKeyCode(kVK_F12)
    ]
    private static let modifiers: [String: (CGKeyCode, CGEventFlags)] = [
        "super": (55, .maskCommand), "ctrl": (59, .maskControl), "alt": (58, .maskAlternate), "shift": (56, .maskShift)
    ]

    // The main typing area includes the extra ISO/JIS keys but no keypad keys.
    private static let typingKeyCodes = (
        Array(printableKeys.values)
            + [CGKeyCode(kVK_ISO_Section), CGKeyCode(kVK_JIS_Yen), CGKeyCode(kVK_JIS_Underscore)]
    ).sorted()

    private static func currentKeyboardLayout() -> TISInputSource? {
        TISCopyCurrentKeyboardLayoutInputSource()?.takeRetainedValue()
    }

    private static func withKeyboardLayout<Result>(
        _ inputSource: TISInputSource?, asciiFallback: Bool, _ read: (UnsafePointer<UCKeyboardLayout>, UInt32) throws -> Result
    ) rethrows -> Result? {
        var source = inputSource
        var property = source.flatMap { TISGetInputSourceProperty($0, kTISPropertyUnicodeKeyLayoutData) }
        if property == nil && asciiFallback {
            source = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue()
            property = source.flatMap { TISGetInputSourceProperty($0, kTISPropertyUnicodeKeyLayoutData) }
        }
        guard let property else { return nil }
        return try withExtendedLifetime(source) {
            let data = unsafeBitCast(property, to: CFData.self)
            guard let bytes = CFDataGetBytePtr(data) else { return nil }
            let layout = UnsafeRawPointer(bytes).assumingMemoryBound(to: UCKeyboardLayout.self)
            return try read(layout, UInt32(LMGetKbdType()))
        }
    }

    private static func translatedCharacter(
        layout: UnsafePointer<UCKeyboardLayout>, keyboardType: UInt32, code: CGKeyCode,
        shifted: Bool, command: Bool = false, control: Bool = false, textInput: Bool, printableASCIIOnly: Bool = true
    ) -> String? {
        var dead: UInt32 = 0, length = 0
        var buffer = [UniChar](repeating: 0, count: 8)
        let options = textInput ? OptionBits(1 << kUCKeyTranslateNoDeadKeysBit) : 0
        let flags = (shifted ? shiftKey : 0) | (command ? cmdKey : 0) | (control ? controlKey : 0)
        let status = UCKeyTranslate(
            layout, code, UInt16(kUCKeyActionDown), UInt32(flags >> 8), keyboardType,
            options, &dead, buffer.count, &length, &buffer)
        guard status == noErr, textInput || dead == 0, (1...2).contains(length) else { return nil }
        // Control layouts can yield ASCII control letters (Ctrl+A = 0x01)
        // even when the same physical key types another letter without Ctrl.
        if control, (1...26).contains(buffer[0]) { buffer[0] += 0x60 }
        if printableASCIIOnly {
            guard length == 1, (32...126).contains(buffer[0]) else { return nil }
        }
        let result = String(utf16CodeUnits: buffer, count: length)
        guard result.utf16.elementsEqual(buffer.prefix(length)), result.unicodeScalars.count == 1,
            let scalar = result.unicodeScalars.first, !CharacterSet.controlCharacters.contains(scalar)
        else { return nil }
        return result
    }

    private static func asciiKeys() -> [String: (CGKeyCode, CGEventFlags)] {
        // Some apps retranslate key codes and ignore CGEvent's Unicode field.
        // Match printable ASCII to the current layout so both paths receive the same text.
        withKeyboardLayout(currentKeyboardLayout(), asciiFallback: true) { layout, keyboardType in
            var result = [String: (CGKeyCode, CGEventFlags)]()
            for shifted in [false, true] {
                for code in UInt16(0)..<128 {
                    if let text = translatedCharacter(
                        layout: layout, keyboardType: keyboardType, code: code, shifted: shifted, textInput: true
                    ), result[text] == nil {
                        result[text] = (code, shifted ? .maskShift : [])
                    }
                }
            }
            return result
        } ?? [:]
    }

    /// Keycodes for text that the active input source can type directly. An IME's
    /// underlying or ASCII-fallback layout does not describe its text interpretation.
    @MainActor struct LayoutText {
        struct Source: Equatable {
            let id: String
            let data: Data
            let keyboardType: UInt32

            static func current() -> Self? {
                guard let active = TISCopyCurrentKeyboardInputSource()?.takeRetainedValue() else { return nil }
                return read(active)
            }

            static func read(_ active: TISInputSource) -> Self? {
                guard let type = TISGetInputSourceProperty(active, kTISPropertyInputSourceType),
                    CFEqual(unsafeBitCast(type, to: CFString.self), kTISTypeKeyboardLayout),
                    let id = TISGetInputSourceProperty(active, kTISPropertyInputSourceID),
                    let data = TISGetInputSourceProperty(active, kTISPropertyUnicodeKeyLayoutData)
                else { return nil }
                return .init(id: unsafeBitCast(id, to: CFString.self) as String,
                    data: unsafeBitCast(data, to: CFData.self) as Data, keyboardType: UInt32(LMGetKbdType()))
            }
        }
        let source: Source
        let keys: [Unicode.Scalar: (CGKeyCode, CGEventFlags)]

        static func plan(_ text: String, source: Source? = Source.current()) -> Self? {
            let needed = Set(text.unicodeScalars)
            guard let source, !needed.isEmpty else { return nil }
            var keys = [Unicode.Scalar: (CGKeyCode, CGEventFlags)]()
            source.data.withUnsafeBytes { bytes in
                guard let layout = bytes.bindMemory(to: UCKeyboardLayout.self).baseAddress else { return }
                for shifted in [false, true] {
                    for code in typingKeyCodes + [CGKeyCode(kVK_Space)] {
                        guard let value = translatedCharacter(layout: layout, keyboardType: source.keyboardType, code: code,
                            shifted: shifted, textInput: false, printableASCIIOnly: false)?.unicodeScalars.first,
                            needed.contains(value), keys[value] == nil else { continue }
                        keys[value] = (code, shifted ? .maskShift : [])
                        if keys.count == needed.count { return }
                    }
                }
            }
            return keys.count == needed.count ? Self(source: source, keys: keys) : nil
        }

        func events(for scalar: Unicode.Scalar, source eventSource: CGEventSource) throws -> (CGEvent, CGEvent) {
            guard let (code, flags) = keys[scalar],
                let down = CGEvent(keyboardEventSource: eventSource, virtualKey: code, keyDown: true),
                let up = CGEvent(keyboardEventSource: eventSource, virtualKey: code, keyDown: false)
            else { throw DriverError("the literal text key could not be encoded", code: .inputUnavailable) }
            for event in [down, up] {
                event.flags = flags
                event.setIntegerValueField(.keyboardEventKeyboardType, value: Int64(source.keyboardType))
            }
            return (down, up)
        }
    }

    static func glyphKey(
        _ glyph: String, requiresShift: Bool, translate: (CGKeyCode, Bool) -> String?
    ) -> (code: CGKeyCode, shifted: Bool)? {
        for shifted in requiresShift ? [true] : [false, true] {
            if let position = printableKeys[glyph], translate(position, shifted) == glyph {
                return (position, shifted)
            }
            if let code = typingKeyCodes.first(where: { translate($0, shifted) == glyph }) {
                return (code, shifted)
            }
        }
        return nil
    }

    static func source() throws -> CGEventSource {
        guard CGPreflightPostEventAccess() else {
            throw DriverError(
                "accessibility permission denied; enable Jiuwen CUA in System Settings > Privacy & Security",
                code: .desktopUnavailable)
        }
        guard let source = CGEventSource(stateID: .privateState) else {
            throw DriverError("cannot create input source")
        }
        return source
    }

    /// Global input deliberately has no AX window-preparation dependency.
    static func requireDesktopInput() throws {
        try NativeInputAuthorization.requireGlobalInput("desktop")
        try RequestDiagnostics.checkCancellation()
    }

    struct KeyChord: Equatable {
        let code: CGKeyCode
        let modifiers: [String]
        let keyboardType: UInt32?

        @MainActor func validateDown(
            at index: Int, receiver: () throws -> Void, binding: () throws -> KeyChord?
        ) throws {
            // Receiver checks may call into the target. Recheck the typing
            // key last, without rebinding an in-progress shortcut.
            try receiver()
            if keyboardType != nil, index == 0 || index == modifiers.count,
                let current = try binding(), current.code != code || current.modifiers != modifiers
            {
                throw DriverError("the keyboard layout changed before the shortcut key", code: .inputUnavailable)
            }
        }
    }

    static func chord(
        _ key: String,
        layout: @MainActor () -> TISInputSource? = currentKeyboardLayout
    ) throws -> KeyChord {
        guard let binding = try sampleChord(key, layout: layout) else {
            throw DriverError("cannot read the current keyboard layout", code: .inputUnavailable)
        }
        return binding
    }

    /// Nil means there was no layout to compare with an already encoded key.
    /// A readable layout that cannot produce the glyph is a real mismatch.
    static func sampleChord(
        _ key: String,
        layout: @MainActor () -> TISInputSource? = currentKeyboardLayout
    ) throws -> KeyChord? {
        let parts = key.split(separator: "+", omittingEmptySubsequences: false).map(String.init)
        let names = Array(parts.dropLast())
        guard Set(names).count == names.count, names.allSatisfy({ modifiers[$0] != nil }) else {
            throw DriverError("invalid modifiers: \(key)", code: .invalidRequest)
        }
        guard let name = parts.last else { throw DriverError("unsupported key: \(key)", code: .invalidRequest) }
        if let code = namedKeys[name] {
            return KeyChord(code: code, modifiers: names, keyboardType: nil)
        }
        let literal = ["literal-plus": "+", "?": "?"][name]
        guard literal != nil || printableKeys[name] != nil else {
            throw DriverError("unsupported key: \(key)", code: .invalidRequest)
        }
        let glyph = literal ?? name
        let explicitShift = names.contains("shift")
        // Command and Ctrl can each select a distinct letter layout. Option
        // modifies the located key, as does explicit Shift on a base key
        // (Shift+1). The final '+' and '?' instead request the literal glyph.
        let command = names.contains("super")
        let control = names.contains("ctrl") && glyph.utf8.first.map { (97...122).contains($0) } == true
        return try withKeyboardLayout(layout(), asciiFallback: false) { layout, keyboardType in
            guard let key = glyphKey(glyph, requiresShift: literal != nil && explicitShift, translate: { code, shifted in
                @MainActor func character(shifted: Bool, command: Bool) -> String? {
                    translatedCharacter(layout: layout, keyboardType: keyboardType, code: code, shifted: shifted,
                        command: command, control: control, textInput: false)
                }
                let value = character(shifted: shifted, command: command)
                // US Command+Shift+/ reports "/" even though the shortcut for
                // "?" still uses Shift+/. Recover the key's shifted symbol
                // only when Command preserves this exact base key.
                if value != glyph, shifted, command, !control, let value,
                    value == character(shifted: false, command: true),
                    value == character(shifted: false, command: false)
                {
                    return character(shifted: true, command: false)
                }
                return value
            }) else {
                throw DriverError("the current keyboard layout has no matching typing key for \(glyph)", code: .inputUnavailable)
            }
            return KeyChord(code: key.code, modifiers: key.shifted && !explicitShift ? names + ["shift"] : names,
                keyboardType: keyboardType)
        }
    }

    /// Validation must happen before an element command performs focus preparation.
    static func validateKey(_ key: String) throws { _ = try chord(key) }

    static func applicationCommandCode(_ key: String) throws -> CGKeyCode? {
        let encoded = try chord(key)
        // The menu unit already requires a Command + lowercase letter. Its
        // key code must come from the same Command layout used for dispatch.
        return encoded.modifiers == ["super"] && encoded.keyboardType != nil ? encoded.code : nil
    }

    /// Consume before awaiting: failed handoff never replays a key prefix or
    /// repeats the sequence's before-input preparation.
    @MainActor final class FirstKeyDown {
        private var pending = true

        func run(_ body: (@MainActor () async throws -> Void)?) async throws {
            guard pending else { return }
            pending = false
            try await body?()
        }
    }

    /// Allocate the complete chord before any preparation or key-down. Both
    /// App/Element and desktop units share Return's ordinary text encoding.
    static func keyEvents(_ chord: KeyChord, source: CGEventSource) throws -> (downs: [CGEvent], ups: [CGEvent]) {
        if let keyboardType = chord.keyboardType { source.keyboardType = keyboardType }
        let names = chord.modifiers
        let codes = names.map { modifiers[$0]!.0 } + [chord.code]
        var downs = [CGEvent](), ups = [CGEvent]()
        for (index, item) in codes.enumerated() {
            guard let down = CGEvent(keyboardEventSource: source, virtualKey: item, keyDown: true),
                let up = CGEvent(keyboardEventSource: source, virtualKey: item, keyDown: false)
            else { throw DriverError("cannot create keyboard events") }
            if item == CGKeyCode(kVK_Return) {
                var character = UniChar(kReturnCharCode)
                down.keyboardSetUnicodeString(stringLength: 1, unicodeString: &character)
                up.keyboardSetUnicodeString(stringLength: 1, unicodeString: &character)
            }
            down.flags = names.prefix(min(index + 1, names.count)).reduce(CGEventFlags()) { $0.union(modifiers[$1]!.1) }
            up.flags = names.prefix(min(index, names.count)).reduce(CGEventFlags()) { $0.union(modifiers[$1]!.1) }
            downs.append(down)
            ups.append(up)
        }
        return (downs, ups)
    }

    static func sustainKey(
        preciseRelease: Bool, opportunity: (@MainActor (TimeInterval) -> Void)? = nil,
        clock: @MainActor () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        waitPrecisely: @MainActor (Int) async throws -> Void = { try await NativeDirectedInputDelay.wait($0) }
    ) async throws {
        guard preciseRelease, let opportunity else {
            // A delayed shortcut release also keeps the user's keystrokes
            // pointed at the borrowed document. Only a qualified paste can
            // use the hold to inspect an editor.
            if preciseRelease || NativeForegroundRestorationScope.current?.borrowingLocalWindow == true {
                try await waitPrecisely(15)
            } else {
                try await Task.sleep(for: .milliseconds(15))
            }
            return
        }
        let release = clock() + 0.015
        try await waitPrecisely(2)
        try Task.checkCancellation()
        // One observation may use part of this same key hold. Leave room
        // for cleanup and retain the original minimum even on a fast return.
        let deadline = release - 0.005
        if clock() < deadline { opportunity(deadline) }
        let remaining = release - clock()
        if remaining > 0 { try await waitPrecisely(Int(ceil(remaining * 1000))) }
        try Task.checkCancellation()
    }

    /// Selected primitive: no target search, focus preparation, activation,
    /// fallback, or post-input focus requirement. The caller checks its exact
    /// receiver before every down; releases always use the captured route.
    /// The typed delivery distinguishes original App scope from explicitly
    /// authorized desktop input; a missing recipient cannot select global input.
    static func preparedKey(
        _ key: String, delivery: NativeKeyboardDelivery, validate: @escaping @MainActor () async throws -> Void,
        onDispatch: @escaping NativeUnitBoundary.Dispatch, onPosted: @escaping @MainActor () -> Void,
        onCleanupUnknown: @escaping () -> Void,
        beforeFirstKeyDown: (@MainActor () async throws -> Void)? = nil,
        preciseRelease: Bool = false, onMainKeyPosted: (@MainActor (AXUIElement?) -> Void)? = nil,
        duringHold: (@MainActor (TimeInterval) -> Void)? = nil,
        onReleased: (@MainActor () -> Void)? = nil
    ) async throws {
        let encoded = try chord(key)
        let source = try source()
        let events = try keyEvents(encoded, source: source)
        var index = 0
        var checkedFocus: AXUIElement?
        let captureFocus: (@MainActor (AXUIElement?) -> Void)?
        if onMainKeyPosted != nil && delivery.processRecipient != nil {
            captureFocus = { focus in checkedFocus = focus }
        } else {
            captureFocus = nil
        }
        try await withPreparedRoute(
            source: source, delivery: delivery, validate: validate, onDispatch: { receiver in
                try onDispatch { try encoded.validateDown(at: index, receiver: receiver) { try sampleChord(key) } }
            }, onPosted: onPosted,
            onCleanupUnknown: onCleanupUnknown, beforeFirstKeyDown: beforeFirstKeyDown,
            onValidatedFocus: captureFocus
        ) { press, release in
            for event in events.downs.indices {
                index = event
                try await press(events.downs[event], events.ups[event], nil)
            }
            // A posted modifier alone cannot trigger the requested chord.
            // Record the main down before cancellation can interrupt release.
            onMainKeyPosted?(checkedFocus)
            try await sustainKey(preciseRelease: preciseRelease, opportunity: duringHold)
            try release()
            onReleased?()
        }
    }

    /// The selected receiver supplies either Unicode delivery or a complete
    /// plan of literal layout keys. Both keep the original paired-input scope.
    static func preparedText(
        _ text: String, delivery: NativeKeyboardDelivery, applicationPID: pid_t?,
        validate: @escaping @MainActor () async throws -> Void, onDispatch: @escaping NativeUnitBoundary.Dispatch,
        onPosted: @escaping @MainActor () -> Void, onCleanupUnknown: @escaping () -> Void,
        beforeFirstKeyDown: (@MainActor () async throws -> Void)? = nil,
        savePanelPath: (@MainActor (String) throws -> NativeSavePanelPathContinuation.Proof?)? = nil,
        attachedEditor: (@MainActor () throws -> NativeAppEditorHandoff.Proof?)? = nil,
        preserveCharacters: Bool = false, completionEditor: AXUIElement? = nil
    ) async throws {
        try validateText(text)
        var prepareFirst = beforeFirstKeyDown
        if let completionEditor, savePanelPath == nil, attachedEditor == nil,
            let pair = try NativeCompletionText.prepare(text, editor: completionEditor, delivery: delivery)
        {
            // Preparation belongs to the first requested key, even if the
            // extra Unicode client becomes unavailable before dispatch.
            try await prepareFirst?()
            prepareFirst = nil
            var posted = false
            do {
                try await preparedAtomicText(
                    pair.events, delivery: pair.delivery, applicationPID: applicationPID, validate: validate,
                    onDispatch: onDispatch, onPosted: {
                        posted = true
                        onPosted()
                    }, onCleanupUnknown: onCleanupUnknown)
                return
            } catch is NativeCompletionText.Unavailable where !posted {
                try RequestDiagnostics.checkCancellation()
            }
        }
        let layout = delivery.processRecipient?.layoutText
        let source = try source(), ascii = layout == nil ? asciiKeys() : [:]
        // Spotlight queries are recorded as preparation but use the same
        // explicitly authorized HID stream as direct desktop text.
        let fastText = delivery.isGlobal && NativeInputAuthorization.globalInputRequested && applicationPID == nil
        var postedPrefix = ""
        var releasedContent = false
        let nextPath: (@MainActor () async throws -> NativeSavePanelPathContinuation.Proof?)?
        if let savePanelPath {
            nextPath = { try await savePanelPathReceiver(after: postedPrefix, resolve: savePanelPath) }
        } else { nextPath = nil }
        let nextEditor: (@MainActor () throws -> NativeAppEditorHandoff.Proof?)?
        if let attachedEditor {
            nextEditor = { try releasedContent ? attachedEditor() : nil }
        } else { nextEditor = nil }
        try await withPreparedRoute(
            source: source, delivery: delivery, validate: validate, onDispatch: onDispatch, onPosted: onPosted,
            onCleanupUnknown: onCleanupUnknown, beforeFirstKeyDown: prepareFirst,
            savePanelPath: nextPath, attachedEditor: nextEditor, typingText: true
        ) { press, release in
            @MainActor func send(_ down: CGEvent, _ up: CGEvent, _ notBefore: TimeInterval?) async throws {
                try await press(down, up, notBefore)
                // Keep release behind a bounded provider round trip. This is
                // delivery settling, not a post-input focus or value assertion.
                let settlePID = savePanelPath == nil ? applicationPID : delivery.processRecipient?.pid
                if let settlePID {
                    let root = AXUIElementCreateApplication(settlePID)
                    AXUIElementSetMessagingTimeout(root, 0.2)
                    var ignored: CFTypeRef?
                    _ = AXUIElementCopyAttributeValue(root, kAXFocusedUIElementAttribute as CFString, &ignored)
                } else {
                    // Preserve one checked down/up pair per scalar. A global HID
                    // stream has no directed receiver hand-off between letters.
                    try await waitForScalarRelease(fastText: fastText)
                }
                try release()
                releasedContent = true
            }
            try await sendTextPairs(text, separation: fastText ? 0 : 0.010, sendComposed: { value, notBefore in
                guard preserveCharacters, layout == nil, let first = value.unicodeScalars.first,
                    let pair = try atomicTextEvents(value, source: source, key: ascii[String(first)])
                else { return false }
                try await send(pair.down, pair.up, notBefore)
                return true
            }) { scalar, notBefore in
                let (down, up) = try layout?.events(for: scalar, source: source) ?? unicodeEvents(
                    scalar, source: source, key: ascii[String(scalar)], foreground: delivery.isGlobal)
                try await send(down, up, notBefore)
                if savePanelPath != nil { postedPrefix.unicodeScalars.append(scalar) }
            }
        }
    }

    static func acceptsCharacterPair(_ character: Character) -> Bool {
        let scalars = character.unicodeScalars
        return !scalars.dropFirst().isEmpty && character.utf16.count <= 20
            && !scalars.contains(where: { $0.properties.generalCategory == .control })
    }

    /// A text field may advance focus or veto input after each character.
    /// Keep a composed character in one pair when the literal route supports it.
    /// Only decline before posting. A failed down or release must propagate.
    static func sendTextPairs(
        _ text: String, separation: TimeInterval = 0.010,
        sendComposed: (String, TimeInterval?) async throws -> Bool = { _, _ in false },
        sendPair: (Unicode.Scalar, TimeInterval?) async throws -> Void
    ) async throws {
        var notBefore: TimeInterval?
        for character in text {
            if acceptsCharacterPair(character), try await sendComposed(String(character), notBefore) {
                notBefore = ProcessInfo.processInfo.systemUptime + separation
                continue
            }
            for scalar in character.unicodeScalars {
                try await sendPair(scalar, notBefore)
                notBefore = ProcessInfo.processInfo.systemUptime + separation
            }
        }
    }

    static func savePanelPathReceiver(
        after releasedPrefix: String,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        pause: (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) },
        resolve: (String) throws -> NativeSavePanelPathContinuation.Proof?
    ) async throws -> NativeSavePanelPathContinuation.Proof? {
        guard releasedPrefix == "/" else { return try resolve(releasedPrefix) }
        // The recognized SavePanel can open Go To after a slash. Its previous
        // name field can still appear focused before the new receiver is published.
        // Do not let that transient state authorize the next scalar.
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, now() + 0.25)
        while now() < deadline {
            try RequestDiagnostics.checkCancellation()
            if let proof = try resolve(releasedPrefix) {
                try RequestDiagnostics.checkCancellation()
                return proof
            }
            let remaining = deadline - now()
            guard remaining > 0 else { break }
            try await pause(min(0.025, remaining))
        }
        try RequestDiagnostics.checkCancellation()
        throw DriverError(
            "Go To did not confirm the path receiver after the slash; remaining text was not sent", code: .inputUnavailable)
    }

    struct AtomicTextEvents {
        let source: CGEventSource
        let down: CGEvent
        let up: CGEvent
    }

    /// Allocate and verify the selected whole-string encoding before a
    /// replacement changes selection. A lossy event removes only this recipe.
    static func atomicTextEvents(
        _ text: String, source: CGEventSource, key: (CGKeyCode, CGEventFlags)? = nil, foreground: Bool = false
    ) throws -> AtomicTextEvents? {
        guard !text.isEmpty else { return nil }
        try validateText(text)
        let (down, up) = try unicodeEvents(text, source: source, key: key, foreground: foreground)
        let expected = Array(text.utf16)
        for event in [down, up] {
            var count = 0
            event.keyboardGetUnicodeString(maxStringLength: 0, actualStringLength: &count, unicodeString: nil)
            guard count == expected.count else { return nil }
            var actual = [UniChar](repeating: 0, count: count)
            event.keyboardGetUnicodeString(
                maxStringLength: actual.count, actualStringLength: &count, unicodeString: &actual)
            guard actual == expected else { return nil }
        }
        return AtomicTextEvents(source: source, down: down, up: up)
    }

    static func prepareAtomicText(_ text: String, foreground: Bool) throws -> AtomicTextEvents? {
        guard let first = text.unicodeScalars.first else { return nil }
        return try atomicTextEvents(text, source: source(), key: asciiKeys()[String(first)], foreground: foreground)
    }

    /// A field may advance focus once its final character arrives. Split only
    /// between complete characters, except when one exceeds the existing limit.
    /// Each fragment still verifies both events and revalidates the receiver.
    static func prepareTextFragments(_ text: String, foreground: Bool) throws -> [AtomicTextEvents]? {
        let capacity = 20
        var fragments = [AtomicTextEvents](), pending = "", units = 0
        func append(_ character: Character) throws -> Bool {
            let width = character.utf16.count
            if units + width > capacity {
                guard let events = try prepareAtomicText(pending, foreground: foreground) else { return false }
                fragments.append(events)
                pending = ""
                units = 0
            }
            pending.append(character)
            units += width
            return true
        }
        for character in text {
            if character.utf16.count <= capacity {
                guard try append(character) else { return nil }
            } else {
                for scalar in character.unicodeScalars {
                    guard try append(Character(scalar)) else { return nil }
                }
            }
        }
        if !pending.isEmpty {
            guard let events = try prepareAtomicText(pending, foreground: foreground) else { return nil }
            fragments.append(events)
        }
        return fragments
    }

    /// One selected Unicode string, with the same receiver, mutation barrier,
    /// paired release and delivery settling as ordinary keyboard text.
    static func preparedAtomicText(
        _ events: AtomicTextEvents, delivery: NativeKeyboardDelivery, applicationPID: pid_t?,
        validate: @escaping @MainActor () async throws -> Void, onDispatch: @escaping NativeUnitBoundary.Dispatch,
        onPosted: @escaping @MainActor () -> Void, onCleanupUnknown: @escaping () -> Void
    ) async throws {
        try await withPreparedRoute(
            source: events.source, delivery: delivery, validate: validate, onDispatch: onDispatch, onPosted: onPosted,
            onCleanupUnknown: onCleanupUnknown
        ) { press, release in
            try await press(events.down, events.up, nil)
            if let applicationPID {
                let root = AXUIElementCreateApplication(applicationPID)
                AXUIElementSetMessagingTimeout(root, 0.2)
                var ignored: CFTypeRef?
                _ = AXUIElementCopyAttributeValue(root, kAXFocusedUIElementAttribute as CFString, &ignored)
            } else {
                try await Task.sleep(for: .milliseconds(10))
            }
            try await releaseAtomicText(release)
        }
    }

    static func releaseAtomicText(_ release: () throws -> Void) async throws {
        try release()
        // This pair is complete. PairedInput still settles the release, and
        // any subsequent fragment checks cancellation before its own down.
        try? await Task.sleep(for: .milliseconds(10))
    }

    static func unicodeEvents(
        _ scalar: Unicode.Scalar, source: CGEventSource, key: (CGKeyCode, CGEventFlags)? = nil, foreground: Bool = false
    ) throws -> (CGEvent, CGEvent) {
        try unicodeEvents(String(scalar), source: source, key: key, foreground: foreground)
    }

    private static func unicodeEvents(
        _ text: String, source: CGEventSource, key: (CGKeyCode, CGEventFlags)?, foreground: Bool
    ) throws -> (CGEvent, CGEvent) {
        let (code, flags) = key ?? (0, CGEventFlags())
        guard var down = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: true),
            var up = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: false)
        else { throw DriverError("cannot create Unicode input events") }
        // Retain the single UTF-16 unit on both events when AppKit would
        // otherwise retranslate the release using the fallback key code.
        if !foreground, key == nil, text.utf16.count == 1 {
            func literal(_ kind: NSEvent.EventType, matching event: CGEvent) -> CGEvent? {
                guard let copy = NSEvent.keyEvent(
                    with: kind, location: .zero, modifierFlags: [], timestamp: 0, windowNumber: 0, context: nil,
                    characters: text, charactersIgnoringModifiers: text, isARepeat: false, keyCode: code)?.cgEvent?.copy()
                else { return nil }
                copy.setSource(source)
                copy.timestamp = event.timestamp
                copy.location = event.location
                copy.setIntegerValueField(
                    .keyboardEventKeyboardType, value: event.getIntegerValueField(.keyboardEventKeyboardType))
                return copy
            }
            if let press = literal(.keyDown, matching: down), let release = literal(.keyUp, matching: up) {
                down = press
                up = release
            }
        }
        down.flags = flags
        // Shift describes the character; global release must clear session
        // flags. Process-addressed events retain the character's full metadata.
        up.flags = foreground ? [] : flags
        let units = Array(text.utf16)
        units.withUnsafeBufferPointer { buffer in
            down.keyboardSetUnicodeString(stringLength: buffer.count, unicodeString: buffer.baseAddress!)
            up.keyboardSetUnicodeString(stringLength: buffer.count, unicodeString: buffer.baseAddress!)
        }
        return (down, up)
    }

    static func promptGlobalDelivery(_ delivery: NativeKeyboardDelivery, text: Bool, preparing: Bool) -> Bool {
        // A paste handoff must keep the shared clipboard alive through its
        // original drain. Direct chords and text own no such resource.
        (text || !preparing) && delivery.isGlobal && NativeInputAuthorization.globalInputRequested
    }

    static func waitForScalarRelease(
        fastText: Bool, sleep: (Duration) async throws -> Void = { try await Task.sleep(for: $0) }
    ) async throws {
        if fastText {
            // HID preserves the down/up ordering. Let cancellation run, then
            // validate the live receiver again before every subsequent down.
            await Task.yield()
            try Task.checkCancellation()
        } else {
            try await sleep(.milliseconds(10))
        }
    }

    private static func withPreparedRoute(
        source: CGEventSource, delivery: NativeKeyboardDelivery, validate: @escaping @MainActor () async throws -> Void,
        onDispatch: @escaping NativeUnitBoundary.Dispatch, onPosted: @escaping @MainActor () -> Void,
        onCleanupUnknown: @escaping () -> Void,
        beforeFirstKeyDown: (@MainActor () async throws -> Void)? = nil,
        savePanelPath: (@MainActor () async throws -> NativeSavePanelPathContinuation.Proof?)? = nil,
        attachedEditor: (@MainActor () throws -> NativeAppEditorHandoff.Proof?)? = nil,
        onValidatedFocus: (@MainActor (AXUIElement?) -> Void)? = nil, typingText: Bool = false,
        send:
            @MainActor (
                _ press: @MainActor (CGEvent, CGEvent, TimeInterval?) async throws -> Void,
                _ release: @MainActor () throws -> Void
            ) async throws -> Void
    ) async throws {
        try delivery.requireAdmission()
        let recipient = delivery.processRecipient
        let process = recipient.flatMap { NativeProcessIdentity.read($0.pid) }
        guard recipient == nil || process != nil else {
            throw DriverError("keyboard recipient is no longer identifiable", code: .staleTarget)
        }
        var activeDelivery = delivery
        let direct = promptGlobalDelivery(delivery, text: typingText, preparing: beforeFirstKeyDown != nil)
        let prompt = delivery.promptDrain(
            typingText: typingText, borrowingWindow: NativeForegroundRestorationScope.current?.borrowingLocalWindow == true)
        let pair = PairedInput<CGEvent>(
            source: source,
            post: { activeDelivery.post($0, checking: {}) },
            canRelease: { activeDelivery.canRelease(expectedProcess: process) },
            skipped: onCleanupUnknown, settle: {
                await NativeDirectedInputDelay.settleDelivery(
                    prompt: prompt || direct, minimumMs: direct ? 8 : 30)
            })
        func checkOriginalEndpoint() throws {
            guard recipient.map({ NativeProcessIdentity.read($0.pid) == process }) ?? true else {
                throw DriverError("keyboard receiving process changed", code: .staleTarget)
            }
            let focus = try recipient?.validateFocus()
            if let layout = recipient?.layoutText, LayoutText.Source.current() != layout.source {
                throw DriverError("the active layout changed before the literal text key", code: .inputUnavailable)
            }
            onValidatedFocus?(focus)
        }
        var checkEndpoint: @MainActor () throws -> Void = checkOriginalEndpoint
        func usePath(_ proof: NativeSavePanelPathContinuation.Proof) throws {
            guard let recipient, proof.authorizes(recipient, lifetime: process),
                NativeProcessIdentity.read(recipient.pid) == process
            else { throw DriverError("the Go To keyboard service changed", code: .staleTarget) }
            checkEndpoint = proof.validateFocus
            // This callback is supplied only to literal text. Its prefix
            // includes only released pairs, so no held event can be retargeted.
            activeDelivery = .process(proof.recipient)
        }
        let firstDown = FirstKeyDown()
        try await pair.run {
            try await send(
                { down, up, notBefore in
                    try await firstDown.run(beforeFirstKeyDown)
                    try await pair.validateKeyDown(notBefore: notBefore) {
                        if let editor = try attachedEditor?() {
                            guard let recipient, editor.authorizes(recipient, lifetime: process) else {
                                throw DriverError("the attached editor changed keyboard process", code: .staleTarget)
                            }
                            checkEndpoint = editor.validateFocus
                            activeDelivery = .process(editor.recipient)
                            return
                        }
                        if let path = try await savePanelPath?() { try usePath(path); return }
                        do {
                            try await validate()
                            checkEndpoint = checkOriginalEndpoint
                            // This specialized path can appear during a provider read.
                            // Preserve its bounded transition before the final synchronous check.
                            if savePanelPath != nil { try checkOriginalEndpoint() }
                        } catch {
                            // The modal/focus change may arrive during ordinary
                            // validation. Only the same exact path proof can
                            // handle it; all other errors keep their meaning.
                            guard let failure = error as? any ClassifiedFailure,
                                [.blockedByModal, .staleTarget, .inputUnavailable].contains(failure.code),
                                let path = try await savePanelPath?()
                            else { throw error }
                            try usePath(path)
                        }
                    }
                    try pair.press(release: up) {
                        try activeDelivery.post(down, checking: { try onDispatch(checkEndpoint) })
                    }
                    onPosted()
                }, { try pair.release() })
        }
    }
}
