// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A destination retained for one foreground input. WindowServer still routes the physical events.
@MainActor final class NativeGlobalClickTarget {
    private let application: NSRunningApplication
    private let window: CGWindowID?
    private let windowElement: AXUIElement?
    private let element: AXUIElement?
    private let resolveChoice: (() throws -> NativeQtComboChoice?)?
    private var presentedChoice: NativeQtComboChoice?
    let point: () throws -> CGPoint

    init(application: NSRunningApplication, window: CGWindowID?, windowElement: AXUIElement?,
         element: AXUIElement?, resolveChoice: (() throws -> NativeQtComboChoice?)? = nil,
         point: @escaping () throws -> CGPoint) {
        self.application = application
        self.window = window
        self.windowElement = windowElement
        self.element = element
        self.resolveChoice = resolveChoice
        self.point = point
    }

    enum Exposure: Equatable {
        case target, otherWindow(CGWindowID), otherControl, unresolved

        init(window: CGWindowID, hit: CGWindowID?) {
            guard let hit else { self = .unresolved; return }
            self = hit == window ? .target : .otherWindow(hit)
        }

        func acceptsChoice(window: CGWindowID, owner: CGWindowID, popup: CGWindowID,
                           confirms: () throws -> Bool) rethrows -> Bool {
            guard window == owner, self == .otherWindow(popup) else { return false }
            return try confirms()
        }

        var failure: String {
            switch self {
            case .target: "the target point is exposed while another application holds the foreground"
            case .otherWindow(let id): "window \(id) receives the screen point of the requested window"
            case .otherControl: "another control receives the requested screen point"
            case .unresolved: "the input receiver at the requested screen point could not be identified"
            }
        }
    }

    private func exposure(at point: CGPoint) -> Exposure {
        if let window { return Exposure(window: window, hit: BackgroundEvents.inputWindow(at: point)) }
        // Some system controls (e.g. a menu bar item) have no AX window.
        guard let element, let hit = NativeInputWindowQuery.pointHit(at: point).element else { return .unresolved }
        return CFEqual(hit, element) ? .target : .otherControl
    }

    /// A web hit can be the static text inside a button, or the previous
    /// renderer answer while the current move propagates. Recheck before
    /// each unheld event, including button-down. Do not gate raw coordinates,
    /// container clicks or an unknown AX hit on support for this query.
    private static let controls: Set<String> = [
        kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXPopUpButtonRole, "AXLink"
    ]
    private lazy var checkControl: Bool = {
        guard window != nil, let element, let role = AXAccess.read(element, kAXRoleAttribute).value as? String
        else { return false }
        return Self.controls.contains(role)
    }()
    private var offset: CGPoint?
    private static let alternatives = [(0.2, 0.5), (0.8, 0.5), (0.5, 0.2), (0.5, 0.8)]

    private func receiver(at point: CGPoint, target: AXUIElement) -> Exposure {
        guard var node = NativeInputWindowQuery.pointHit(at: point).element else { return .unresolved }
        for _ in 0..<4 {
            if node == target { return .target }
            guard let role = AXAccess.read(node, kAXRoleAttribute).value as? String else { break }
            if Self.controls.contains(role) { return .otherControl }
            guard [kAXStaticTextRole, kAXImageRole, kAXGroupRole].contains(role),
                let parent = AXAccess.element(node, kAXParentAttribute) else { break }
            node = parent
        }
        return .unresolved
    }

    func clickPoint() throws -> CGPoint {
        if let choice = presentedChoice {
            let at = try point()
            guard let window, BackgroundTarget(application).isForeground,
                  try exposure(at: at).acceptsChoice(window: window, owner: choice.ownerID, popup: choice.popupID,
                                                    confirms: choice.confirms),
                  let hit = NativeInputWindowQuery.pointHit(at: at, application: choice.pid).element,
                  CFEqual(hit, choice.element)
            else { throw DriverError("the original popup choice is no longer exposed", code: .inputUnavailable) }
            return at
        }
        guard checkControl || offset != nil, let element else { return try exposedPoint() }
        let center = try point()
        let at = offset.map { CGPoint(x: center.x + $0.x, y: center.y + $0.y) } ?? center
        let status = exposure(at: at)
        if status == .target {
            let current = receiver(at: at, target: element)
            if current == .target || (current == .unresolved && offset == nil) { return at }
        }
        guard let frame = AXAccess.frame(element) else {
            throw DriverError(Exposure.otherControl.failure, code: .inputUnavailable)
        }
        for (dx, dy) in Self.alternatives + [(0.5, 0.5)] {
            let candidate = CGPoint(x: frame.minX + frame.width * dx, y: frame.minY + frame.height * dy)
            guard exposure(at: candidate) == .target, receiver(at: candidate, target: element) == .target
            else { continue }
            offset = CGPoint(x: candidate.x - center.x, y: candidate.y - center.y)
            return candidate
        }
        let failure = status == .target ? Exposure.otherControl : status
        throw DriverError(failure.failure, code: .inputUnavailable)
    }

    func exposedPoint() throws -> CGPoint {
        let at = try point()
        let hit = exposure(at: at)
        guard hit == .target else { throw DriverError(hit.failure, code: .inputUnavailable) }
        return at
    }

    private func originalWindow(_ id: CGWindowID) -> AXUIElement? {
        if let windowElement, BackgroundEvents.nativeWindowID(windowElement) == id { return windowElement }
        let root = AXUIElementCreateApplication(application.processIdentifier)
        AXMessaging.configure(root, timeout: 0.1)
        return AXAccess.elements(root, kAXWindowsAttribute, limit: 256)?.first { BackgroundEvents.nativeWindowID($0) == id }
    }

    // A transient editor may itself be the native window. Keep the exact
    // retained identity, even if a different editor has the same window ID.
    func matchesEditor(_ editor: AXUIElement, role: String?, id: CGWindowID?) -> Bool {
        guard let window, let element, let windowElement,
              role == kAXTextFieldRole || role == kAXTextAreaRole else { return false }
        return id == window && CFEqual(element, windowElement) && CFEqual(editor, element)
    }

    private func windowExposure(allowEditor: Bool = true) -> Exposure {
        guard let window else { return .target }
        guard let focused = NativeForegroundWindow.focused(application.processIdentifier) else {
            guard allowEditor, element != nil,
                  NSWorkspace.shared.frontmostApplication?.processIdentifier == application.processIdentifier
            else { return .unresolved }
            let root = AXUIElementCreateApplication(application.processIdentifier)
            AXUIElementSetMessagingTimeout(root, 0.05)
            guard let editor = AXAccess.element(root, kAXFocusedUIElementAttribute) else { return .unresolved }
            let role = AXAccess.read(editor, kAXRoleAttribute).value as? String
            let id = BackgroundEvents.nativeWindowID(editor)
            return matchesEditor(editor, role: role, id: id) ? .target : .unresolved
        }
        if let windowElement, CFEqual(windowElement, focused.element) { return .target }
        return Exposure(window: window, hit: focused.id)
    }

    private var focused: Bool {
        guard let element else { return true }
        let root = AXUIElementCreateApplication(application.processIdentifier)
        if let current = AXAccess.element(root, kAXFocusedUIElementAttribute), CFEqual(current, element) { return true }
        return AXAccess.read(element, kAXFocusedAttribute).value as? Bool == true
    }

    func checkReceiver(requireFocus: Bool = true) throws {
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == application.processIdentifier else {
            throw DriverError("the application lost the foreground before keyboard delivery", code: .inputUnavailable)
        }
        guard windowExposure() == .target else {
            throw DriverError("the original window does not have keyboard focus", code: .inputUnavailable)
        }
        if requireFocus && !focused {
            throw DriverError("the requested control does not have keyboard focus", code: .inputUnavailable)
        }
    }

    /// A focus click is only appropriate on an editor, never on an arbitrary
    /// focusable control (which could submit a form or toggle a setting).
    private func editorPoint(_ editor: AXUIElement) throws -> CGPoint {
        let at = try exposedPoint()
        if let hit = NativeInputWindowQuery.pointHit(at: at).element, !CFEqual(hit, editor) {
            let role = AXAccess.read(hit, kAXRoleAttribute).value as? String
            guard role == kAXStaticTextRole, let parent = AXAccess.element(hit, kAXParentAttribute),
                  CFEqual(parent, editor) else {
                throw DriverError("another control receives the editor focus click", code: .inputUnavailable)
            }
        }
        return at
    }

    private func clickEditor(_ editor: AXUIElement, at start: CGPoint, intent: NativeKeyboardIntent.Kind,
                             receipt: NativeExecutionReceipt, check: @escaping @MainActor () throws -> Void) async throws {
        let guardWindow: @MainActor () throws -> Void = {
            try check()
            try self.checkReceiver(requireFocus: false)
        }
        let access = NativePointerFocusUnit.PreparationAccess(
            ready: { self.focused }, selection: { NativePointerFocusUnit.selection(of: editor) },
            preparePointer: {}, clickPointer: {
                try await NativeGlobalInputUnit.clickToFocus(at: start, receipt: receipt) {
                    try guardWindow()
                    try NativePointerFocusUnit.stopIfFocused(self.focused)
                    return try self.editorPoint(editor)
                }
            }, receives: {
                // The editor and key window can publish their focus changes on
                // different turns. Re-sample both without posting a second down.
                self.focused && self.windowExposure() == .target && BackgroundTarget(self.application).isForeground
            },
            selectionWritable: { AXAccess.writable(editor, kAXSelectedTextRangeAttribute).value == true },
            restoreSelection: { range in
                var original = range
                guard let value = AXValueCreate(.cfRange, &original) else {
                    throw DriverError("cannot encode the editor selection", code: .inputUnavailable)
                }
                try check()
                try self.checkReceiver()
                return AXMessaging.setAttributeValue(editor, kAXSelectedTextRangeAttribute as CFString, value) {
                    receipt.recordPreparation("restore original caret after focus click")
                }
            })
        try await NativePointerFocusUnit.prepareEditor(
            preservesSelection: [.insert, .paste, .key].contains(intent), access: access, check: check,
            wait: { try await Task.sleep(for: .milliseconds(20)) })
    }

    func prepareReceiver(receipt: NativeExecutionReceipt, check: @escaping @MainActor () throws -> Void,
                         intent: NativeKeyboardIntent.Kind?) async throws {
        _ = try await prepare(at: .zero, receipt: receipt, check: check, keyboard: true)
        if let intent, let element, !focused {
            try await NativeInputActivity.$stage.withValue(.preparation) {
                let role = AXAccess.read(element, kAXRoleAttribute).value as? String
                let editor = (role == kAXTextFieldRole || role == kAXTextAreaRole)
                    && AXAccess.enabled(element) != false && AXAccess.read(element, "AXEditable").value as? Bool != false
                // Replacement owns the entire value. A physical click can position
                // the caret anywhere before select-all, without a separate AX wait.
                var mayClick = editor
                if editor, intent == .replace, let at = try? editorPoint(element) {
                    mayClick = false
                    do {
                        try await clickEditor(element, at: at, intent: intent, receipt: receipt, check: check)
                        return
                    } catch is NativePreparationUnavailable {
                        // Some controls require an explicit focus request even after a click.
                        try checkReceiver(requireFocus: false)
                    }
                }
                try check()
                _ = AXMessaging.setAttributeValue(element, kAXFocusedAttribute as CFString, kCFBooleanTrue,
                                                  window: window, timeout: 0.15) {
                    receipt.recordPreparation("focus requested control")
                }
                let started = ProcessInfo.processInfo.systemUptime
                let deadline = min(RequestDiagnostics.deadline ?? .infinity, started + 0.4)
                while !focused && ProcessInfo.processInfo.systemUptime < deadline {
                    try check()
                    if mayClick, ProcessInfo.processInfo.systemUptime - started >= 0.035 {
                        mayClick = false
                        if let at = try? editorPoint(element) {
                            try await clickEditor(element, at: at, intent: intent, receipt: receipt, check: check)
                            return
                        }
                    }
                    try await Task.sleep(for: .milliseconds(12))
                }
            }
        }
        try checkReceiver(requireFocus: intent != nil)
    }

    /// An AX hit on a child counts for the target. A hit on a coarse parent,
    /// missing ancestry or a dialog boundary supplies no evidence of coverage.
    static func coveredHit<Node: Equatable>(hit: Node, target: Node, path: inout [Node],
                                            parent: (Node) -> Node?) -> Exposure {
        if hit == target { return .target }
        if path.isEmpty {
            path = [target]
            while path.count < 16, let node = path.last, let next = parent(node) { path.append(next) }
        }
        if path.contains(hit) { return .unresolved }
        var node = hit
        for _ in 0..<16 {
            guard let next = parent(node) else { break }
            if next == target { return .target }
            if path.contains(next) { return .otherControl }
            node = next
        }
        return .unresolved
    }

    private static func activationParent(_ node: AXUIElement) -> AXUIElement? {
        guard let role = AXAccess.read(node, kAXRoleAttribute).value as? String,
              ![kAXWindowRole, kAXSheetRole, kAXApplicationRole, "AXPopover", "AXWebArea"].contains(role),
              AXAccess.read(node, kAXModalAttribute).value as? Bool != true else { return nil }
        let subrole = AXAccess.read(node, kAXSubroleAttribute).value as? String
        guard subrole?.contains("Dialog") != true else { return nil }
        return AXAccess.element(node, kAXParentAttribute)
    }

    /// nil means the complete stencil hit different controls. Unknown samples
    /// preserve normal mouse routing. A positive point wins even after a miss.
    static func pointerLocation(center: CGPoint, frame: () -> CGRect?,
                                hit: (CGPoint) -> Exposure) -> CGPoint? {
        guard hit(center) == .otherControl, let rect = frame(), !rect.isEmpty else { return center }
        var certain = true
        for (dx, dy) in alternatives {
            let at = CGPoint(x: rect.minX + rect.width * dx, y: rect.minY + rect.height * dy)
            switch hit(at) {
            case .target: return at
            case .otherControl: continue
            default: certain = false
            }
        }
        return certain ? nil : center
    }

    private func covered(_ target: AXUIElement) throws -> Bool {
        guard window != nil, windowExposure(allowEditor: false) == .target else { return false }
        let center = try point()
        var path = [AXUIElement]()
        let chosen = Self.pointerLocation(center: center, frame: { AXAccess.frame(target) }) { at in
            guard exposure(at: at) == .target, let node = NativeInputWindowQuery.pointHit(at: at).element
            else { return .unresolved }
            return Self.coveredHit(hit: node, target: target, path: &path, parent: Self.activationParent)
        }
        guard let chosen else { return true }
        if chosen != center { offset = CGPoint(x: chosen.x - center.x, y: chosen.y - center.y) }
        return false
    }

    private static func offeredActions(_ element: AXUIElement) -> [String]? {
        var raw: CFArray?
        guard AXUIElementCopyActionNames(element, &raw) == .success else { return nil }
        return raw as? [String]
    }

    // Only the pre-dispatch capability query may choose the ordinary pointer route.
    // An error during preparation or AXPress is final, even if its effect is unknown.
    static func pressIfOffered(
        _ click: NativePointerIntent, considerPress: () throws -> Bool = { true },
        actions: () -> [String]?, press: () async throws -> Void
    ) async throws -> Bool {
        guard click.kind == .click, click.start == nil, click.button == "left", click.count == 1 else {
            throw DriverError("activation requires one primary element click", code: .invalidRequest)
        }
        guard try considerPress(), actions()?.contains(kAXPressAction) == true else { return false }
        try await press()
        return true
    }

    func pressIfOffered(_ click: NativePointerIntent, preferPress: Bool, receipt: NativeExecutionReceipt,
                        check: @escaping @MainActor () throws -> Void, onCall: () -> Void) async throws -> Bool {
        guard let element else { throw DriverError("activation requires an original element", code: .invalidRequest) }
        return try await Self.pressIfOffered(click, considerPress: {
            try preferPress || self.covered(element)
        }, actions: { Self.offeredActions(element) }) {
            try await prepareReceiver(receipt: receipt, check: check, intent: nil)
            try check()
            let status = AXMessaging.performAction(element, kAXPressAction as CFString, window: window, onCall: onCall)
            guard status == .success else {
                throw DriverError("foreground AXPress returned AX error \(status.rawValue)", code: .inputUnavailable)
            }
        }
    }

    func perform(_ request: NativeObjectIntent, dispatch: () throws -> Void) throws {
        guard let element else { throw DriverError("action requires a control", code: .invalidRequest) }
        guard let actions = Self.offeredActions(element) else {
            throw DriverError("could not read the control's actions", code: .inputUnavailable)
        }
        var name = request.value ?? kAXShowMenuAction
        if request.kind == "openMenu", !actions.contains(name), actions.contains(kAXPressAction),
           NativeMenuCommandPolicy.hasSubmenu(element) == true {
            name = kAXPressAction
        }
        guard actions.contains(name) else {
            throw DriverError("the control does not offer the requested action", code: .inputUnavailable)
        }
        try checkReceiver(requireFocus: false)
        try dispatch()
        let status = AXMessaging.performAction(element, name as CFString, window: window)
        guard status == .success else {
            throw DriverError("foreground action returned AX error \(status.rawValue)", code: .inputUnavailable)
        }
    }

    enum WindowChange: String {
        case activate = "request target application foreground"
        case activateAX = "request target application foreground through accessibility"
        case restore = "restore minimized target window"
        case raise = "raise target window"
        case select = "select target document"
    }

    func prepare(at initial: CGPoint, receipt: NativeExecutionReceipt,
                 check: @escaping @MainActor () throws -> Void, keyboard: Bool = false,
                 activation: Bool = false) async throws -> CGPoint {
        try await prepareWindow(at: initial, keyboard: keyboard, activation: activation, check: check,
                                onCleanupUnknown: receipt.recordCleanupUnknown) {
            receipt.recordPreparation($0.rawValue)
        }
    }

    /// Window preparation alone never changes the selected control or posts input.
    func prepareWindow(at initial: CGPoint, keyboard: Bool, activation: Bool = false,
                       check: @escaping @MainActor () throws -> Void,
                       onCleanupUnknown: @escaping @MainActor () -> Void,
                       record: (WindowChange) -> Void) async throws -> CGPoint {
        func location() throws -> CGPoint { keyboard ? initial : try point() }
        func receiver(at point: CGPoint) -> Exposure { keyboard ? windowExposure() : exposure(at: point) }
        try check()
        let target = BackgroundTarget(application)
        try target.validate(input: true)
        let regularWindow = window != nil && application.activationPolicy == .regular
        var at = initial
        var hit = receiver(at: at)
        // The logical AX window may be the opener's document. A proved list
        // choice belongs to a distinct receiver. Raising the owner can dismiss it.
        // Retain this exact popup through button-down; never adopt a replacement.
        if activation, !keyboard, target.isForeground, case .otherWindow = hit,
           let choice = try resolveChoice?() {
            presentedChoice = choice
            return try clickPoint()
        }
        if !keyboard, !regularWindow, hit == .target { return at }
        var recovery: ForegroundActivation.Recovery?
        defer { recovery?.stop() }
        let activating = !target.isForeground
        if activating {
            if regularWindow { recovery = .watchingPrevious(for: application) }
            _ = try await ForegroundActivation.request(target, check: check, onCleanupUnknown: onCleanupUnknown,
                                                       stage: .preparation)
            record(.activate)
            at = try location()
            hit = receiver(at: at)
        }
        if let window {
            // An exposed document can still spend the first mouse-down selecting itself.
            // Only a positively identified sibling warrants preparing the document's key state.
            let focused = regularWindow ? NativeForegroundWindow.focused(application.processIdentifier)?.id : nil
            // A process switch can move the menu bar and AX focus without
            // bringing its document forward. Check order only on activation,
            // never on the steady-state foreground read path.
            let covered = activating && regularWindow && keyboard && hit == .target
                && NativeUserWindowOrder.rows().map {
                    NativeForegroundWindow.coveredByAnotherApplication(window, in: $0)
                } == true
            if hit != .target || covered || (focused != nil && focused != window),
               let original = originalWindow(window) {
                try NativeForegroundWindow(element: original, id: window).restoreIfMinimized(
                    check: check, onPreparation: { _ in record(.restore) })
                let siblingIsKey = focused != nil && focused != window
                let select = siblingIsKey && AXAccess.read(original, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                if hit != .target || covered || select {
                    try check()
                    NativeInputActivity.$stage.withValue(.preparation) {
                        _ = AXMessaging.performAction(original, kAXRaiseAction as CFString, window: window, timeout: 0.15) {
                            record(.raise)
                        }
                    }
                    if select, NativeForegroundWindow.focused(application.processIdentifier)?.id != window,
                       AXAccess.writable(original, kAXMainAttribute).value == true {
                        try check()
                        NativeInputActivity.$stage.withValue(.preparation) {
                            _ = AXMessaging.setAttributeValue(original, kAXMainAttribute as CFString, kCFBooleanTrue,
                                                              window: window, timeout: 0.15) {
                                record(.select)
                            }
                        }
                    }
                    at = try location()
                    hit = receiver(at: at)
                }
            }
        }
        let started = ProcessInfo.processInfo.systemUptime
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, started + 0.9)
        lazy var applicationAX = AXUIElementCreateApplication(application.processIdentifier)
        while true {
            try check()
            let foreground = target.isForeground
            if hit == .target, foreground || (!keyboard && !regularWindow) { return at }
            if ProcessInfo.processInfo.systemUptime >= deadline {
                throw DriverError(keyboard ? "the original window did not acquire keyboard focus" : hit.failure,
                                  code: .inputUnavailable)
            }
            if try recovery?.prepareForeground(
                started: started, deadline: deadline, application: applicationAX, window: window,
                validate: {
                    try check()
                    try target.validate(input: true)
                    _ = try location()
                    try check()
                }, record: {
                    record(.activateAX)
                }) != true {
                try await Task.sleep(for: .milliseconds(12))
            }
            at = try location()
            hit = receiver(at: at)
        }
    }

}
