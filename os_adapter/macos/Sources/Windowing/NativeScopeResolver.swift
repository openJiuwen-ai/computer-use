// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Borrowed scope, containment and unit construction. This service owns no
/// registry, operation journal, deadline or route selection state.
@MainActor final class NativeScopeResolver: NativeScopeAccess, NativeInputUnitAccess {
    private let session: String
    private let applications: NativeApplicationAccess
    private let appSelections: AppSelections
    let sharing: WindowSharing
    let desktop: () -> DesktopCapture
    private let directory: NativeDirectory
    private let pointer: NativePointerActivity
    private let observeReadTracking: (NativeWindows.Window) -> Void
    let captures: NativeCapture
    init(
        session: String, applications: NativeApplicationAccess, appSelections: AppSelections, sharing: WindowSharing,
        desktop: @escaping () -> DesktopCapture, directory: NativeDirectory, captures: NativeCapture,
        pointer: NativePointerActivity, observeReadTracking: @escaping @MainActor (NativeWindows.Window) -> Void = { native in
            NativeWindowTrackingRegion.shared.observeDocument(native.application, window: native.mapping)
        }
    ) {
        self.session = session
        self.applications = applications
        self.appSelections = appSelections
        self.sharing = sharing
        self.desktop = desktop
        self.directory = directory
        self.captures = captures
        self.pointer = pointer
        self.observeReadTracking = observeReadTracking
    }

    func requireSession(_ value: String) throws {
        guard value == session else { throw DriverError("request belongs to another session", code: .staleTarget) }
    }

    /// Resolve once, independently of input admission. The subsequent global
    /// event uses this screen point without following or checking the object.
    func locatePoint(_ raw: Any?) throws -> [String: Any] {
        let request = try object(raw, keys: ["target", "point"])
        let target = try NativeTarget(request["target"])
        try target.requireSession(session)
        try RequestDiagnostics.checkCancellation()
        let result: CGPoint
        if let capture = target.capture {
            guard target.node == nil else {
                throw DriverError("a point locator cannot mix image and element references", code: .invalidRequest)
            }
            let pixel = try object(request["point"], keys: ["x", "y"])
            let point = CGPoint(x: try number(pixel["x"], label: "point.x"), y: try number(pixel["y"], label: "point.y"))
            if target.isDesktopImage {
                guard target.instance == nil, target.rootWindow == nil else {
                    throw DriverError("desktop point locator has an application identity", code: .invalidRequest)
                }
                let mapping = try desktop().observed(capture)
                result = try mapping.geometry.point(x: point.x, y: point.y, captured: mapping.captured)
            } else {
                result = try Self.capturedPoint(retainedCapture(target, id: capture), pixel: point)
            }
        } else {
            guard request["point"] is NSNull, let node = target.node else {
                throw DriverError("element point locator requires an element and no image point", code: .invalidRequest)
            }
            let element = try applications.retainedElement(node, scope: target.surface)
            result = try Self.elementCenter(element)
        }
        try RequestDiagnostics.checkCancellation()
        return ["point": ["x": result.x, "y": result.y]]
    }

    private func retainedCapture(_ target: NativeTarget, id: String) throws -> NativeCapture.Entry {
        let entry = try captures.retained(id)
        guard NSDictionary(dictionary: entry.binding).isEqual(to: target.wire), !entry.surface.owner.isTerminated else {
            throw DriverError("image point belongs to another binding or its owner ended", code: .staleTarget)
        }
        return entry
    }

    private static func capturedPoint(_ entry: NativeCapture.Entry, pixel: CGPoint) throws -> CGPoint {
        let original = entry.mapping
        guard let row = WindowServerInfo.window(original.id),
            let pid = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value,
            let bounds = row[kCGWindowBounds as String] as? [String: Any],
            let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary)
        else { throw ObservationChanged("point target window is unavailable") }
        let current = WindowGeometry.WindowMapping(
            id: original.id, pid: pid, frame: frame, title: original.title,
            width: original.width, height: original.height)
        return try NativeCapturedPointerPlan.resolve(original: original, current: current).point(pixel)
    }

    private static func elementCenter(_ element: AXUIElement) throws -> CGPoint {
        var raw: CFArray?
        if AXUIElementCopyMultipleAttributeValues(
            element, [kAXPositionAttribute, kAXSizeAttribute] as CFArray, [], &raw) == .success,
            let values = raw as? [AnyObject], values.count == 2,
            let frame = AXAccess.rect(position: values[0], dimensions: values[1]), !frame.isEmpty {
            return CGPoint(x: frame.midX, y: frame.midY)
        }
        var position = CGPoint.zero, size = CGSize.zero
        guard let origin = AXAccess.read(element, kAXPositionAttribute).value,
            let dimensions = AXAccess.read(element, kAXSizeAttribute).value,
            CFGetTypeID(origin) == AXValueGetTypeID(), CFGetTypeID(dimensions) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(origin, to: AXValue.self), .cgPoint, &position),
            AXValueGetValue(unsafeDowncast(dimensions, to: AXValue.self), .cgSize, &size),
            [position.x, position.y, size.width, size.height].allSatisfy(\.isFinite), size.width > 0, size.height > 0
        else { throw DriverError("original element has no usable frame", code: .observationIncomplete) }
        return CGPoint(x: position.x + size.width / 2, y: position.y + size.height / 2)
    }

    func globalClickTarget(_ raw: Any) throws -> NativeGlobalClickTarget {
        let locator = try object(raw, keys: ["target", "point"])
        let target = try NativeTarget(locator["target"])
        try target.requireSession(session)
        guard let scope = target.surface, target.instance != nil else {
            throw DriverError("foreground input requires an application target", code: .invalidRequest)
        }
        if let capture = target.capture, target.node == nil {
            let entry = try retainedCapture(target, id: capture)
            let pixel = try object(locator["point"], keys: ["x", "y"])
            let position = CGPoint(x: try number(pixel["x"], label: "x"), y: try number(pixel["y"], label: "y"))
            return .init(application: entry.surface.owner, window: entry.mapping.id,
                         windowElement: entry.surface.element, element: nil,
                         point: { try Self.capturedPoint(entry, pixel: position) })
        }
        if target.node == nil, target.capture == nil, locator["point"] is NSNull, let instance = target.instance {
            if target.rootWindow == nil, let menu = try directory.applicationRootScope(
                instance: instance, root: nil, surface: scope, forInput: true
            ), menu.kind != .applicationContent {
                return .init(application: menu.owner, window: nil, windowElement: nil, element: nil,
                             point: { throw DriverError("pointer input requires a point", code: .invalidRequest) })
            }
            let surface = try directory.windowScope(instance: instance, root: target.rootWindow, surface: scope).surface
            return .init(application: surface.owner, window: surface.native?.mapping.id
                ?? surface.element.flatMap(BackgroundEvents.nativeWindowID), windowElement: surface.element,
                element: nil, point: { throw DriverError("pointer input requires a point", code: .invalidRequest) })
        }
        guard locator["point"] is NSNull, target.capture == nil, let node = target.node else {
            throw DriverError("window click requires an original image point or element", code: .invalidRequest)
        }
        let element = try applications.retainedElement(node, scope: target.surface)
        let surface = directory.surface(scope)
        guard let app = surface?.owner ?? directory.applicationRoot(scope)?.owner else {
            throw DriverError("the element's application ended", code: .staleTarget)
        }
        let window = AXAccess.element(element, kAXWindowAttribute) ?? surface?.element
        let id = window.flatMap(BackgroundEvents.nativeWindowID) ?? surface?.native?.mapping.id
        return .init(application: app, window: id, windowElement: window, element: element,
                     resolveChoice: { [applications] in
                         // A list row and its single cell can both be exposed as targets.
                         // The pointer stays on the originally observed target. Only its
                         // exact cell may receive that point, in its own verified popup.
                         let isRow = AXAccess.read(element, kAXRoleAttribute).value as? String == kAXRowRole
                         var cell = element
                         if isRow {
                             guard let cells = AXAccess.elements(element, kAXChildrenAttribute, limit: 2),
                                   cells.count == 1 else { return nil }
                             cell = cells[0]
                         }
                         let role = AXAccess.read(cell, kAXRoleAttribute).value as? String
                         guard role == kAXStaticTextRole || role == kAXCellRole else { return nil }
                         let read = try applications.readRoot(node)
                         guard let proof = try NativeQtComboChoice.query(
                             element: cell, role: role, observedWindow: read.observedInteractionSurface,
                             ancestors: isRow ? read.ancestors + [element] : read.ancestors,
                             pid: app.processIdentifier, allowCell: true),
                             !isRow || proof.row.map({ CFEqual($0, element) }) == true else { return nil }
                         return proof
                     }, point: { try Self.elementCenter(element) })
    }

    func observationSurface(_ binding: [String: Any]) throws -> NativeDirectory.Surface {
        try sharing.checkAvailable()
        return try directory.windowScope(
            instance: string(binding["instance"], label: "instance"),
            root: string(binding["rootWindow"], label: "rootWindow"),
            surface: string(binding["surface"], label: "surface"), preferAX: true).surface
    }

    func retainDesktopWindow(_ native: NativeWindows.Window, owner: NSRunningApplication) -> [String: Any] {
        directory.retainDesktopWindow(native, owner: owner)
    }

    func observePointer(_ binding: [String: Any]) {
        guard let scope = binding["surface"] as? String, let native = directory.surface(scope)?.native else {
            return
        }
        // A node read can be the first observation of this document. The
        // screenshot path already registers its exact WID when binding pixels.
        if binding["node"] is String { observeReadTracking(native) }
        pointer.observe(.init(native.mapping))
    }

    func aimPointer(_ binding: [String: Any], intent: NativeIntent, receiver: String?) {
        guard let activity = NativePointerActivity.current, let ref = binding["node"] as? String ?? receiver else { return }
        let mapping = (binding["surface"] as? String).flatMap { directory.surface($0)?.native?.mapping }
        activity.target(ref, window: mapping.map(NativePointerActivity.Window.init))
    }

    /// A fully bound root already has its canonical wire identity. Retain its
    /// node separately before the lease. Recheck lifetime after the lease,
    /// and window membership and blockers at the actual input boundaries.
    func retainedRootTarget(_ raw: Any?) throws -> [String: Any]? {
        let value = try NativeTarget(raw)
        try value.requireSession(session)
        guard value.capture == nil, let instance = value.instance,
            let root = value.rootWindow, let surface = value.surface,
            let registered = directory.surface(surface), registered.window == root else { return nil }
        let entry = try appSelections.entry(instance)
        guard entry.root == root, entry.owner.isEqual(registered.owner) else { return nil }
        return value.wire
    }

    /// After lease acquisition the resource owner only needs the original
    /// wire identity. The input query and dispatch each check their own live
    /// scope, including deep sheets, without consuming this identity proof.
    func confirmsResourceRoot(_ binding: [String: Any]) throws -> Bool {
        let target = try NativeTarget(binding)
        try target.requireSession(session)
        guard target.capture == nil, let instance = target.instance, let root = target.rootWindow,
            let id = target.surface, let selected = directory.surface(id), selected.window == root,
            selected.parent == nil, selected.contentHost == nil, let native = selected.native,
            selected.declaredCaptureWindowID == native.mapping.id, let window = selected.element,
            directory.nativeWindowPresence(selected) == .live
        else { return false }
        let entry = try appSelections.entry(instance)
        guard entry.root == root, entry.owner.isEqual(selected.owner),
            try applications.confirmsDeclaredRoot(window, native: native, ref: root)
        else { return false }
        if let node = target.node {
            let read = try applications.readRoot(node)
            guard read.scope == id, read.application.isEqual(entry.owner), read.observedChildWindow == nil,
                read.observedInteractionSurface.map({ CFEqual($0, window) }) != false
            else { return false }
        }
        return true
    }

    func inputScope(_ raw: Any?, canonicalize: Bool = false) throws -> NativeInputScope {
        let value = try NativeTarget(raw)
        try value.requireSession(session)
        let observed = try value.node.map { try applications.readRoot($0) }
        return try inputScope(value, canonicalize: canonicalize, observed: observed)
    }

    /// A new sheet may arrive while a staged move awaits the next step.
    /// An existing window notification prompts a fresh native check. It never
    /// proves a blocker, and missing notifications cannot disable the route.
    func heldDragBoundary(_ scope: NativeDragSession.Scope) -> (@MainActor () throws -> Void)? {
        guard scope.session == session, let instance = scope.instance, let root = scope.rootWindow,
              let surface = scope.surface, let owner = directory.surface(surface)?.owner else { return nil }
        return Self.heldDragBoundary(
            sample: { [directory] in directory.windowScopeEpoch(owner) },
            blockers: { [directory] in
                try directory.inputWindowScope(instance: instance, root: root, surface: surface).blocked
            })
    }

    static func heldDragBoundary(
        sample: @escaping @MainActor () -> (incarnation: String, epoch: UInt64)?,
        blockers: @escaping @MainActor () throws -> [String]
    ) -> (@MainActor () throws -> Void)? {
        guard var observed = sample() else { return nil }
        return {
            guard let current = sample(), current != observed else { return }
            try RequestDiagnostics.checkCancellation()
            guard try blockers().isEmpty else {
                throw DriverError("drag window is blocked by a modal", code: .blockedByModal)
            }
            observed = current
        }
    }

    /// Optional restitution borrows retained ownership, never a fresh input
    /// boundary query on a target that the action may just have closed.
    func retainedForegroundSource(_ binding: [String: Any]) -> (application: NSRunningApplication, element: AXUIElement?)? {
        guard let scope = binding["surface"] as? String else { return nil }
        guard let application = directory.surface(scope)?.owner ?? directory.applicationRoot(scope)?.owner else { return nil }
        return (application, (binding["node"] as? String).flatMap { applications.visualElement($0) }
                ?? directory.surface(scope)?.element)
    }

    /// Reuse the registered window solely to restore a witnessed order change.
    /// An application-only binding still supports process-local activity.
    func retainedWriteActivity(_ binding: [String: Any]) -> (any NativeApplicationContextInput)? {
        guard let scope = binding["surface"] as? String else { return nil }
        let surface = directory.surface(scope)
        guard let app = surface?.owner ?? directory.applicationRoot(scope)?.owner else { return nil }
        let window = surface?.native.flatMap { native in
            native.process.pid == app.processIdentifier && native.mapping.pid == native.process.pid ? native.mapping.id : nil
        }
        return NativeApplicationContextUnit(application: app, commandWindow: window)
    }

    /// Borrow the registered physical identity without querying or rebinding the action target.
    func retainedWindowReadInput(_ scope: String) -> NativeChromiumWindowRead.Input? {
        guard let surface = directory.surface(scope), let native = surface.native,
            native.process.pid == surface.owner.processIdentifier,
            native.mapping.pid == native.process.pid
        else { return nil }
        return .init(process: native.process, window: native.mapping.id)
    }

    func fixedInputWindow(_ source: NativeUnitTarget) throws -> NativeFixedInputWindow? {
        let requested = try NativeTarget(source.wire)
        try requested.requireSession(session)
        let entry = try appSelections.entry(try string(requested.instance, label: "instance"))
        let id = try string(requested.surface, label: "surface")
        guard requested.rootWindow == entry.root else {
            throw DriverError("working root changed", code: .staleTarget)
        }
        guard directory.applicationRoot(id) == nil else { return nil }
        guard let selected = directory.surface(id), selected.owner.isEqual(entry.owner) else {
            throw DriverError("original mechanism window binding changed", code: .staleTarget)
        }
        if let node = requested.node {
            let read = try applications.readRoot(node)
            guard read.scope == id, read.application.isEqual(entry.owner) else {
                throw DriverError("node belongs to a different mechanism window", code: .staleTarget)
            }
        }
        // This is optional mechanism evidence, not another admission boundary.
        // The original physical identity must survive, but an incomplete AX
        // catalogue must not turn a missing proxy into a public "closed" error.
        if selected.native != nil {
            switch directory.nativeWindowPresence(selected) {
            case .ended: throw DriverError("original mechanism window lifetime ended", code: .staleTarget)
            case .live: break
            case .unknown, nil: return nil
            }
        }
        // A route being built from this binding already has the catalogue.
        // Only the unique exact selected object can supply document facts.
        // A menu, logical child, replaced proxy or later check uses a live read.
        if case .sampled(let scope) = source, scope.application.isEqual(entry.owner), let window = scope.window,
            let original = selected.element, CFEqual(window, original),
            let matches = scope.windowEvidence?.windows.filter({ $0.ref == selected.window }), matches.count == 1,
            let row = matches.first, CFEqual(row.element, window),
            selected.native == nil || row.nativeID == selected.native?.mapping.id
        {
            return NativeFixedInputWindow(application: entry.owner, window: window)
        }
        let windows = try applications.windows(
            entry.owner, nativeWindows: selected.native.map { [$0] } ?? [],
            contentRoot: selected.element, purpose: .inputValidation)
        let matches = windows.filter { $0.ref == selected.window }
        guard matches.count == 1, let window = matches.first else { return nil }
        if let native = selected.native {
            guard window.nativeID == native.mapping.id else { return nil }
        } else {
            // AX-only scopes retain their original exact object. Without a
            // physical ID there is no proof authorizing a replacement proxy.
            guard let original = selected.element, CFEqual(window.element, original) else { return nil }
        }
        return NativeFixedInputWindow(application: entry.owner, window: window.element)
    }

    func checkWindowCloseControl(original: [String: Any], target: [String: Any], recoverable: Bool) throws {
        guard NSDictionary(dictionary: original).isEqual(to: target) else {
            throw DriverError("the requested window close binding changed", code: .staleTarget)
        }
        var bound = try NativeTarget(original)
        guard let node = bound.node else {
            throw DriverError("window close requires its original control", code: .invalidRequest)
        }
        let control = try applications.readRoot(node)
        bound.node = nil
        guard let owner = try NativeFixedInputWindow.available({ try fixedInputWindow(.live(bound.wire)) }) else {
            throw DriverError("the original window close relation cannot be rechecked", code: .observationIncomplete)
        }
        guard control.scope == bound.surface, control.application.isEqual(owner.application) else {
            throw DriverError("the original window close control changed owners", code: .staleTarget)
        }
        try Self.checkWindowCloseRelation(control.element, recoverable: recoverable) {
            AXAccess.read(owner.window, kAXCloseButtonAttribute)
        }
    }

    static func checkWindowCloseRelation(
        _ control: AXUIElement, recoverable: Bool = false, read: () -> AXRead<CFTypeRef>
    ) throws {
        for _ in 0..<2 {
            try RequestDiagnostics.checkCancellation()
            switch read() {
            case .value(let element) where CFGetTypeID(element) == AXUIElementGetTypeID():
                guard CFEqual(control, element) else {
                    throw DriverError("the original window close control was replaced",
                                      code: recoverable ? .windowCloseControlReplaced : .staleTarget)
                }
                return
            case .invalid:
                throw DriverError("the original window lost its close control", code: .staleTarget)
            default:
                continue
            }
        }
        throw DriverError("the original window close relation cannot be rechecked", code: .observationIncomplete)
    }

    static func attachedMenuWindow(
        in windows: [NativeApplicationReader.Window], owner: NativeApplicationReader.Window,
        leaf: AXUIElement, ancestors: [AXUIElement], currentWindow: () -> AXUIElement?, modal: (AXUIElement) -> Bool?,
        role: (AXUIElement) -> String?, children: (AXUIElement) throws -> [AXUIElement]
    ) rethrows -> AXUIElement? {
        func possible(_ window: NativeApplicationReader.Window) -> Bool {
            !CFEqual(window.element, owner.element) && !window.parentUnknown && window.modal != true
                && (window.parent == nil || window.parent == owner.ref)
                && (window.contentHost == nil || window.contentHost == owner.ref)
        }
        // A local menu must have an observed path starting in this owner,
        // and a distinct, eligible surface. Avoid a full AX ancestry lookup
        // just to rule out an impossible alternative. Actual input membership
        // is still checked separately after the retained object is validated.
        guard ancestors.contains(where: { CFEqual($0, owner.element) }), windows.contains(where: possible),
            let element = currentWindow(),
            let popup = windows.first(where: { CFEqual($0.element, element) }), possible(popup),
            modal(element) != true
        else { return nil }
        let needsSharedContent = popup.parent == nil
        guard try LocalMenuAttachment.confirms(
            leaf: leaf, ancestors: ancestors, window: owner.element,
            requireKnownRoles: needsSharedContent, publishedBy: needsSharedContent ? popup.element : nil,
            same: { CFEqual($0, $1) }, role: role, children: children)
        else { return nil }
        return element
    }

    private func inputScope(
        _ target: NativeTarget, canonicalize: Bool, observed: NativeApplicationReader.ReadRoot?,
        popupOwner: AXUIElement? = nil, wheelWindows: NativeWheelWindowRead? = nil
    )
        throws -> NativeInputScope
    {
        var value = target
        try value.requireSession(session)
        let instance = try string(value.instance, label: "instance")
        let surface = try string(value.surface, label: "surface")
        guard value.capture == nil else {
            throw DriverError("native object actions do not consume a pixel capture", code: .invalidRequest)
        }
        let entry = try appSelections.entry(instance)
        if let observed {
            guard observed.scope == surface, observed.application.isEqual(entry.owner) else {
                throw DriverError("node belongs to a different surface", code: .staleTarget)
            }
        }
        if let menu = try directory.applicationRootScope(
            instance: instance, root: value.rootWindow, surface: surface, containing: observed?.element, forInput: true)
        {
            if menu.kind == .applicationContent {
                guard observed != nil else {
                    throw DriverError("application content input requires an observed element", code: .inputUnavailable)
                }
                return NativeInputScope(
                    wire: value.wire, application: entry.owner, window: nil, menuRoot: nil, blocked: [],
                    applicationContent: true)
            }
            if let root = entry.root {
                let native = NativeWindows.listIfAvailable(entry.owner)
                let windows = try applications.windows(
                    entry.owner, nativeWindows: native ?? [],
                    contentRoot: directory.windowElement(root, owner: entry.owner), purpose: .menuInputValidation)
                guard let window = windows.first(where: { $0.ref == root })?.element else {
                    throw DriverError("the menu's original working window closed", code: .staleTarget)
                }
                let blocked = try NativeWindowBoundary.blocked(
                    root: root, target: root,
                    windows: NativeWindowBoundary.inputWindows(windows, native: native ?? []),
                    focused: applications.focusedWindow(entry.owner, windows: windows))
                return NativeInputScope(
                    wire: value.wire, application: entry.owner, window: window, menuRoot: menu.element, blocked: blocked,
                    windowEvidence: .init(windows: windows, nativeWindows: native)
                )
            }
            try BackgroundTarget(entry.owner).validateWindowlessMenu()
            return NativeInputScope(
                wire: value.wire, application: entry.owner, window: nil, menuRoot: menu.element, blocked: [])
        }
        guard let root = entry.root, let discovered = directory.surface(surface), discovered.owner.isEqual(entry.owner)
        else { throw DriverError("target has no bound working-window observation", code: .staleTarget) }
        if !(canonicalize && value.rootWindow == nil) {
            guard try string(value.rootWindow, label: "rootWindow") == root else {
                throw DriverError("working root changed", code: .staleTarget)
            }
        }
        let native = directory.currentInputWindows(of: entry.owner)
        let workingRoot = directory.windowElement(root, owner: entry.owner)
        // AXWindow deliberately names a sheet's attached parent AXWindow.
        // Retain the original node/surface binding, but prepare input in its
        // already observed nearest logical surface. Hosted proxies use the
        // existing exact-child identity proof, never titles or geometry.
        let interactionSurface = observed?.observedInteractionSurface.map {
            WindowGeometry.presentedWindow($0, pid: entry.owner.processIdentifier)
        }
        let contentRoot = try popupOwner ?? workingRoot.map { original in
            guard let selected = interactionSurface ?? discovered.element else { return original }
            return try NativeWindowBoundary.contentRoot(
                workingRoot: original, target: selected, same: { CFEqual($0, $1) },
                modal: { element in
                    try RequestDiagnostics.checkCancellation()
                    return AXAccess.read(element, kAXModalAttribute).value as? Bool
                        ?? (AXAccess.read(element, kAXRoleAttribute).value as? String == kAXSheetRole)
                },
                parent: { element in
                    try RequestDiagnostics.checkCancellation()
                    guard let parent = AXAccess.element(element, kAXParentAttribute) else { return nil }
                    var pid: pid_t = 0
                    return AXUIElementGetPid(parent, &pid) == .success && pid == entry.owner.processIdentifier
                        ? parent : nil
                })
        }
        var coverageComplete = true
        var descendantDiscoveryIncomplete = false
        let noteIssue: (NativeApplicationReader.WindowIssue) -> Void = { issue in
            coverageComplete = false
            if issue.scope == .descendants { descendantDiscoveryIncomplete = true }
        }
        func collect() throws -> [NativeApplicationAccess.Window] {
            try applications.windows(
                entry.owner, nativeWindows: native, contentRoot: contentRoot, purpose: .inputValidation,
                reportIssue: noteIssue)
        }
        var windows = try wheelWindows?.read(owner: entry.owner, root: contentRoot, native: native) {
            (try collect(), coverageComplete)
        } ?? collect()
        // The hint cannot replace proof that the original App root is live.
        // It may itself be a deep popover omitted by the narrower scan.
        if popupOwner == nil, let original = workingRoot, let contentRoot, !CFEqual(original, contentRoot),
            !windows.contains(where: { $0.ref == root })
        {
            coverageComplete = true
            descendantDiscoveryIncomplete = false
            windows = try applications.windows(
                entry.owner, nativeWindows: native, purpose: .inputValidation, reportIssue: noteIssue)
        }
        guard windows.contains(where: { $0.ref == root }) else {
            if discovered.window == root, discovered.element == nil {
                switch directory.nativeWindowPresence(discovered) {
                case .live:
                    throw DriverError(
                        "the window is open and this input route needs an accessibility receiver. "
                        + "Use its image to focus it with Computer.click before sending Computer keyboard input.",
                        code: .inputUnavailable)
                case .unknown:
                    throw DriverError("the original window's current availability could not be confirmed",
                                      code: .observationIncomplete)
                case .ended, nil: break
                }
            }
            throw DriverError("the original working window or surface closed", code: .staleTarget)
        }
        guard windows.contains(where: { $0.ref == discovered.window }) else {
            // A partial attached-surface scan cannot establish that an already
            // observed child of this live working window has closed.
            if descendantDiscoveryIncomplete, discovered.parent == root || discovered.contentHost == root,
                directory.nativeWindowPresence(discovered) != .ended
            {
                throw DriverError("the original attached surface is not confirmed in the current directory",
                                  code: .observationIncomplete)
            }
            throw DriverError("the original working window or surface closed", code: .staleTarget)
        }
        let graph = NativeWindowBoundary.inputWindows(windows, native: native)
        let candidate = interactionSurface.flatMap { surface in windows.first { CFEqual($0.element, surface) }?.ref }
        let window: String
        if let child = observed?.observedChildWindow, candidate == nil {
            window = try NativeWindowBoundary.witnessedChild(
                child, of: discovered.window, windows: graph,
                unknownParents: Set(windows.filter(\.parentUnknown).map(\.ref)))
        } else {
            window = NativeWindowBoundary.interactionWindow(
                observed: discovered.window, candidate: candidate, windows: graph)
        }
        var ancestor: String? = window, seen = Set<String>()
        while let value = ancestor, value != root, seen.insert(value).inserted {
            ancestor = windows.first { $0.ref == value }?.parent
        }
        let appModal =
            ancestor != root && windows.contains { $0.ref == window && $0.modal == true }
            && AppSelection.current(root: root, windows: graph, focused: nil) == window
        guard ancestor == root || appModal else {
            throw DriverError("surface is outside the selected working window", code: .staleTarget)
        }
        guard let ownerWindow = windows.first(where: { $0.ref == window }) else {
            throw DriverError("the original interaction surface closed", code: .staleTarget)
        }
        let nativeWindow = ownerWindow.element
        value.rootWindow = root
        // Observation may choose an app-modal surface with unknown ownership;
        // it does not decide whether a fixed input target is blocked. A modal
        // on the target's ancestor path contains that target, not blocks it.
        // Preserve the existing admission of a uniquely observed app-modal,
        // then validate its live boundary without selecting a different view.
        let blocked = try NativeWindowBoundary.blocked(
            root: appModal ? window : root, target: window, windows: graph,
            focused: applications.focusedWindow(entry.owner, windows: windows))
        // AXChildren can expose a menu's list in the document while AXWindow
        // correctly names a separate popup. Keep the document/root binding and
        // the exact element; resolve only its physical input surface from a
        // fresh forward path. An unrelated document can never use this path.
        if let observed,
            let popup = try Self.attachedMenuWindow(
                in: windows, owner: ownerWindow, leaf: observed.element, ancestors: observed.ancestors,
                currentWindow: {
                    WindowGeometry.owningWindow(observed.element, pid: entry.owner.processIdentifier, in: nativeWindow)
                },
                modal: { AXAccess.read($0, kAXModalAttribute).value as? Bool },
                role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
                children: {
                    try RequestDiagnostics.checkCancellation()
                    return AXAccess.elements($0, kAXChildrenAttribute, limit: 2048) ?? []
                })
        {
            return NativeInputScope(
                wire: value.wire, application: entry.owner, window: popup, menuRoot: nil, blocked: blocked,
                windowEvidence: .init(windows: windows))
        }
        return NativeInputScope(
            wire: value.wire, application: entry.owner, window: nativeWindow, menuRoot: nil, blocked: blocked,
            windowEvidence: .init(windows: windows, coverageComplete: coverageComplete))
    }

    /// QUERY admission for an already selected, unconstrained local dispatch.
    /// Preparation and ordinary unit construction never call this extra port.
    func keyboardBoundaryAnchor(_ binding: [String: Any], application: NSRunningApplication, window: AXUIElement) throws
        -> NativeKeyboardBoundaryAnchor?
    {
        guard binding["node"] is NSNull, let instance = binding["instance"] as? String,
            let root = try appSelections.entry(instance).root, let surface = binding["surface"] as? String,
            let discovered = directory.surface(surface), discovered.window == root,
            discovered.owner.isEqual(application), let original = directory.windowElement(root, owner: application),
            CFEqual(original, window), let native = discovered.native,
            let process = NativeProcessIdentity.read(application.processIdentifier), native.process == process,
            BackgroundEvents.accessibilityProcessID(window) == application.processIdentifier,
            let id = BackgroundEvents.nativeWindowID(window), id == native.mapping.id,
            applications.knownWindowReference(window, app: application, process: process) == root,
            AXAccess.read(window, kAXRoleAttribute).value as? String == kAXWindowRole,
            AXAccess.read(window, kAXModalAttribute).value as? Bool == false
        else { return nil }
        return .init(
            binding: binding, application: application, process: process, rootReference: root, window: window,
            nativeID: id)
    }

    /// QUERY only. This port never starts the full-scope fallback itself.
    func keyboardBoundary(_ anchor: NativeKeyboardBoundaryAnchor) throws -> NativeKeyboardBoundaryDecision {
        try RequestDiagnostics.checkCancellation()
        try BackgroundTarget(anchor.application).validate(input: true)
        guard NativeProcessIdentity.read(anchor.process.pid) == anchor.process else {
            throw DriverError("original keyboard process changed", code: .staleTarget)
        }
        let target = try NativeTarget(anchor.binding)
        try target.requireSession(session)
        let entry = try appSelections.entry(try string(target.instance, label: "instance"))
        guard entry.owner.isEqual(anchor.application), entry.root == anchor.rootReference,
            target.rootWindow == anchor.rootReference
        else { throw DriverError("original keyboard working root changed", code: .staleTarget) }
        guard
            applications.knownWindowReference(anchor.window, app: anchor.application, process: anchor.process)
                == anchor.rootReference
        else { return .needsLegacy("original AX alias is no longer known") }
        guard let native = NativeWindows.listIfAvailable(anchor.application),
            native.contains(where: { $0.mapping.id == anchor.nativeID && $0.process == anchor.process })
        else { return .needsLegacy("original keyboard WindowServer identity needs full scope") }
        let hints = try directory.retainedModalHints(owner: anchor.application, native: native)
        let boundary = try applications.inputBoundary(
            anchor.application, nativeWindows: native, contentRoot: anchor.window, required: [anchor.window],
            modalHints: hints, expandMissingRequired: false)
        let nativeIDs = Set(boundary.windows.compactMap(\.nativeID))
        guard boundary.windows.contains(where: { CFEqual($0.element, anchor.window) && $0.nativeID == anchor.nativeID }),
            native.allSatisfy({ nativeIDs.contains($0.mapping.id) }), boundary.unresolvedModalHints.isEmpty
        else { return .needsLegacy("native window or retained modal needs full scope") }
        let projection = NativeKeyboardBoundaryProjection(
            windows: boundary.windows.map {
                .init(key: $0.ref, element: $0.element, role: $0.kind == "sheet" ? kAXSheetRole : $0.kind,
                      modal: $0.modal, parent: $0.parent, parentKnown: !$0.parentUnknown)
            },
            issue: boundary.issue)
        return NativeKeyboardBoundaryPolicy.decide(
            original: anchor.window, projection: projection, same: { CFEqual($0, $1) })
    }

    /// Explicit full-query port, selected only by the parent keyboard Gate.
    /// The original full collector may not replace the unit's captured AX object.
    func legacyKeyboardBoundary(_ anchor: NativeKeyboardBoundaryAnchor) throws -> [String] {
        guard NativeProcessIdentity.read(anchor.process.pid) == anchor.process else {
            throw DriverError("original keyboard process changed", code: .staleTarget)
        }
        let scope = try inputScope(anchor.binding)
        guard scope.application.isEqual(anchor.application), let window = scope.window, CFEqual(window, anchor.window)
        else { throw DriverError("original keyboard AX window changed", code: .staleTarget) }
        return scope.blocked
    }

    func checkContainment(_ binding: [String: Any], within: [String], op: NativeOperation) throws {
        guard !within.isEmpty else { return }
        let node = try string(binding["node"], label: "node")
        let read = try applications.readRoot(node)
        if let menu = directory.applicationRoot(read.scope), menu.kind == .menuBar {
            let anchors = try within.map { try applications.retainedElement($0, scope: read.scope) }
            try op.check()
            try NativeMenuUnit.requireMembership(anchors + [read.element], root: menu.element)
            return
        }
        let anchors = try within.map { ref in
            var anchored = binding
            anchored["node"] = ref
            _ = try target(anchored, input: true)
            return try applications.readRoot(ref).element
        }
        try checkNativeContainment(read.element, anchors: anchors, op: op)
    }

    static func pathChildren(_ values: CFArray?, count: Int) -> (elements: [AXUIElement], complete: Bool)? {
        guard let values, CFGetTypeID(values) == CFArrayGetTypeID(), CFArrayGetCount(values) == count else { return nil }
        return AXAccess.typedElements(values)
    }

    func checkNativeContainment(_ leaf: AXUIElement, anchors: [AXUIElement], op: NativeOperation) throws {
        let evidence = try NativeContainment.check(
            leaf: leaf, within: anchors, same: { CFEqual($0, $1) },
            parent: { element in
                let value = AXAccess.read(element, kAXParentAttribute)
                if case .invalid = value { throw DriverError("path ancestor expired", code: .staleTarget) }
                guard let raw = value.value, CFGetTypeID(raw) == AXUIElementGetTypeID() else { return nil }
                return unsafeDowncast(raw, to: AXUIElement.self)
            },
            children: { element in
                var count: CFIndex = 0
                let status = AXUIElementGetAttributeValueCount(element, kAXChildrenAttribute as CFString, &count)
                if status == .invalidUIElement { throw DriverError("path ancestor expired", code: .staleTarget) }
                if [.attributeUnsupported, .notImplemented, .noValue].contains(status) { return ([], true) }
                guard status == .success, count >= 0, count <= 2048 else { return nil }
                if count == 0 { return ([], true) }
                var values: CFArray?
                guard
                    AXUIElementCopyAttributeValues(element, kAXChildrenAttribute as CFString, 0, count, &values)
                        == .success
                else { return nil }
                return Self.pathChildren(values, count: count)
            },
            check: {
                try op.check()
                try RequestDiagnostics.checkCancellation()
            })
        switch evidence {
        case .confirmed: return
        case .changed: throw DriverError("selected element left its logical path scope", code: .staleTarget)
        case .unavailable: throw DriverError("selected path containment cannot be confirmed", code: .inputUnavailable)
        }
    }

    func checkActuator(_ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, op: NativeOperation) throws {
        guard let actuator else { return }
        if actuator.relation == "scrollPage" {
            try scrollUnit(binding, actuator: actuator).validate()
            return
        }
        if actuator.relation == "scrollPointer" {
            // Python selected the region and classified the exact hit path.
            // Check those fixed objects and containment, never choose another
            // ancestor or treat every descendant as a wheel receiver.
            guard let owner = binding["node"] as? String, let region = actuator.region
            else {
                throw DriverError(
                    "element scrolling requires an original target and selected region", code: .invalidRequest)
            }
            let wheelWindows = NativeWheelWindowRead()
            var objects = [String: AXUIElement]()
            for ref in Set([owner, region, actuator.node] + [actuator.anchor].compactMap { $0 }) {
                var selected = binding
                selected["node"] = ref
                let current = try target(selected, input: true, wheelWindows: wheelWindows)
                guard current.scope.blocked.isEmpty else {
                    throw DriverError("selected scrolling object is blocked by a modal", code: .blockedByModal)
                }
                let element = try applications.readRoot(ref).element
                // The content owner only locates this viewport. Permission
                // belongs to the selected wheel region and hit; owner aliases
                // of either receiver are therefore still checked here.
                if (ref == region || ref == actuator.node || ref == actuator.anchor),
                    AXAccess.read(element, kAXEnabledAttribute).value as? Bool == false
                {
                    throw DriverError("selected scrolling object is disabled", code: .inputUnavailable)
                }
                objects[ref] = element
            }
            guard AXAccess.read(objects[region]!, kAXRoleAttribute).value as? String == kAXScrollAreaRole else {
                throw DriverError("selected wheel region is no longer a scroll area", code: .inputUnavailable)
            }
            if let anchor = actuator.anchor, anchor != owner {
                let originalLeaf = objects[owner]!, boundary = objects[anchor]!, member = objects[actuator.node]!
                func activeRequest() throws -> Bool {
                    try op.check()
                    try RequestDiagnostics.checkCancellation()
                    return true
                }
                guard AXAccess.read(originalLeaf, kAXRoleAttribute).value as? String == kAXStaticTextRole,
                    AXAccess.read(boundary, kAXRoleAttribute).value as? String == kAXGroupRole,
                    AXAccess.read(boundary, kAXSubroleAttribute).value as? String == "AXLandmarkRegion",
                    let provider = BackgroundEvents.accessibilityProcessID(boundary),
                    try NativeAnchoredWheelHit.contains(
                        originalLeaf, anchor: boundary, provider: provider, canContinue: activeRequest),
                    try NativeAnchoredWheelHit.contains(
                        member, anchor: boundary, provider: provider, canContinue: activeRequest)
                else {
                    throw DriverError("the original text and wheel receiver do not confirm the selected region",
                                      code: .inputUnavailable)
                }
                try checkNativeContainment(boundary, anchors: [objects[region]!], op: op)
                return
            }
            for ref in Set([owner, actuator.node]) where ref != region {
                try checkNativeContainment(objects[ref]!, anchors: [objects[region]!], op: op)
            }
            return
        }
        guard let owner = binding["node"] as? String, owner != actuator.node else {
            throw DriverError("a selected control member requires a distinct requested owner", code: .invalidRequest)
        }
        let scope = try target(binding, input: true).scope
        let parent = try applications.readRoot(owner).element
        if AXAccess.read(parent, kAXEnabledAttribute).value as? Bool == false {
            throw DriverError("the requested control owner is disabled", code: .inputUnavailable)
        }
        var selected = binding
        selected["node"] = actuator.node
        let current = try target(selected, input: true)
        guard current.scope.blocked.isEmpty else {
            throw DriverError("A modal dialog blocks the selected control.", code: .blockedByModal)
        }
        let editor = try applications.readRoot(actuator.node).element
        let window = try scope.requireWindow()
        let anchors = CFEqual(window, parent) ? [parent] : [window, parent]
        try checkNativeContainment(editor, anchors: anchors, op: op)
    }

    func target(
        _ raw: Any?, canonicalize: Bool = false, input: Bool = false, addressedAction: Bool = false,
        returnBlocked: Bool = false, wheelWindows: NativeWheelWindowRead? = nil
    ) throws -> (scope: NativeInputScope, node: String)
    {
        let requested = try NativeTarget(raw)
        try requested.requireSession(session)
        let node = try string(requested.node, label: "node")
        let read = try applications.readRoot(node)
        let scope = try inputScope(requested, canonicalize: canonicalize, observed: read, wheelWindows: wheelWindows)
        let value = scope.wire
        let surface = try string(value["surface"], label: "surface")
        guard read.scope == surface else {
            throw DriverError("node belongs to a different surface", code: .staleTarget)
        }
        try read.validate()
        if let menu = scope.menuRoot {
            // An application menu has no AXWindow. Its membership is proved
            // against the retained, freshly re-read AXMenuBar instead.
            if !CFEqual(read.element, menu),
                try NativeMenuUnit.membership(read.ancestors + [read.element], root: menu) != .confirmed
            {
                let reader = AXRelationReader()
                let evidence = try NativeContainment.check(
                    leaf: read.element, within: [menu], same: { CFEqual($0, $1) },
                    parent: { AXAccess.element($0, kAXParentAttribute) },
                    children: { try NativeMenuUnit.menuChildren($0, limit: 2048, reader: reader).map { ($0, true) } },
                    check: { try RequestDiagnostics.checkCancellation() })
                guard evidence == .confirmed else {
                    diagnose(["kind": "application_menu_membership", "node": node,
                              "retainedAncestors": read.ancestors.count,
                              "result": evidence == .changed ? "changed" : "unavailable"])
                    throw DriverError(
                        "the selected item is no longer confirmed within the observed application menu",
                        code: evidence == .changed ? .staleTarget : .inputUnavailable)
                }
            }
        } else if input && !(scope.applicationContent && addressedAction) {
            // A binding caller reports the original modal blocker first.
            // Direct element validators still require membership independently.
            if returnBlocked && !scope.blocked.isEmpty { return (scope, node) }
            // A retained object may move to another window without changing
            // its role, identifier or value. The old registry scope is not
            // evidence of its current input boundary.
            let expected = try scope.requireWindow()
            let actual = WindowGeometry.owningWindow(
                read.element, pid: scope.application.processIdentifier, in: expected)
            // Local menus can omit AXWindow and sit beyond the bounded generic
            // window search. An addressed action still has to prove every live
            // forward edge of its retained menu path; the registry scope alone
            // never authorizes input, and physical routes cannot use this proof.
            try NativeInputMembershipBoundary.validate(
                leaf: read.element, ancestors: read.ancestors, window: expected, currentWindow: actual,
                attachedMenuAction: addressedAction, same: { CFEqual($0, $1) },
                role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
                children: { element in
                    try RequestDiagnostics.checkCancellation()
                    guard let children = AXAccess.elements(element, kAXChildrenAttribute, limit: 2048) else {
                        throw DriverError("local menu attachment cannot be confirmed", code: .inputUnavailable)
                    }
                    return children
                })
        }
        return (scope, node)
    }

    private func windowImageTarget(_ value: [String: Any]) throws -> NativeTarget {
        let target = try NativeTarget(value)
        guard target.session == session, target.node == nil else {
            throw DriverError(
                "visual input requires this session's exact window image binding", code: .invalidRequest)
        }
        if target.isDesktopImage {
            throw DriverError("desktop images locate points; use explicit Computer input", code: .invalidRequest)
        }
        return target
    }

    /// The fixed capture and process can be identified before desktop admission.
    /// Only inputBinding after lease acquisition can sample the current scope.
    func retainedImageKey(_ value: [String: Any]) throws -> [String: Any] {
        let target = try windowImageTarget(value)
        return try retainedCapture(target, id: string(target.capture, label: "capture")).binding
    }

    func inputBinding(_ raw: Any?, input: Bool = false, addressedAction: Bool = false) throws -> NativeInputBinding {
        if let value = raw as? [String: Any], value["capture"] is String {
            _ = try windowImageTarget(value)
            return try .init(captures.inputScope(value))
        }
        if (raw as? [String: Any])?["node"] is NSNull {
            let scope = try inputScope(raw)
            return .init(scope)
        }
        let value = try target(raw, input: input, addressedAction: addressedAction, returnBlocked: true)
        return .init(value.scope)
    }

    /// The original field remains the operation target. Only its proved
    /// attached sheet may receive the unsent path suffix.
    func savePanelPathBoundary(_ raw: Any?, proof: NativeSavePanelPathContinuation.Proof) throws -> [String] {
        let requested = try NativeTarget(raw)
        try requested.requireSession(session)
        let original = try applications.readRoot(try string(requested.node, label: "node"))
        guard CFEqual(original.element, proof.original), original.application.processIdentifier == proof.presenter.pid
        else { throw DriverError("the SavePanel's original name field changed", code: .staleTarget) }
        let scope = try inputScope(requested, canonicalize: false, observed: original)
        try original.validate()
        guard let window = scope.window, CFEqual(window, proof.panel), let graph = scope.windowEvidence,
            NativeProcessIdentity.read(proof.presenter.pid) == proof.presenter,
            NativeProcessIdentity.read(proof.service.pid) == proof.service
        else { throw DriverError("the Go To sheet's original SavePanel scope changed", code: .staleTarget) }
        return try proof.blocked(
            in: graph.windows, native: graph.nativeWindows ?? [], root: string(requested.rootWindow, label: "rootWindow"),
            focused: applications.focusedWindow(scope.application, windows: graph.windows))
    }

    /// Only a selected Qt choice pointer consumes its two-path membership.
    /// Ordinary AX and generic pointer boundaries retain their own rules.
    func qtComboChoiceBoundary(_ raw: Any?, qualification proof: NativeQtComboChoice) throws -> [String] {
        let requested = try NativeTarget(raw)
        try requested.requireSession(session)
        if requested.capture != nil {
            guard requested.node == nil, let binding = raw as? [String: Any], proof.capturedPoint != nil else {
                throw DriverError("Qt captured choice requires its original pixel binding", code: .invalidRequest)
            }
            let input = try captures.input(binding)
            guard try proof.confirmsCaptured(input) else {
                throw DriverError("the original captured Qt choice point changed", code: .staleTarget)
            }
            return input.blocked
        }
        guard proof.capturedPoint == nil else {
            throw DriverError("Qt pixel proof cannot authorize an element intent", code: .invalidRequest)
        }
        let read = try applications.readRoot(try string(requested.node, label: "node"))
        guard read.application.processIdentifier == proof.pid, CFEqual(read.element, proof.element),
            let observed = NativeQtComboChoice.observationAnchor(
                logicalSurface: read.observedInteractionSurface, ancestors: read.ancestors,
                role: { AXAccess.read($0, kAXRoleAttribute).value as? String }),
            CFEqual(observed, proof.observedWindow),
            read.ancestors.count == proof.ancestors.count,
            zip(read.ancestors, proof.ancestors).allSatisfy({ CFEqual($0.0, $0.1) })
        else { throw DriverError("the selected Qt choice observation changed", code: .staleTarget) }
        let scope = try inputScope(requested, canonicalize: false, observed: read, popupOwner: proof.ownerStamp?.owner)
        try read.validate()
        guard try proof.confirms() else {
            throw DriverError("the original Qt choice popup membership changed", code: .staleTarget)
        }
        guard scope.blocked.isEmpty else { return scope.blocked }
        if !CFEqual(proof.observedWindow, proof.popup), let graph = scope.windowEvidence,
            NativePopupOwnerBoundary.hasKnownParentConflict(
                popup: proof.popup, owner: proof.observedWindow,
                windows: graph.windows.map {
                    .init(ref: $0.ref, element: $0.element, parent: $0.parent, modal: $0.modal,
                        parentUnknown: $0.parentUnknown)
                }, same: { CFEqual($0, $1) })
        {
            throw DriverError("Qt popup has a confirmed different window owner", code: .staleTarget)
        }
        if let owner = proof.ownerStamp?.owner {
            guard let graph = scope.windowEvidence else {
                throw DriverError("Qt popup owner boundary evidence unavailable", code: .inputUnavailable)
            }
            return try NativePopupOwnerBoundary.blocked(
                popup: proof.popup, owner: owner,
                windows: graph.windows.map { .init(ref: $0.ref, element: $0.element, parent: $0.parent, modal: $0.modal) },
                same: { CFEqual($0, $1) })
        }
        return []
    }

    /// Only NativeUnitBoundary's selected original-element HID contract can
    /// enter here. General target(input:true) keeps its original membership.
    func popupPointerBoundary(_ raw: Any?, qualification proof: NativePopupPointerQualification) throws -> [String] {
        let requested = try NativeTarget(raw)
        try requested.requireSession(session)
        let read = try applications.readRoot(try string(requested.node, label: "node"))
        guard read.application.processIdentifier == proof.pid, proof.context.process.pid == proof.pid else {
            throw DriverError("the popup pointer process changed", code: .staleTarget)
        }
        guard let original = read.popupOwner, original.matches(proof.context, same: { CFEqual($0, $1) }),
            CFEqual(read.element, proof.element)
        else { throw DriverError("the original popup observation changed", code: .staleTarget) }
        // A list uses its document as discovery hint. A split submenu is
        // already the working surface; its reverse branch owner is separate.
        let ownerHint = proof.context.kind == .list ? proof.context.owner : nil
        let scope = try inputScope(requested, canonicalize: false, observed: read, popupOwner: ownerHint)
        try read.validate()
        guard scope.blocked.isEmpty else { return scope.blocked }
        guard let graph = scope.windowEvidence else {
            throw DriverError("popup owner window evidence unavailable", code: .inputUnavailable)
        }
        let unit = NativeElementPointerUnit(
            application: scope.application, window: try scope.requireWindow(), element: read.element,
            logicalWindow: read.observedInteractionSurface)
        let current = WindowGeometry.owningWindow(
            read.element, pid: unit.application.processIdentifier, in: unit.window)
        let facts = NativePopupAXFacts(
            pid: unit.application.processIdentifier, until: RequestDiagnostics.deadline ?? .infinity,
            check: {
                try RequestDiagnostics.checkCancellation()
                if let until = RequestDiagnostics.deadline, ProcessInfo.processInfo.systemUptime >= until {
                    throw RequestDeadlineExceeded()
                }
            }).facts()
        return try NativePopupPointerBoundary.validate(
            proof, original: read.popupOwner, leaf: read.element, ancestors: read.ancestors, popup: unit.window,
            currentOwner: current, facts: facts, sample: { try unit.popupPhysicalSample(proof.geometry) },
            same: { CFEqual($0, $1) }, ownerBoundary: { popup, owner in
                return try NativePopupOwnerBoundary.blocked(
                    popup: popup, owner: owner,
                    windows: graph.windows.map { .init(ref: $0.ref, element: $0.element, parent: $0.parent, modal: $0.modal) },
                    same: { CFEqual($0, $1) })
            })
    }

    func presentedPopupPress(_ raw: Any?) throws -> NativePresentedPopupPress? {
        let target = try NativeTarget(raw)
        try target.requireSession(session)
        guard let instance = target.instance, let surface = target.surface, let node = target.node,
            target.capture == nil, let popup = directory.surface(surface),
            let native = popup.native, native.level == Int(CGWindowLevelForKey(.popUpMenuWindow)),
            let menu = popup.element
        else {
            NativePointerTiming.record("presentedPopupPressSource", metadata: {
                ["surface": target.surface as Any? ?? NSNull(), "registered": target.surface.flatMap(directory.surface) != nil,
                 "nativeWindow": target.surface.flatMap(directory.surface)?.native?.mapping.id as Any? ?? NSNull()]
            })
            return nil
        }
        let entry = try appSelections.entry(instance)
        let pid = entry.owner.processIdentifier
        guard entry.root == target.rootWindow, entry.root == popup.window, popup.owner.isEqual(entry.owner),
            native.process.pid == pid else { return nil }
        if native.menuHost == nil, let document = popup.menuDocumentAtObservation, let application = try presentedApplicationMenuPress(
            target, source: popup, registered: menu, native: native, document: document)
        {
            return application
        }
        NativePointerTiming.record("presentedPopupPressApplication", metadata: {
            ["surface": surface, "nativeSource": native.mapping.id,
             "hasOriginalDocument": popup.menuDocumentAtObservation != nil]
        })
        guard let hostRef = popup.contentHost, let host = directory.windowElement(hostRef, owner: entry.owner),
            !CFEqual(menu, host) else { return nil }

        @MainActor func sample() throws -> NativePresentedPopupPress.Evidence? {
            try RequestDiagnostics.checkCancellation()
            let currentEntry = try appSelections.entry(instance)
            guard currentEntry.owner.isEqual(entry.owner), currentEntry.root == target.rootWindow,
                let current = directory.surface(surface), current.owner.isEqual(entry.owner),
                current.window == popup.window, current.contentHost == hostRef,
                current.native?.process == native.process, current.native?.mapping.id == native.mapping.id,
                current.element.map({ CFEqual($0, menu) }) == true,
                NativeProcessIdentity.read(pid) == native.process
            else { return nil }
            let read = try applications.readRoot(node)
            guard read.scope == surface, read.application.isEqual(entry.owner),
                read.ancestors.last.map({ CFEqual($0, menu) }) == true,
                try NativePresentedPopupPress.confirmsMembership(
                leaf: read.element, menu: menu, host: host, same: CFEqual,
                parent: {
                    try RequestDiagnostics.checkCancellation()
                    return AXAccess.element($0, kAXParentAttribute)
                }, role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
                children: {
                    try RequestDiagnostics.checkCancellation()
                    return AXAccess.elements($0, kAXChildrenAttribute, limit: 2048)
                }, visible: { AXAccess.elements($0, kAXVisibleChildrenAttribute, limit: 256) }),
                AXAccess.enabled(read.element) == true,
                !NativeMenuCommandPolicy.requiresPointer(
                    application: entry.owner, element: read.element, role: kAXMenuItemRole)
            else { return nil }
            var actions: CFArray?
            guard AXUIElementCopyActionNames(read.element, &actions) == .success,
                (actions as? [String])?.contains(kAXPressAction) == true,
                let nativeWindows = NativeWindows.listIfAvailable(entry.owner)
            else { return nil }
            let windows = try applications.windows(
                entry.owner, nativeWindows: nativeWindows, contentRoot: host, purpose: .inputValidation)
            guard windows.contains(where: { $0.ref == hostRef && CFEqual($0.element, host) && $0.modal != true }),
                try NativeWindowBoundary.blocked(
                    root: hostRef, target: hostRef,
                    windows: windows.map { .init(ref: $0.ref, parent: $0.parent, modal: $0.modal == true) }).isEmpty,
                NativeMenuSurfaces.mapping(menu, pid: pid)?.id == native.mapping.id,
                NativeProcessIdentity.read(pid) == native.process
            else { return nil }
            try RequestDiagnostics.checkCancellation()
            return .init(process: native.process, window: native.mapping.id, host: host, menu: menu, leaf: read.element)
        }

        guard let evidence = try NativeFixedInputWindow.available({ try sample() }) else { return nil }
        return NativePresentedPopupPress(binding: target.wire, application: entry.owner, evidence: evidence, sample: sample)
    }

    private func presentedApplicationMenuPress(
        _ target: NativeTarget, source: NativeDirectory.Surface, registered: AXUIElement,
        native: NativeWindows.Window, document: NativeDirectory.Surface.MenuDocument
    ) throws -> NativePresentedPopupPress? {
        let app = source.owner, pid = app.processIdentifier
        guard let node = target.node, document.process == native.process else { return nil }
        let root = AXUIElementCreateApplication(pid)
        AXMessaging.configure(root, timeout: 0.05)

        @MainActor func sample() throws -> NativePresentedPopupPress.Evidence? {
            try RequestDiagnostics.checkCancellation()
            func unavailable(_ stage: String) -> NativePresentedPopupPress.Evidence? {
                NativePointerTiming.record("presentedApplicationMenuPress", metadata: {
                    ["stage": stage, "surface": source.scope, "nativeSource": native.mapping.id,
                     "document": document.window]
                })
                return nil
            }
            guard let current = directory.surface(source.scope), current.retainsPhysicalPopup(source),
                current.element.map({ CFEqual($0, registered) }) == true,
                current.menuDocumentAtObservation?.window == document.window,
                NSWorkspace.shared.frontmostApplication?.isEqual(app) == true,
                NativeProcessIdentity.read(pid) == native.process,
                let focus = NativeForegroundWindow.focused(pid), focus.id == document.window,
                CFEqual(focus.element, document.element),
                let row = WindowServerInfo.window(document.window),
                (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid,
                (row[kCGWindowLayer as String] as? NSNumber)?.intValue == Int(CGWindowLevelForKey(.normalWindow))
            else { return unavailable("document") }
            if let main = AXAccess.element(root, kAXMainWindowAttribute), !CFEqual(main, document.element) {
                return unavailable("mainDocument")
            }
            guard AXAccess.read(focus.element, kAXModalAttribute).value as? Bool != true else {
                return unavailable("modalDocument")
            }
            if let sheets = AXAccess.read(focus.element, "AXSheets").value as? [AXUIElement], !sheets.isEmpty {
                return unavailable("attachedSheet")
            }

            let read = try applications.readRoot(node)
            let reader = AXRelationReader()
            guard read.scope == source.scope, read.application.isEqual(app),
                read.ancestors.contains(where: { CFEqual($0, registered) }),
                let bar = AXAccess.element(root, kAXMenuBarAttribute),
                let path = try NativePresentedPopupPress.applicationMenuPath(
                    leaf: read.element, source: registered, bar: bar, same: CFEqual,
                    parent: {
                        try RequestDiagnostics.checkCancellation()
                        return AXAccess.element($0, kAXParentAttribute)
                    }, role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
                    children: { try NativeMenuUnit.menuChildren($0, limit: 512, reader: reader) },
                    visible: { AXAccess.elements($0, kAXVisibleChildrenAttribute, limit: 256) })
            else { return unavailable("retainedMenuPath") }
            let menu = path[1]
            var actions: CFArray?
            guard AXAccess.enabled(read.element) == true,
                AXUIElementCopyActionNames(read.element, &actions) == .success,
                (actions as? [String])?.contains(kAXPressAction) == true,
                !NativeMenuCommandPolicy.requiresPointer(
                    application: app, element: read.element, role: kAXMenuItemRole)
            else { return unavailable("press") }
            guard let originalMapping = NativeMenuSurfaces.mapping(registered, pid: pid),
                originalMapping.id == native.mapping.id,
                let leafMapping = CFEqual(registered, menu) ? originalMapping : NativeMenuSurfaces.mapping(menu, pid: pid),
                NativeProcessIdentity.read(pid) == native.process,
                NSWorkspace.shared.frontmostApplication?.isEqual(app) == true,
                let finalFocus = NativeForegroundWindow.focused(pid), finalFocus.id == document.window,
                CFEqual(finalFocus.element, document.element)
            else { return unavailable("physicalPopup") }
            try RequestDiagnostics.checkCancellation()
            return .init(process: native.process, window: leafMapping.id, host: document.element, menu: menu,
                         leaf: read.element, applicationPath: path)
        }
        guard let evidence = try NativeFixedInputWindow.available({ try sample() }) else { return nil }
        return NativePresentedPopupPress(binding: target.wire, application: app, evidence: evidence, sample: sample)
    }

    func popupPointerUnit(_ binding: [String: Any], qualification proof: NativePopupPointerQualification) throws
        -> any NativePopupPointerInput
    {
        let target = try NativeTarget(binding)
        try target.requireSession(session)
        let read = try applications.readRoot(try string(target.node, label: "node"))
        guard read.scope == target.surface, read.application.processIdentifier == proof.pid,
            CFEqual(read.element, proof.element), let observed = read.observedInteractionSurface,
            CFEqual(observed, proof.context.popup)
        else { throw DriverError("popup pointer prototype changed", code: .staleTarget) }
        // Construction follows the production final boundary and grants no
        // input. Delivery will re-enter that boundary before every OS event.
        let unit = NativeElementPointerUnit(
            application: read.application, window: proof.context.popup, element: read.element,
            logicalWindow: observed)
        return NativePopupPointerUnit(element: unit, qualification: proof)
    }

    func receiverRelation(
        _ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver?
    ) throws -> NativeReceiverRelation? {
        guard let receiver else { return nil }
        let editor = try actuator?.node ?? string(binding["node"], label: "node")
        guard receiver.reference != editor else {
            throw DriverError("related receiver must differ from its control", code: .invalidRequest)
        }
        var related = binding
        related["node"] = receiver.reference
        _ = try inputBinding(related)
        return NativeReceiverRelation(
            editor: try applications.readRoot(editor).element,
            related: try applications.readRoot(receiver.reference).element, selection: receiver)
    }

    func checkInputContextReceiver(
        _ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver,
        optionalFocusRow: AXUIElement?
    ) throws {
        guard actuator == nil, case .containedFocus(let row) = receiver,
            let original = binding["node"] as? String, original != row, let optionalFocusRow
        else {
            _ = try receiverRelation(binding, actuator: actuator, receiver: receiver)
            return
        }
        let originalElement = try applications.readRoot(original).element
        guard !CFEqual(originalElement, optionalFocusRow) else {
            _ = try receiverRelation(binding, actuator: actuator, receiver: receiver)
            return
        }
        var related = binding
        related["node"] = row
        try Self.checkOptionalFocusRow(
            resolveRow: { _ = try inputBinding(related) },
            rowRole: { AXAccess.read(optionalFocusRow, kAXRoleAttribute) },
            revalidateOriginal: {
                let current = try target(binding, input: true)
                guard CFEqual(try applications.readRoot(original).element, originalElement) else {
                    throw DriverError("original keyboard target changed", code: .staleTarget)
                }
                guard current.scope.blocked.isEmpty else {
                    throw DriverError("original keyboard target is blocked by a modal", code: .blockedByModal)
                }
            })
    }

    static func checkOptionalFocusRow(
        resolveRow: () throws -> Void, rowRole: () -> AXRead<CFTypeRef>, revalidateOriginal: () throws -> Void
    ) throws {
        do {
            try resolveRow()
        } catch let error as ClassifiedFailure where error.code == .staleTarget {
            try RequestDiagnostics.checkCancellation()
            guard case .invalid = rowRole() else { throw error }
            try revalidateOriginal()
            try RequestDiagnostics.checkCancellation()
            throw NativeRouteUnavailable(description: "optional focused row expired")
        }
    }

    func actionContextUnit(_ binding: [String: Any], action: String) throws -> (any NativeApplicationContextInput)? {
        guard action == kAXPressAction || action == kAXShowMenuAction else { return nil }
        let scope = try inputScope(binding)
        guard NativeObjectActionPolicy.applicationContextEligible(
            action: action, hasWindow: scope.window != nil, applicationMenu: scope.menuRoot != nil)
        else { return nil }
        // The original registry/provider attachment establishes this host;
        // AppKit target/action activity is not specific to Web content or role.
        let node = try string(binding["node"], label: "node")
        _ = try applications.readRoot(node)
        return NativeApplicationContextUnit(
            application: scope.application, commandWindow: scope.window.flatMap { BackgroundEvents.nativeWindowID($0) })
    }

    func applicationKeyboardUnit(_ binding: [String: Any]) throws -> NativeApplicationKeyboardUnit? {
        guard binding["node"] is NSNull, binding["rootWindow"] is NSNull, binding["capture"] is NSNull else {
            return nil
        }
        let scope = try inputScope(binding)
        guard scope.window == nil, let menu = scope.menuRoot else { return nil }
        return .init(application: scope.application, menu: menu)
    }

    func keyboardUnit(
        _ source: NativeUnitTarget, actuator: NativeInspectQuery.Actuator? = nil,
        receiver: NativeInspectQuery.Receiver? = nil
    ) throws -> NativeKeyboardUnit {
        let scope = try source.resolve { try inputScope($0) }
        let binding = scope.wire
        let node = actuator?.node ?? (binding["node"] as? String)
        let window = try scope.requireWindow()
        let read = try node.map { try applications.readRoot($0) }
        let owned = try read.flatMap { original in
            try original.cellEditorState?.resolve(
                element: original.element, application: scope.application, window: window)
        }
        return NativeKeyboardUnit(
            application: scope.application, window: window,
            element: owned?.element ?? read?.element,
            receiverRelation: try receiverRelation(binding, actuator: actuator, receiver: receiver),
            cellEditorState: read?.cellEditorState, cellEditor: owned?.proof,
            windowCommandScope: binding["node"] is NSNull,
            boundaryCoverageComplete: scope.windowEvidence?.coverageComplete == true,
            windowRead: (binding["surface"] as? String).map { ($0, applications.chromiumWindowReads) })
    }

    func selectedTextUnit(
        _ source: NativeUnitTarget, actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver? = nil
    ) throws -> NativeSelectedTextUnit {
        let scope = try source.resolve { try inputScope($0) }
        let binding = scope.wire
        let node = try actuator?.node ?? string(binding["node"], label: "node")
        let window = try scope.requireWindow()
        let read = try applications.readRoot(node)
        let owned = try read.cellEditorState?.resolve(
            element: read.element, application: scope.application, window: window)
        return NativeSelectedTextUnit(
            application: scope.application, window: window,
            element: owned?.element ?? read.element,
            receiverRelation: try receiverRelation(binding, actuator: actuator, receiver: receiver),
            cellEditor: owned?.proof)
    }

    func elementPointerUnit(_ source: NativeUnitTarget, actuator: NativeInspectQuery.Actuator? = nil) throws
        -> NativeElementPointerUnit
    {
        let scope = try source.resolve { try inputScope($0) }
        let binding = scope.wire
        let node = try string(binding["node"], label: "node")
        let scrolling = actuator?.relation == "scrollPointer"
        let wheelHost = scrolling ? actuator?.region : nil
        let geometry = actuator?.anchor ?? wheelHost ?? node
        let read = try applications.readRoot(geometry)
        let scrollOrigin: AXUIElement?
        if scrolling, let anchor = actuator?.anchor, anchor != node {
            scrollOrigin = try applications.readRoot(node).element
        } else { scrollOrigin = nil }
        let scrollPageHost: AXUIElement?
        if actuator?.anchor != nil, let wheelHost {
            scrollPageHost = try applications.readRoot(wheelHost).element
        } else {
            scrollPageHost = nil
        }
        // Use the same original-observation anchor as Qt offer sampling and
        // final validation; generic nested-surface absence cannot erase it.
        let combo = try actuator == nil ? NativeQtComboChoice.query(
            element: read.element, role: AXAccess.read(read.element, kAXRoleAttribute).value as? String,
            observedWindow: read.observedInteractionSurface, ancestors: read.ancestors,
            pid: scope.application.processIdentifier) : nil
        return NativeElementPointerUnit(
            application: scope.application, window: try combo?.popup ?? scope.requireWindow(),
            element: read.element,
            member: try actuator.map { try applications.readRoot($0.node).element }, kind: scrolling ? .scroll : .click,
            logicalWindow: read.observedInteractionSurface, qtComboChoice: combo,
            scrollAnchorRequired: actuator?.anchor != nil, scrollPageHost: scrollPageHost, scrollOrigin: scrollOrigin)
    }

    func menuUnit(_ binding: [String: Any], within: [String] = []) throws -> NativeMenuUnit {
        let scope = try inputScope(binding)
        guard let root = scope.menuRoot, let node = binding["node"] as? String else {
            throw DriverError("menu unit requires an application-menu element", code: .invalidRequest)
        }
        let target = try applications.readRoot(node)
        // The addressed leaf is validated as a target. The retained ancestors
        // describe a native path that the menu unit checks before dispatch.
        let anchors = try within.map { try applications.retainedElement($0, scope: target.scope) }
        return NativeMenuUnit(
            application: scope.application, window: scope.window, root: root,
            command: NativeMenuCommand(references: within + [node], path: anchors + [target.element],
                                       register: applications.registerMenuBranch, retire: applications.retireMenuItem),
            attachedDialogs: scope.window.flatMap {
                NativeMenuAttachedDialogs.candidate(root: $0, evidence: scope.windowEvidence,
                                                    pid: scope.application.processIdentifier)
            })
    }

    func scrollUnit(_ binding: [String: Any], actuator: NativeInspectQuery.Actuator) throws -> NativeScrollUnit {
        guard actuator.relation == "scrollPage", let region = actuator.region, let bar = actuator.bar,
            let requested = binding["node"] as? String
        else { throw DriverError("scrolling requires a selected native page route", code: .invalidRequest) }
        func object(_ ref: String) throws -> AXUIElement {
            var selected = binding
            selected["node"] = ref
            let current = try target(selected, input: true)
            guard current.scope.blocked.isEmpty else {
                throw DriverError("scrolling target is blocked by a modal", code: .blockedByModal)
            }
            return try applications.readRoot(ref).element
        }
        let originalRequested = try object(requested)
        let originalRegion = try object(region)
        func proxy(_ ref: String) throws -> AXUIElement {
            // The live identity check can retire its registry entry. Keep
            // the auxiliary AX proxy long enough to classify that failure.
            guard ref != requested, ref != region, let scope = binding["surface"] as? String,
                let retained = try? applications.retainedElement(ref, scope: scope),
                !CFEqual(retained, originalRequested), !CFEqual(retained, originalRegion)
            else { return try object(ref) }
            do { return try object(ref) }
            catch let error as ClassifiedFailure where error.code == .staleTarget {
                guard case .invalid = AXAccess.read(retained, kAXRoleAttribute) else { throw error }
                let currentRequested = try object(requested)
                let currentRegion = try object(region)
                guard CFEqual(currentRequested, originalRequested), CFEqual(currentRegion, originalRegion) else {
                    throw error
                }
                try NativeScrollUnit.validateOriginalRegion(requested: currentRequested, region: currentRegion)
                throw NativeRouteUnavailable(description: "native scrolling object expired")
            }
        }
        return NativeScrollUnit(
            requested: originalRequested, region: originalRegion, bar: try proxy(bar),
            button: try proxy(actuator.node))
    }

    func same(_ a: [String: Any], _ b: [String: Any]) -> Bool { NSDictionary(dictionary: a).isEqual(to: b) }

    func directoryTarget(_ raw: Any?) throws -> [String: Any]? {
        let value = try NativeTarget(raw)
        try value.requireSession(session)
        return value.isDiscovery ? value.wire : nil
    }

    func windowTarget(_ raw: Any?) throws -> [String: Any] {
        var value = try NativeTarget(raw)
        guard value.session == session, value.node == nil, value.capture == nil else {
            throw DriverError(
                "window capture requires this session's window binding, without an element or old image",
                code: .invalidRequest)
        }
        let resolved = try directory.windowScope(
            instance: string(value.instance, label: "instance"), root: value.rootWindow,
            surface: string(value.surface, label: "surface"), preferAX: true)
        value.rootWindow = resolved.root
        return value.wire
    }

    func observationTarget(_ raw: Any?) throws -> (wire: [String: Any], node: String) {
        var value = try NativeTarget(raw)
        let node = try string(value.node, label: "node")
        var window = value
        window.node = nil
        let scope = try readScope(window.wire)
        let observed = try applications.nativeReadTarget(node)
        let surface = try string(scope.wire["surface"], label: "surface")
        guard observed.scope == surface, observed.application.isEqual(scope.owner) else {
            throw DriverError("observed node belongs to another UI scope", code: .staleTarget)
        }
        if directory.applicationRoot(surface)?.kind == .applicationContent {
            _ = try directory.applicationRootScope(
                instance: string(value.instance, label: "instance"), root: value.rootWindow,
                surface: surface, containing: observed.element)
        }
        value.rootWindow = scope.wire["rootWindow"] as? String
        return (value.wire, node)
    }

    func readScope(_ raw: Any?) throws -> (wire: [String: Any], owner: NSRunningApplication) {
        let value = try NativeTarget(raw)
        guard value.session == session, value.node == nil, value.capture == nil else {
            throw DriverError("UI-root observation requires this session's read binding", code: .invalidRequest)
        }
        if let appRoot = try directory.applicationRootScope(
            instance: string(value.instance, label: "instance"), root: value.rootWindow,
            surface: string(value.surface, label: "surface"))
        {
            return (value.wire, appRoot.owner)
        }
        let window = try windowTarget(value.wire)
        guard let surface = directory.surface(try string(window["surface"], label: "surface")) else {
            throw DriverError("observed window scope is unavailable", code: .staleTarget)
        }
        return (window, surface.owner)
    }
}

/// One synchronous check of the fixed wheel members. Each member keeps its
/// own live identity, native window rows, interaction surface and modal check.
/// Share only a complete AX window enumeration with the same physical graph.
@MainActor final class NativeWheelWindowRead {
    typealias Rows = [NativeApplicationAccess.Window]
    private var previous: (owner: NSRunningApplication, root: AXUIElement, native: [NativeWindows.Window], windows: Rows)?

    func read(
        owner: NSRunningApplication, root: AXUIElement?, native: [NativeWindows.Window],
        sample: () throws -> (windows: Rows, complete: Bool)
    ) rethrows -> Rows {
        if let previous, let root, owner.isEqual(previous.owner),
           CFEqual(root, previous.root), native == previous.native {
            return previous.windows
        }
        previous = nil
        let result = try sample()
        if let root, !native.isEmpty, result.complete {
            previous = (owner, root, native, result.windows)
        }
        return result.windows
    }
}
