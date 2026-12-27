// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A destination retained for one foreground input. WindowServer still routes the physical events.
@MainActor final class NativeGlobalClickTarget {
    private let application: NSRunningApplication
    private let window: CGWindowID?
    private let windowElement: AXUIElement?
    private let element: AXUIElement?
    private let ancestors: [AXUIElement]
    private let interactionSurface: AXUIElement?
    private var attachment: NativeForegroundAttachment<AXUIElement>?
    private typealias ListChoice = NativeForegroundListChoice<AXUIElement, NativeProcessIdentity>
    private var choice: ListChoice?
    let point: () throws -> CGPoint
    private let onInput: (pid_t) -> Void

    init(application: NSRunningApplication, window: CGWindowID?, windowElement: AXUIElement?,
         element: AXUIElement?, ancestors: [AXUIElement] = [], interactionSurface: AXUIElement? = nil,
         onInput: @escaping (pid_t) -> Void = { _ in },
         point: @escaping () throws -> CGPoint) {
        self.application = application
        self.window = window
        self.windowElement = windowElement
        self.element = element
        self.ancestors = ancestors
        self.interactionSurface = interactionSurface
        self.onInput = onInput
        self.point = point
    }

    func noteInput() { onInput(application.processIdentifier) }

    enum Exposure: Equatable {
        case target, otherWindow(CGWindowID), otherControl, unresolved

        init(window: CGWindowID, hit: CGWindowID?) {
            guard let hit else { self = .unresolved; return }
            self = hit == window ? .target : .otherWindow(hit)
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
    nonisolated private static let controls: Set<String> = [
        kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXPopUpButtonRole, "AXLink"
    ]
    private lazy var clickRole: String? = {
        guard window != nil, let element else { return nil }
        return AXAccess.read(element, kAXRoleAttribute).value as? String
    }()
    private lazy var menuActions: [String]? = {
        guard clickRole == kAXMenuButtonRole, let element else { return nil }
        var names: CFArray?
        guard AXUIElementCopyActionNames(element, &names) == .success else { return nil }
        return names as? [String]
    }()
    private var offset: CGPoint?

    // The middle of a split menu button may be an editor. Aim at the
    // disclosure area; narrow buttons have no separate area to target.
    nonisolated static func menuButtonPoint(in frame: CGRect, role: String?, actions: [String]?) -> CGPoint? {
        guard role == kAXMenuButtonRole, actions?.contains(kAXShowMenuAction) == true, !frame.isEmpty else { return nil }
        let inset = min(frame.width / 2, frame.height * 0.4)
        return CGPoint(x: frame.maxX - inset, y: frame.midY)
    }

    private func menuButtonPoint() -> CGPoint? {
        guard let menuActions, let element, let frame = AXAccess.frame(element) else { return nil }
        return Self.menuButtonPoint(in: frame, role: clickRole, actions: menuActions)
    }

    private func receiver(at point: CGPoint, target: AXUIElement) -> Exposure {
        Self.receiver(NativeInputWindowQuery.pointHit(at: point).element, target: target, same: CFEqual,
            role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
            parent: { AXAccess.element($0, kAXParentAttribute) })
    }

    nonisolated static func receiver<Node>(
        _ hit: Node?, target: Node, same: (Node, Node) -> Bool,
        role: (Node) throws -> String?, parent: (Node) throws -> Node?
    ) rethrows -> Exposure {
        guard var node = hit else { return .unresolved }
        for _ in 0..<4 {
            if same(node, target) { return .target }
            guard let role = try role(node) else { break }
            if Self.controls.contains(role) { return .otherControl }
            guard [kAXStaticTextRole, kAXImageRole, kAXGroupRole].contains(role),
                let parent = try parent(node) else { break }
            node = parent
        }
        return .unresolved
    }

    func clickPoint() throws -> CGPoint {
        if let attachment {
            let at = try menuButtonPoint() ?? point()
            let hit = try attachedExposure(attachment, at: at)
            guard hit == .target else { throw DriverError(hit.failure, code: .inputUnavailable) }
            return at
        }
        if let choice {
            guard let at = try placement(choice).visiblePoint else {
                throw DriverError("the list item is no longer in view", code: .inputUnavailable)
            }
            let hit = try choiceExposure(choice, at: at)
            guard hit == .target else { throw DriverError(hit.failure, code: .inputUnavailable) }
            return at
        }
        if let at = menuButtonPoint(), let element {
            let hit = exposure(at: at)
            guard hit == .target else { throw DriverError(hit.failure, code: .inputUnavailable) }
            guard receiver(at: at, target: element) == .target else {
                throw DriverError(Exposure.otherControl.failure, code: .inputUnavailable)
            }
            return at
        }
        guard let clickRole, Self.controls.contains(clickRole), let element else { return try exposedPoint() }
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
        for (dx, dy) in [(0.2, 0.5), (0.8, 0.5), (0.5, 0.2), (0.5, 0.8), (0.5, 0.5)] {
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

    private func popupFacts() -> NativePopupFacts<AXUIElement, NativeProcessIdentity> {
        NativePopupAXFacts(
            pid: application.processIdentifier, until: RequestDiagnostics.deadline ?? .infinity,
            check: { try RequestDiagnostics.checkCancellation() }).facts()
    }

    private func choiceExposure(_ choice: ListChoice, at point: CGPoint) throws -> Exposure {
        guard BackgroundTarget(application).isForeground else { return .unresolved }
        return try choice.exposure(
            windowHit: BackgroundEvents.inputWindow(at: point),
            pointHit: NativeInputWindowQuery.pointHit(at: point).element, facts: popupFacts(), same: CFEqual)
    }

    private func attachedExposure(_ control: NativeForegroundAttachment<AXUIElement>, at point: CGPoint) throws -> Exposure {
        guard BackgroundTarget(application).isForeground else { return .unresolved }
        return try control.exposure(
            windowHit: BackgroundEvents.inputWindow(at: point),
            pointHit: NativeInputWindowQuery.pointHit(at: point).element,
            facts: popupFacts(), same: CFEqual, owned: { id in
                guard let info = WindowServerInfo.window(id) else { return false }
                return (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == application.processIdentifier
            })
    }

    private func listBounds(_ list: AXUIElement) -> CGRect? {
        guard let frame = AXAccess.frame(list), !frame.isEmpty, !frame.isInfinite else { return nil }
        if let parent = ancestors.dropLast().last,
            AXAccess.read(parent, kAXRoleAttribute).value as? String == kAXScrollAreaRole,
            let clip = AXAccess.frame(parent) {
            return frame.intersection(clip)
        }
        return frame
    }

    private func placement(_ item: ListChoice) throws -> NativeForegroundListViewport {
        guard let list = item.ancestors.last, let frame = listBounds(list),
            let row = AXAccess.frame(item.element), !row.isEmpty, !row.isInfinite
        else { throw DriverError("the original list geometry is unavailable", code: .inputUnavailable) }
        let viewport = AXAccess.frame(item.popup).map { frame.intersection($0) } ?? frame
        guard !viewport.isEmpty, !viewport.isInfinite else {
            throw DriverError("the original list is outside its window", code: .inputUnavailable)
        }
        return .init(row: row, viewport: viewport)
    }

    private func prepareChoice(
        at point: CGPoint, hit: Exposure, receipt: NativeExecutionReceipt, check: () throws -> Void
    ) async throws -> CGPoint? {
        guard let window, let windowElement, let element, let list = ancestors.last, ListChoice.isItem(clickRole),
            AXAccess.read(list, kAXRoleAttribute).value as? String == kAXListRole,
            let frame = listBounds(list)
        else { return nil }
        guard !frame.isEmpty else {
            throw DriverError("the list is outside its scroll area", code: .inputUnavailable)
        }
        // The row's center may be over the opener or a different window.
        // Resolve the physical list independently, before raising the owner.
        let owner = try ListChoice.observedOwner(
            window: windowElement, id: window, ancestors: ancestors, facts: popupFacts(), same: CFEqual)
        let popupID: CGWindowID
        if window != owner.id {
            popupID = window
        } else if let id = [BackgroundEvents.nativeWindowID(list), BackgroundEvents.nativeWindowID(element)]
            .compactMap({ $0 }).first(where: { $0 != window }) {
            popupID = id
        } else if case .otherWindow(let id) = hit, frame.contains(point) {
            popupID = id
        } else {
            if frame.contains(point), hit == .target { return nil }
            popupID = BackgroundEvents.inputWindow(at: CGPoint(x: frame.midX, y: frame.midY)) ?? window
        }
        guard let popup = originalWindow(popupID), let process = NativeProcessIdentity.read(application.processIdentifier)
        else {
            if frame.contains(point) { return nil }
            throw DriverError("cannot identify the original list window", code: .inputUnavailable)
        }
        let candidate = ListChoice(
            process: process, owner: owner.window, ownerID: owner.id, ancestors: ancestors,
            element: element, popup: popup, popupID: popupID)
        let at = try await NativeForegroundListViewport.reveal(
            check: check, sample: { try placement(candidate) },
            scroll: { sample, direction, pages in
                try await NativeGlobalInputUnit.scrollToReveal(sample, direction: direction, pages: pages, receipt: receipt) {
                    try check()
                    let anchor = sample.anchor
                    guard BackgroundTarget(self.application).isForeground,
                        try self.placement(candidate) == sample,
                        try candidate.permitsScroll(windowHit: BackgroundEvents.inputWindow(at: anchor),
                            pointHit: NativeInputWindowQuery.pointHit(at: anchor).element,
                            facts: self.popupFacts(), same: CFEqual)
                    else { throw DriverError("the original list lost the wheel point", code: .inputUnavailable) }
                    try check()
                }
            })
        guard try choiceExposure(candidate, at: at) == .target else {
            throw DriverError("the original list item does not receive the click", code: .inputUnavailable)
        }
        choice = candidate
        return at
    }

    private func windowExposure() throws -> Exposure {
        guard let window else { return .target }
        guard let focused = NativeForegroundWindow.focused(application.processIdentifier) else { return .unresolved }
        // A sheet can be the exact key window even though AXWindow on its
        // editor names the document. Once chosen, never fall back to the
        // parent if the sheet closes while the keyboard sequence is pending.
        if let attachment {
            return try attachment.keyboardExposure(
                focused: focused.element, id: focused.id, facts: popupFacts(), same: CFEqual)
        }
        if let windowElement, CFEqual(windowElement, focused.element) { return .target }
        if let id = focused.id, id != window, let interactionSurface, let element,
            CFEqual(focused.element, interactionSurface) {
            let control = NativeForegroundAttachment(
                document: window, physicalID: id, surface: interactionSurface, element: element, ancestors: ancestors)
            if try control.keyboardExposure(focused: focused.element, id: id, facts: popupFacts(), same: CFEqual) == .target {
                attachment = control
                return .target
            }
        }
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
        guard try windowExposure() == .target else {
            throw DriverError("the original window does not have keyboard focus", code: .inputUnavailable)
        }
        if requireFocus && !focused {
            throw DriverError("the requested control does not have keyboard focus", code: .inputUnavailable)
        }
    }

    /// A focus click is only appropriate on an editor, never on an arbitrary
    /// focusable control (which could submit a form or toggle a setting).
    private func editorPoint(_ editor: AXUIElement) throws -> CGPoint {
        if attachment != nil { return try clickPoint() }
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
                try self.focused && self.windowExposure() == .target && BackgroundTarget(self.application).isForeground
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
                                                  window: attachment?.physicalID ?? window, timeout: 0.15) {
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

    func perform(_ request: NativeObjectIntent, dispatch: () throws -> Void) throws {
        guard let element else { throw DriverError("action requires a control", code: .invalidRequest) }
        var raw: CFArray?
        guard AXUIElementCopyActionNames(element, &raw) == .success, let actions = raw as? [String] else {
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
                 click: Bool = false) async throws -> CGPoint {
        try await prepareWindow(at: initial, keyboard: keyboard, clickReceipt: click ? receipt : nil, check: check,
                                onCleanupUnknown: receipt.recordCleanupUnknown) {
            receipt.recordPreparation($0.rawValue)
        }
    }

    /// Observation and keyboard preparation never post pointer input. Only an
    /// explicit foreground click can supply a receipt for revealing a list item.
    func prepareWindow(at initial: CGPoint, keyboard: Bool, clickReceipt: NativeExecutionReceipt? = nil,
                       check: @escaping @MainActor () throws -> Void,
                       onCleanupUnknown: @escaping @MainActor () -> Void,
                       record: (WindowChange) -> Void) async throws -> CGPoint {
        let click = clickReceipt != nil
        func location() throws -> CGPoint {
            if keyboard { return initial }
            if click, let at = menuButtonPoint() { return at }
            return try point()
        }
        func receiver(at point: CGPoint) throws -> Exposure { keyboard ? try windowExposure() : exposure(at: point) }
        try check()
        let target = BackgroundTarget(application)
        try target.validate(input: true)
        let regularWindow = window != nil && application.activationPolicy == .regular
        var at = click && !keyboard ? menuButtonPoint() ?? initial : initial
        var hit = try receiver(at: at)
        if !keyboard, !regularWindow, hit == .target { return at }
        var recovery: ForegroundActivation.Recovery?
        defer { recovery?.stop() }
        if !target.isForeground {
            if regularWindow { recovery = .watchingPrevious(for: application) }
            _ = try await ForegroundActivation.request(target, check: check, onCleanupUnknown: onCleanupUnknown,
                                                       stage: .preparation)
            record(.activate)
            at = try location()
            hit = try receiver(at: at)
        }
        if keyboard, attachment != nil, hit == .target, target.isForeground { return at }
        // Raising the document can dismiss its own popup. Only an element
        // click with both exact paths and a matching point can skip the raise.
        if let clickReceipt, !keyboard,
            let visible = try await prepareChoice(at: at, hit: hit, receipt: clickReceipt, check: check) {
            return visible
        }
        // An attached surface can own a physical window while its controls'
        // AXWindow still names the document. Never raise the document over a
        // proven receiver. Recheck the same surface before move and down.
        if click, !keyboard, case .otherWindow(let id) = hit, let window, let element,
            let surface = interactionSurface ?? (clickRole == kAXMenuItemRole ? windowElement : nil) {
            let control = NativeForegroundAttachment(
                document: window, physicalID: id, surface: surface, element: element, ancestors: ancestors)
            if try attachedExposure(control, at: at) == .target {
                attachment = control
                return at
            }
        }
        if let window {
            // An exposed document can still spend the first mouse-down selecting itself.
            // Only a positively identified sibling warrants preparing the document's key state.
            let focused = regularWindow ? NativeForegroundWindow.focused(application.processIdentifier)?.id : nil
            if hit != .target || (focused != nil && focused != window), let original = originalWindow(window) {
                try NativeForegroundWindow(element: original, id: window).restoreIfMinimized(
                    check: check, onPreparation: { _ in record(.restore) })
                let siblingIsKey = focused != nil && focused != window
                let select = siblingIsKey && AXAccess.read(original, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                if hit != .target || select {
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
                    hit = try receiver(at: at)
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
            hit = try receiver(at: at)
        }
    }

}
