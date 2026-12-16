// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One menu command and the exact ancestor path selected by Python. The
/// selected native action or mouse mechanism controls the tracking lifetime.
@MainActor struct NativeMenuUnit {
    let application: NSRunningApplication
    let window: AXUIElement?
    let root: AXUIElement
    let command: NativeMenuCommand
    var element: AXUIElement { command.path.last! }
    var path: [AXUIElement] { command.path }
    var node: String { command.references.last! }
    var within: [String] { Array(command.references.dropLast()) }
    var attachedDialogs: NativeMenuAttachedDialogs? = nil

    struct Branch {
        let opener: AXUIElement
        let menu: AXUIElement
    }
    private struct TrackedMenu {
        let menu: AXUIElement
        var windowID: CGWindowID?
    }
    private var background: BackgroundTarget { BackgroundTarget(application) }

    func receiverReady() throws -> Bool {
        try background.validate(input: true)
        if let window {
            return try confirmsReceiver(window, in: NativeMenuContext(application: application))
        }
        try background.validateWindowlessMenu()
        return true
    }

    private func confirmsReceiver(_ window: AXUIElement, in context: NativeMenuContext) throws -> Bool {
        if context.confirms(window) { return true }
        guard let attachedDialogs, let windows = context.attachedDialogWindows(window) else { return false }
        return try attachedDialogs.confirm(windows, application: context.applicationElement)
    }

    func readiness(enabled: Bool?) throws -> NativeReadiness {
        guard try receiverReady() else {
            return NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
        }
        return NativeReadiness(enabled == false ? [("enabled", "no")] : [])
    }

    private func validatePath() throws {
        try Self.requireMembership(path, root: root)
        try command.requireCurrent()
    }

    static func requireMembership(_ path: [AXUIElement], root: AXUIElement) throws {
        switch try membership(path, root: root) {
        case .confirmed: return
        case .changed: throw DriverError("the selected native menu path changed", code: .staleTarget)
        case .unavailable:
            throw DriverError("menu ancestry cannot be revalidated within its native budget", code: .observationIncomplete)
        }
    }

    static func membership(_ path: [AXUIElement], root: AXUIElement, reader: AXRelationReader = .init()) throws
        -> NativeContainment.Evidence
    {
        guard path.count <= 17 else { return .unavailable }
        var complete = true
        let matched = try ObservedPath.matches(path, root: root, same: { CFEqual($0, $1) }, children: { parent in
            if let children = try menuChildren(parent, limit: 512, reader: reader) { return children }
            complete = false
            return []
        })
        return matched ? .confirmed : complete ? .changed : .unavailable
    }

    static func menuChildren(_ element: AXUIElement, limit: Int, reader: AXRelationReader) throws -> [AXUIElement]? {
        try reader.completeArray(element, property: kAXChildrenAttribute, limit: limit, withinBudget: {
            try RequestDiagnostics.checkCancellation()
            return RequestDiagnostics.deadline.map { ProcessInfo.processInfo.systemUptime < $0 } ?? true
        }).value
    }

    private func declares(_ action: String, on element: AXUIElement) -> Bool {
        var raw: CFArray?
        return AXUIElementCopyActionNames(element, &raw) == .success && (raw as? [String])?.contains(action) == true
    }

    private func branches() throws -> [Branch] {
        try validatePath()
        return Self.ancestorBranches(path)
    }

    static func ancestorBranches(
        _ path: [AXUIElement], role: (AXUIElement) -> String? = {
            AXAccess.read($0, kAXRoleAttribute).value as? String
        }
    ) -> [Branch] {
        // Identify the observed menus first. A presented popup already owns its
        // tracking session, even when its opener or cancel action is unavailable.
        guard path.count > 2 else { return [] }
        return (1..<(path.count - 1)).compactMap { index in
            guard role(path[index]) == kAXMenuRole else { return nil }
            return Branch(opener: path[index - 1], menu: path[index])
        }
    }

    private func canOpen(_ branch: Branch) -> Bool {
        let role = AXAccess.read(branch.opener, kAXRoleAttribute).value as? String
        return (role == kAXMenuItemRole || role == kAXMenuBarItemRole) && declares(kAXPressAction, on: branch.opener)
    }

    /// Cleanup remains live after cancellation, just like paired mouse-up.
    /// Cancel only the retained native menus; never send a global Escape key.
    private func close(
        _ menus: [AXUIElement], process: NativeProcessIdentity, onPreparation: (String) -> Void,
        onCleanupUnknown: () -> Void, onNativePreparation: (NativePreparationEffect) -> Void,
        tracked: [TrackedMenu]? = nil
    ) async -> Bool {
        guard !menus.isEmpty else { return true }
        guard NativeProcessIdentity.read(application.processIdentifier) == process else {
            onCleanupUnknown()
            return false
        }
        var accepted = true
        for menu in menus.reversed() {
            onPreparation("close prepared menu")
            onNativePreparation(.init(kind: .menuContext, phase: .willSend, detail: "close prepared menu", window: nil))
            let status = NativeInputActivity.$stage.withValue(.cleanup) {
                AXMessaging.performAction(menu, kAXCancelAction as CFString)
            }
            if status != .success { accepted = false }
            onNativePreparation(.init(kind: .menuContext, phase: .returned, detail: "close prepared menu", window: nil))
        }
        if let tracked {
            accepted = await Self.waitForEvidence(seconds: 0.30, state: tracked, sample: { tracked in
                pendingTrackedMenus(tracked, pid: process.pid).isEmpty ? true : nil
            }, pause: Self.cleanupPause) != nil
        } else {
            await Self.cleanupPause(0.05)
            if menus.contains(where: { NativeMenuSurfaces.isPresentedPopup($0, pid: application.processIdentifier) }) {
                accepted = false
            }
        }
        if !accepted { onCleanupUnknown() }
        return accepted
    }

    struct TrackingHooks {
        let willPostPointerPreparation: ((String) throws -> Void)?
        let pointerDelivered: @MainActor () -> Void
    }

    static func withTrackingCompletion(
        pointerPreparation: ((String) throws -> Void)?,
        perform: @MainActor (TrackingHooks) async throws -> Void, close: @MainActor (Bool) async -> Bool
    ) async throws {
        var delivered = false
        do {
            try await perform(.init(willPostPointerPreparation: pointerPreparation, pointerDelivered: { delivered = true }))
        } catch {
            // A cancelled release wait can still end in the original paired up.
            _ = await close(delivered)
            throw error
        }
        guard await close(delivered) else {
            throw DriverError("menu preparation cleanup could not be confirmed", code: .executionUnknown)
        }
    }

    static func prepareTrackingBranch(
        pointerTracking: Bool, popup: @MainActor () -> WindowGeometry.WindowMapping?,
        open: @MainActor () throws -> Void
    ) async throws -> WindowGeometry.WindowMapping? {
        // A popup proved to be open already belongs to the existing menu
        // session. Neither route should send its opener or later cancel it.
        if let presented = popup() { return presented }
        try open()
        guard pointerTracking else {
            try await Task.sleep(for: .milliseconds(50))
            return nil
        }
        guard let mapping = try await waitForEvidence(seconds: 0.25, state: (), sample: { _ in
            try RequestDiagnostics.checkCancellation()
            return popup()
        }, pause: { try await Task.sleep(for: .seconds($0)) }) else {
            throw DriverError("the prepared menu did not publish its original popup", code: .inputUnavailable)
        }
        return mapping
    }

    private func withTracking(
        _ branches: [Branch], check: @MainActor () throws -> Void, onPreparation: (String) -> Void,
        onCleanupUnknown: () -> Void,
        onNativePreparation: (NativePreparationEffect) -> Void,
        pointerPreparation: ((String) throws -> Void)? = nil,
        pointerBody: (@MainActor (WindowGeometry.WindowMapping, TrackingHooks) async throws -> Void)? = nil
    ) async throws {
        guard let process = NativeProcessIdentity.read(application.processIdentifier) else {
            throw DriverError("menu process disappeared", code: .staleTarget)
        }
        var opened = [TrackedMenu]()
        var pointerMenu: WindowGeometry.WindowMapping?
        let pointerDesktop = pointerBody.map { _ in NativeForegroundResponsibility.desktopSnapshot() }
        @MainActor func closePrepared(afterClick: Bool) async -> Bool {
            var remaining = opened
            if let pointerDesktop {
                if afterClick, !opened.isEmpty {
                    // Give the native command its own menu-close transition
                    // before sending any cancellation of our preparation.
                    let closed = await Self.waitForEvidence(seconds: 0.25, state: opened, sample: { opened in
                        pendingTrackedMenus(opened, pid: process.pid).isEmpty ? true : nil
                    }, pause: Self.cleanupPause)
                    if closed != nil { return true }
                }
                // AXPress may enter hidden tracking without publishing a CGWindow.
                // We own the opener even when no WID was ever observed.
                let pending = pendingTrackedMenus(opened, pid: process.pid)
                remaining = opened.filter { item in
                    item.windowID == nil || pending.contains { CFEqual($0.menu, item.menu) }
                }
                if !remaining.isEmpty {
                    let current = NativeForegroundResponsibility.desktopSnapshot()
                    guard current.activity == pointerDesktop.activity,
                        current.foregroundPID == pointerDesktop.foregroundPID || current.foregroundPID == process.pid
                    else {
                        onCleanupUnknown()
                        return false
                    }
                }
            }
            return await close(
                remaining.map(\.menu), process: process, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
                onNativePreparation: onNativePreparation, tracked: pointerBody == nil ? nil : remaining)
        }
        try await Self.withTrackingCompletion(pointerPreparation: pointerPreparation, perform: { tracking in
            for branch in branches {
                try check()
                try validatePath()
                try await NativePhysicalInput.wait(.menuTracking, check: check)
                let preparedCount = opened.count
                let mapping = try await Self.prepareTrackingBranch(pointerTracking: pointerBody != nil, popup: {
                    NativeMenuSurfaces.mapping(branch.menu, pid: process.pid)
                }, open: {
                    guard try receiverReady(), AXAccess.read(branch.opener, kAXEnabledAttribute).value as? Bool != false,
                        canOpen(branch), declares(kAXCancelAction, on: branch.menu)
                    else {
                        throw DriverError(
                            "the selected menu branch cannot be prepared in its current context", code: .inputUnavailable)
                    }
                    // Retain cleanup before calling: an AX error can still leave
                    // menu tracking active. Never invoke the requested leaf here.
                    opened.append(.init(menu: branch.menu, windowID: nil))
                    onPreparation("refresh selected menu branch")
                    onNativePreparation(
                        .init(kind: .menuContext, phase: .willSend, detail: "refresh selected menu branch", window: nil))
                    let status = AXMessaging.performAction(branch.opener, kAXPressAction as CFString)
                    onNativePreparation(
                        .init(kind: .menuContext, phase: .returned, detail: "refresh selected menu branch", window: nil))
                    guard status == .success else {
                        throw DriverError(
                            "menu opening could not be confirmed; requested command was not sent", code: .executionUnknown)
                    }
                })
                if let mapping {
                    if opened.count > preparedCount { opened[opened.count - 1].windowID = mapping.id }
                    pointerMenu = mapping
                }
            }
            if let pointerBody {
                guard let pointerMenu else {
                    throw DriverError("the original menu leaf has no tracked popup", code: .inputUnavailable)
                }
                try await pointerBody(pointerMenu, tracking)
            }
        }, close: { await closePrepared(afterClick: $0) })
        if pointerBody == nil {
            try check()
            try validatePath()
        }
    }

    private func pendingTrackedMenus(_ menus: [TrackedMenu], pid: pid_t) -> [TrackedMenu] {
        guard !menus.isEmpty else { return [] }
        let windows = WindowServerInfo.onScreenWindows()
        return menus.filter { tracked in
            if let id = tracked.windowID, let windows { return windows.contains(id) }
            return NativeMenuSurfaces.visibleChildCount(tracked.menu, pid: pid) != 0
        }
    }

    static func waitForEvidence<State, Value>(
        seconds: TimeInterval, state: State, sample: @MainActor (State) throws -> Value?,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }, pause: (TimeInterval) async throws -> Void
    ) async rethrows -> Value? {
        let deadline = now() + seconds
        while true {
            if let evidence = try sample(state) { return evidence }
            let remaining = deadline - now()
            guard remaining > 0 else { return nil }
            try await pause(min(0.015, remaining))
        }
    }

    private static func cleanupPause(_ seconds: TimeInterval) async {
        await withCheckedContinuation { continuation in
            DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { continuation.resume() }
        }
    }

    static func requireTrackingPointer(_ pointer: CGPoint?, in leaf: CGRect) throws {
        guard let pointer else {
            throw DriverError("the physical pointer location is unavailable for native menu tracking", code: .inputUnavailable)
        }
        guard leaf.contains(pointer) else {
            throw DriverError(
                "native menu tracking uses the physical pointer, which is outside the selected item",
                code: .inputUnavailable,
                next: "use explicit desktop input when moving the physical pointer is acceptable")
        }
    }

    func prepare(
        check originalCheck: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
        onNativePreparation deliveredPreparation: @escaping @MainActor (NativePreparationEffect) -> Void = { _ in },
        onFocusOutcome: @escaping @MainActor (NativeFocusOutcome) -> Void = { _ in },
        observeOutcome: Bool = false,
        refreshMenu: Bool = true, recoverCommand: Bool = false
    ) async throws {
        var activation = NativeMenuCommand.Activation.none
        let onNativePreparation: @MainActor (NativePreparationEffect) -> Void = { event in
            activation.record(event)
            if let scope = NativeForegroundRestorationScope.current { scope.record(event) }
            else if event.phase == .willSend {
                NativeForegroundResponsibility.current?.recordPotentialForegroundEffect(target: background.capturedProcessIdentity)
            }
            deliveredPreparation(event)
        }
        try originalCheck()
        try validatePath()
        guard let window else { return }
        let initial = NativeMenuContext(application: application)
        // Selecting a document only helps establish an unconfirmed receiver.
        // An already confirmed receiver needs menu validation in either desktop state.
        if try !confirmsReceiver(window, in: initial) {
            guard let document = initial.document(for: window) else {
                throw NativePreparationUnavailable(
                    description: "the selected menu document context cannot be prepared in the background")
            }
            func set(_ object: AXUIElement, _ attribute: String, _ value: CFTypeRef) throws -> Bool {
                guard AXAccess.writable(object, attribute).value == true else { return false }
                try originalCheck()
                onPreparation("menu context " + attribute)
                onNativePreparation(
                    .init(kind: .windowSelection, phase: .willSend, detail: "menu context " + attribute, window: nil))
                let status = AXMessaging.setAttributeValue(object, attribute as CFString, value)
                onNativePreparation(
                    .init(kind: .windowSelection, phase: .returned, detail: "menu context " + attribute, window: nil))
                if status == .invalidUIElement {
                    throw DriverError("menu context window expired", code: .staleTarget)
                }
                return true
            }
            if initial.main.map({ !CFEqual($0, document) }) ?? true {
                _ = try set(document, kAXMainAttribute, kCFBooleanTrue)
            }
            if !(try receiverReady()), try !set(window, kAXFocusedAttribute, kCFBooleanTrue) {
                _ = try set(
                    AXUIElementCreateApplication(application.processIdentifier), kAXFocusedWindowAttribute, window)
            }
        }
        // A frontmost, confirmed recipient needs menu validation, not another
        // title click. NSMenu may keep a disabled value until tracking starts;
        // document titles are optional and may themselves be interactive.
        // In the background a disabled item can still indicate missing window
        // preparation, so recheck the original menu receiver after local preparation.
        // Focus preparation rechecks the binding immediately after posting.
        // Limit recovery to these checks, before opening any menu.
        let check: @MainActor () throws -> Void = { try activation.check(originalCheck) }
        if try !receiverReady()
            || (!background.isForeground && AXAccess.read(element, kAXEnabledAttribute).value as? Bool == false)
        {
            do {
                let mapping = try NativeWindowUnit(application: application, window: window).mapping()
                if recoverCommand { activation = try command.beforeActivation(pid: application.processIdentifier) }
                let outcome = try await NativeFocusPipeline.prepare(
                    background, window: mapping, nativeWindow: window, onPreparation: onPreparation,
                    onCleanupUnknown: onCleanupUnknown, beforeAction: check, onNativePreparation: onNativePreparation,
                    observeOutcome: observeOutcome)
                if observeOutcome { onFocusOutcome(outcome) }
            } catch let error as DriverError where error.code == .inputUnavailable {
                try check()
                throw NativePreparationUnavailable(description: error.description)
            }
        }
        for attempt in 0..<12 {
            try check()
            if try receiverReady() { break }
            if attempt < 11 { try await Task.sleep(for: .milliseconds(25)) }
        }
        guard try receiverReady() else {
            throw NativePreparationUnavailable(
                description: "background menu context could not be established; no menu command was sent")
        }
        // A retained AX item may now point at a different command in the
        // same NSMenu. Verify it before opening any ancestors.
        if case .posted = activation { try activation.check { try validatePath() } }
        activation = .none
        guard refreshMenu else { return }
        try await withTracking(
            Self.ancestorBranches(path), check: originalCheck, onPreparation: onPreparation,
            onCleanupUnknown: onCleanupUnknown, onNativePreparation: onNativePreparation)
        if AXAccess.read(element, kAXEnabledAttribute).value as? Bool == false {
            throw DriverError("the menu command remains disabled in the selected document", code: .inputUnavailable)
        }
    }

    func presentedLeafMenu() -> Bool {
        guard let parent = path.dropLast().last else { return false }
        return NativeMenuSurfaces.mapping(parent, pid: application.processIdentifier) != nil
    }

    func performPointer(
        _ request: NativePointerIntent, check: @escaping @MainActor () throws -> Void,
        guardOperation: @escaping @MainActor () throws -> Void,
        onDispatch: @escaping @MainActor () throws -> Void, onPosted: @escaping @MainActor () -> Void,
        onDelivered: @escaping @MainActor () -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void,
        willPostPointerPreparation: @escaping @MainActor (String) throws -> Void
    ) async throws {
        try check()
        let role = AXAccess.read(element, kAXRoleAttribute).value as? String
        guard request.kind == .click, request.button == "left", request.count == 1,
            role == kAXMenuItemRole, AXAccess.read(element, kAXEnabledAttribute).value as? Bool != false
        else {
            throw NativePreparationUnavailable(
                description: "The menu command's original addressed mouse receiver is unavailable.")
        }
        if try !receiverReady() {
            try await prepare(check: check, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
                              onNativePreparation: onNativePreparation, refreshMenu: false, recoverCommand: true)
        }
        let branches = try branches()
        guard let menu = branches.last?.menu else {
            throw DriverError("the original menu leaf has no containing menu", code: .inputUnavailable)
        }
        try await NativeInputActivity.$stage.withValue(.preparation) {
            try await withTracking(
                branches, check: check, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
                onNativePreparation: onNativePreparation, pointerPreparation: willPostPointerPreparation
            ) { mapping, tracking in
                let pid = application.processIdentifier
                guard let frame = WindowGeometry.hint(element)?.frame, frame.width > 1, frame.height > 1
                else { throw DriverError("the menu leaf has no confirmed visible popup", code: .inputUnavailable) }
                let point = CGPoint(x: frame.midX, y: frame.midY)
                guard mapping.frame.contains(point) else {
                    throw DriverError("the menu leaf is outside its confirmed popup", code: .inputUnavailable)
                }
                // AppKit menu tracking still samples the physical pointer
                // when it consumes window-directed button events.
                try Self.requireTrackingPointer(CGEvent(source: nil)?.location, in: frame)
                let pointer = NativePointerUnit(
                    application: application, window: mapping, pointerRequirement: .addressedWindow,
                    recipientElement: element)
                let validate: @MainActor () throws -> Void = {
                    try check()
                    try validatePath()
                    guard try receiverReady(),
                        AXAccess.read(element, kAXEnabledAttribute).value as? Bool != false,
                        NativeMenuSurfaces.matches(menu, window: mapping),
                        WindowGeometry.hint(element)?.frame == frame
                    else { throw DriverError("the menu leaf changed before mouse delivery", code: .inputUnavailable) }
                    let root = AXUIElementCreateApplication(pid)
                    AXUIElementSetMessagingTimeout(root, 0.05)
                    var hit: AXUIElement?
                    let status = AXUIElementCopyElementAtPosition(root, Float(point.x), Float(point.y), &hit)
                    guard status == .success, hit.map({ CFEqual($0, element) }) == true else {
                        throw DriverError("the mouse point does not identify the original menu leaf", code: .inputUnavailable)
                    }
                    let cursor = CGEvent(source: nil)?.location
                    try Self.requireTrackingPointer(cursor, in: frame)
                    guard let cursor, pointer.inputWindowHit(at: cursor).windowID == mapping.id,
                        pointer.inputWindowHit(at: point).windowID == mapping.id else {
                        throw DriverError("the physical pointer or menu click is outside the original input popup", code: .inputUnavailable)
                    }
                }
                try await NativeInputActivity.$stage.withValue(.input) {
                    try await pointer.deliver(
                        request, from: point, to: nil, viewport: mapping.frame.size, check: validate,
                        guardOperation: guardOperation, onDispatch: onDispatch, onPosted: onPosted,
                        onCleanupUnknown: onCleanupUnknown, delivery: .windowDirected,
                        onNativePreparation: onNativePreparation,
                        willPostPointerPreparation: tracking.willPostPointerPreparation,
                        onPairedGestureDelivered: {
                            tracking.pointerDelivered()
                            onDelivered()
                        })
                }
            }
        }
    }

    static func openRequestedAncestors<Node>(
        _ branches: [Node], check: @MainActor () async throws -> Void,
        presented: @MainActor (Node) -> WindowGeometry.WindowMapping?,
        press: @MainActor (Node) throws -> Void
    ) async throws {
        for branch in branches {
            try await check()
            // This exact ancestor owns an active tracking session already.
            // Pressing its opener again can interrupt the requested child.
            guard presented(branch) == nil else { continue }
            try press(branch)
            try await Task.sleep(for: .milliseconds(50))
        }
    }

    static func performMenuAction(
        opensMenu: Bool, isAlreadyOpen: @MainActor () throws -> Bool,
        prepare: @MainActor () async throws -> Void, press: @MainActor () throws -> Void
    ) async throws -> Bool {
        if opensMenu, try isAlreadyOpen() { return true }
        try await prepare()
        if opensMenu, try isAlreadyOpen() { return true }
        try press()
        return false
    }

    static func requestedMenuIsPresented<Menu>(
        _ menus: [Menu], pid: pid_t, popup: (Menu) -> WindowGeometry.WindowMapping?,
        revalidate: () throws -> Bool, snapshot: () -> [[String: Any]]?
    ) rethrows -> Bool {
        guard !menus.isEmpty else { return false }
        var mappings = [WindowGeometry.WindowMapping]()
        var ids = Set<CGWindowID>()
        for menu in menus {
            guard let mapping = popup(menu), mapping.pid == pid, ids.insert(mapping.id).inserted else { return false }
            mappings.append(mapping)
        }
        guard try revalidate(), let rows = snapshot() else { return false }
        return mappings.allSatisfy { NativeMenuSurfaces.matchesPhysicalWindow($0, rows: rows) }
    }

    private func submenu(for action: String) -> AXUIElement? {
        guard action == kAXPressAction,
            [kAXMenuBarItemRole, kAXMenuItemRole].contains(
                AXAccess.read(element, kAXRoleAttribute).value as? String ?? ""),
            let children = AXAccess.elements(element, kAXChildrenAttribute, limit: 64)
        else { return nil }
        let menus = children.filter { AXAccess.read($0, kAXRoleAttribute).value as? String == kAXMenuRole }
        return menus.count == 1 ? menus.first : nil
    }

    @discardableResult func perform(
        action: String, opensMenu: Bool, check: @MainActor () throws -> Void, onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void = {}, originalActionCalled: @MainActor () -> Void = {}
    ) async throws -> Bool {
        try check()
        try validatePath()
        if action != kAXCancelAction {
            guard try receiverReady() else {
                throw DriverError("the menu recipient changed before dispatch", code: .inputUnavailable)
            }
            if AXAccess.read(element, kAXEnabledAttribute).value as? Bool == false {
                throw DriverError("the menu command is disabled in the selected document", code: .inputUnavailable)
            }
        }
        let child = submenu(for: action)
        if opensMenu, action == kAXPressAction, child == nil {
            throw DriverError("the selected menu item no longer opens a submenu", code: .inputUnavailable)
        }
        let desiredOpen = opensMenu && child != nil
        let process = desiredOpen ? background.capturedProcessIdentity : nil
        var ancestors: [Branch]?
        func currentAncestors() throws -> [Branch] {
            if let ancestors { return ancestors }
            let observed = try branches()
            ancestors = observed
            return observed
        }

        return try await Self.performMenuAction(opensMenu: desiredOpen, isAlreadyOpen: {
            guard let child, let process, NativeProcessIdentity.read(process.pid) == process else { return false }
            let menus = [child] + (try currentAncestors()).map(\.menu)
            let presented = try Self.requestedMenuIsPresented(menus, pid: process.pid, popup: {
                NativeMenuSurfaces.mapping($0, pid: process.pid)
            }, revalidate: {
                try check()
                try validatePath()
                return try receiverReady() && submenu(for: action).map { CFEqual($0, child) } == true
            }, snapshot: {
                CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]]
            })
            try check()
            return presented && NativeProcessIdentity.read(process.pid) == process
        }, prepare: {
            guard child != nil else { return }
            try await NativePhysicalInput.wait(.menuTracking, check: check)
            // A requested submenu needs its live ancestor menus. Opening a
            // detached item can leave AppKit in an invisible tracking loop.
            // These opens are part of the requested effect, not temporary
            // validation. Cross the input barrier before the first one and
            // never close the resulting menu path on normal completion.
            try await Self.openRequestedAncestors(try currentAncestors(), check: {
                try check()
                try validatePath()
                try await NativePhysicalInput.wait(.menuTracking, check: check)
            }, presented: { branch in
                NativeMenuSurfaces.mapping(branch.menu, pid: application.processIdentifier)
            }, press: { branch in
                guard try receiverReady(), AXAccess.read(branch.opener, kAXEnabledAttribute).value as? Bool != false,
                    canOpen(branch)
                else { throw DriverError("the requested menu path changed while opening", code: .inputUnavailable) }
                try onDispatch()
                var called = false
                let status = AXMessaging.performAction(branch.opener, kAXPressAction as CFString, onCall: { called = true })
                if called { onReturned() }
                guard status == .success else {
                    throw DriverError(
                        "menu path opening returned an AX error; effect unknown, not retried", code: .executionUnknown,
                        effect: .possible)
                }
            })
            try check()
            try validatePath()
            guard try receiverReady(), AXAccess.read(element, kAXEnabledAttribute).value as? Bool != false else {
                throw DriverError("the requested submenu recipient changed while opening", code: .inputUnavailable)
            }
        }, press: {
            try onDispatch()
            var called = false
            let status = AXMessaging.performAction(element, action as CFString, onCall: {
                called = true
                originalActionCalled()
            })
            if called { onReturned() }
            guard status == .success else {
                throw DriverError(
                    "menu action returned AX error \(status.rawValue); effect unknown, not retried",
                    code: .executionUnknown, effect: .possible)
            }
        })
    }
}
