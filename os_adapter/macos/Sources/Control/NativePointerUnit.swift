// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Window-directed transport can address background content without global
/// activation. Readiness permits one delivery; its receipt leaves the actual
/// content effect unconfirmed until a subsequent observation.
enum NativePointerReadiness {
    enum Requirement { case contentReceiver, foregroundWindowPoint, addressedWindow }
    enum WindowKind { case keyRequiring, otherDeclared, visualOnly, identityConflict }
    enum WindowFocus: Equatable {
        case target, otherWindow, absent, unresolved, failed, notRequired
        var reported: Bool { self == .target || self == .otherWindow }
    }

    /// A positive native mapping takes precedence over object equality. A
    /// missing optional bridge is not a conflicting identity.
    static func focusIdentity(nativeID: CGWindowID?, retainedEqual: Bool, targetID: CGWindowID) -> WindowFocus {
        if let nativeID { return nativeID == targetID ? .target : .otherWindow }
        return retainedEqual ? .target : .unresolved
    }

    /// A captured menu is rendered by its proven popup, even when the AX
    /// owning-window bridge names the document containing its opener.
    static func nativeWindowMatches(reported: CGWindowID?, expected: CGWindowID, presentedMenu: Bool) -> Bool? {
        if presentedMenu { return true }
        return reported.map { $0 == expected }
    }

    @MainActor static func isolatedExposedDrag(
        _ host: WindowGeometry.WindowMapping, foreground: pid_t, ordered: [NativeWindowOrder.Window],
        auxiliaries: Set<CGWindowID>
    ) -> Bool {
        guard let foregroundIndex = ordered.firstIndex(where: { $0.pid == foreground }),
              let targetIndex = ordered.firstIndex(where: { $0.id == host.id && $0.pid == host.pid }),
              foregroundIndex < targetIndex else { return false }
        return ordered.allSatisfy { row in
            if row.pid == foreground { return !row.frame.intersects(host.frame) }
            if row.pid == host.pid { return row.id == host.id || auxiliaries.contains(row.id) }
            return true
        }
    }

    private enum Field: Equatable {
        case declared(String), absent, failed
        init(_ read: AXRead<CFTypeRef>) {
            switch read {
            case .unsupported, .unavailable(.noValue): self = .absent
            case .value(let value):
                if let value = value as? String {
                    self = value.isEmpty || value == kAXUnknownSubrole ? .absent : .declared(value)
                } else {
                    self = .failed
                }
            default: self = .failed
            }
        }
    }

    static func windowKind(
        role: AXRead<CFTypeRef>, subrole: AXRead<CFTypeRef>, nativeWindowMatches: Bool?,
        observed: [String: AXRead<CFTypeRef>]? = nil
    ) -> WindowKind {
        guard nativeWindowMatches != false else { return .identityConflict }
        let role = Field(role), subrole = Field(subrole)
        // Labels choose preparation, not window identity. Use a current
        // declaration even if its semantics changed; retain an original only
        // when the provider is temporarily unable to report the field.
        func declaration(_ field: Field, original: AXRead<CFTypeRef>?) -> String? {
            if case .declared(let value) = field { return value }
            if let original, case .declared(let value) = Field(original) { return value }
            return nil
        }
        guard let role = declaration(role, original: observed?[kAXRoleAttribute]) else { return .visualOnly }
        // Menus and declared content scopes need not expose an AX window ID.
        // Their retained capture/element boundary still owns the physical hit.
        guard role == kAXWindowRole else { return .otherDeclared }
        guard let subrole = declaration(subrole, original: observed?[kAXSubroleAttribute]) else { return .visualOnly }
        // A nonactivating NSPanel can itself declare AXSystemDialog. Do not
        // infer key eligibility from dialog names or impose a key requirement
        // on menus/panels. This strong gate covers standard documents only.
        return subrole == kAXStandardWindowSubrole ? .keyRequiring : .otherDeclared
    }

    static func ready(
        kind: NativePointerIntent.Kind, foreground: Bool, windowKind: WindowKind, focus: WindowFocus,
        initialFocus: WindowFocus? = nil, backgroundPrepared: Bool,
        backgroundReportedActive: Bool? = nil, requirement: Requirement = .contentReceiver,
        qualifiedDirectedScroll: Bool = false,
        presentedMenuReceiver: @autoclosure () -> Bool = false
    ) -> Bool {
        // Foreground here already includes the exact original window hit.
        // A prior synthetic focus receipt cannot discharge this requirement.
        if requirement == .addressedWindow { return windowKind != .identityConflict }
        guard requirement != .foregroundWindowPoint || foreground else { return false }
        if foreground {
            if kind == .scroll { return true }
            switch windowKind {
            case .keyRequiring:
                switch focus {
                case .target: return true
                case .otherWindow: return false
                case .absent: return initialFocus?.reported != true
                // A provider failure or missing private bridge does not prove
                // a different key window. Keep the exact physical visual route.
                case .unresolved, .failed, .notRequired: return true
                }
            case .otherDeclared, .visualOnly: return true
            case .identityConflict: return false
            }
        }
        // A qualified wheel already has its native window and viewport. It
        // uses directed tracking and does not need the app to become active.
        if kind == .scroll && qualifiedDirectedScroll { return windowKind != .identityConflict }
        if !backgroundPrepared {
            // An already presented, exactly associated menu owns its tracking
            // receiver. Activating its document would cancel that receiver.
            return kind == .click && requirement == .contentReceiver && windowKind == .otherDeclared
                && presentedMenuReceiver()
        }
        switch windowKind {
        case .identityConflict: return false
        case .keyRequiring:
            // AXFocused belongs to the keyboard-focused element, which may be
            // a text field inside this key window. The application's
            // AXFocusedWindow establishes the window receiver instead.
            return focus == .target && backgroundReportedActive == true
        case .visualOnly: return kind == .scroll
        case .otherDeclared: return true
        }
    }
}

/// Object pointer contracts default to addressed transport. Explicit global
/// input has its own native primitive and never enters this window unit.
enum NativePointerDeliveryPolicy {
    static func delivery(_ selected: NativeClickDelivery?) -> NativeClickDelivery {
        selected ?? .windowDirected
    }
}

/// One selected native window route. No target search, foreground fallback,
/// screenshot refresh, AXPress substitution or post-dispatch retry lives here.
@MainActor struct NativePointerUnit {
    /// Supplied only by the Element route after checking its binding and
    /// selecting a point. Refreshability is a separate property of the hit.
    struct ElementPoint { let refresh: (() throws -> NativeElementPointerUnit.Geometry)? }

    let application: NSRunningApplication
    let window: WindowGeometry.WindowMapping
    let nativeWindow: AXUIElement?
    private let observedWindowAttributes: [String: AXRead<CFTypeRef>]?
    private let capturedImage: NativeCapture.Entry?
    private let recipientElement: AXUIElement?
    var readsSystemCursor = false
    private let qualifiedElementScroll: Bool
    let pointerRequirement: NativePointerReadiness.Requirement
    private var target: BackgroundTarget { BackgroundTarget(application) }

    init(
        application: NSRunningApplication, window: WindowGeometry.WindowMapping, nativeWindow: AXUIElement? = nil,
        observedWindowAttributes: [String: AXRead<CFTypeRef>]? = nil,
        capturedImage: NativeCapture.Entry? = nil,
        pointerRequirement: NativePointerReadiness.Requirement = .contentReceiver,
        recipientElement: AXUIElement? = nil, qualifiedElementScroll: Bool = false, readsSystemCursor: Bool = false
    ) {
        self.application = application
        self.window = window
        self.nativeWindow = nativeWindow
        self.observedWindowAttributes = observedWindowAttributes
        self.capturedImage = capturedImage
        self.pointerRequirement = pointerRequirement
        self.recipientElement = recipientElement
        self.qualifiedElementScroll = qualifiedElementScroll
        self.readsSystemCursor = readsSystemCursor
    }

    init(capture: NativeCapture.Input, pointerRequirement: NativePointerReadiness.Requirement = .addressedWindow) {
        self.init(
            application: capture.entry.surface.native?.application ?? capture.entry.surface.owner,
            window: capture.mapping, nativeWindow: capture.entry.surface.element,
            observedWindowAttributes: capture.entry.windowAttributes, capturedImage: capture.entry,
            pointerRequirement: pointerRequirement)
    }

    func requiring(_ requirement: NativePointerReadiness.Requirement) -> Self {
        Self(
            application: application, window: window, nativeWindow: nativeWindow,
            observedWindowAttributes: observedWindowAttributes, capturedImage: capturedImage,
            pointerRequirement: requirement, recipientElement: recipientElement,
            qualifiedElementScroll: qualifiedElementScroll, readsSystemCursor: readsSystemCursor)
    }

    /// QUERY: a new snapshot for an input that has not begun. The retained
    /// capture's pixel basis and native identity are never changed.
    func resolvingCaptureTranslation() throws -> Self {
        guard let capturedImage else { return self }
        let current = try capturedImage.screen.inputMapping(capturedImage.mapping)
        return Self(
            application: application, window: current, nativeWindow: nativeWindow,
            observedWindowAttributes: observedWindowAttributes, capturedImage: capturedImage,
            pointerRequirement: pointerRequirement, recipientElement: recipientElement,
            qualifiedElementScroll: qualifiedElementScroll, readsSystemCursor: readsSystemCursor)
    }

    func foregroundWindow(at point: CGPoint? = nil) -> Bool {
        target.isForeground && inputWindowHit(at: point).windowID == window.id
    }

    func inputWindowHit(at point: CGPoint? = nil) -> NativeInputWindowHit {
        BackgroundEvents.inputWindowHit(
            at: point ?? CGPoint(x: window.frame.midX, y: window.frame.midY), retained: window,
            nativeWindow: nativeWindow)
    }

    private var windowKind: NativePointerReadiness.WindowKind {
        // Standard documents need exact-window preparation before their first
        // button. Initial AX absence retains the foreground visual route.
        guard let nativeWindow else { return .visualOnly }
        var pid: pid_t = 0
        guard AXUIElementGetPid(nativeWindow, &pid) == .success else { return .visualOnly }
        guard pid == window.pid else { return .identityConflict }
        let role = AXAccess.read(nativeWindow, kAXRoleAttribute)
        let subrole = AXAccess.read(nativeWindow, kAXSubroleAttribute)
        return NativePointerReadiness.windowKind(
            role: role, subrole: subrole,
            nativeWindowMatches: NativePointerReadiness.nativeWindowMatches(
                reported: BackgroundEvents.nativeWindowID(nativeWindow), expected: window.id,
                presentedMenu: capturedMenuMappingIsCurrent),
            observed: observedWindowAttributes)
    }

    var clickApplicationContext: NativeApplicationContextUnit {
        var context = NativeApplicationContextUnit(
            application: application, commandWindow: window.id, use: pointerRequirement == .addressedWindow ? .addressedPointer : .ordinary)
        if let capturedImage {
            context.allowsObjectPost = {
                try NativePointerRecipient.withdrawnClickSurface(
                    window, window: nativeWindow, declaredWindow: capturedImage.surface.declaredCaptureWindowID) == nil
            }
        }
        return context
    }

    /// A named destination has no screenshot. Preserve its own declared
    /// document for this movement only. A later move may explicitly target
    /// another document in the same window. Missing replies prove no change.
    static func pendingElementDocument(
        _ node: String?, window: AXUIElement?,
        observed: (String, AXUIElement) -> String?,
        read: @escaping @MainActor (AXUIElement) -> AXRead<String> = { WindowGeometry.documentIdentity($0) }
    ) -> (@MainActor () throws -> Void)? {
        guard let node, let window, let expected = observed(node, window) else { return nil }
        return {
            try RequestDiagnostics.checkCancellation()
            if case .value(let current) = read(window), current != expected {
                throw DriverError("the drag destination now belongs to another document", code: .staleTarget)
            }
        }
    }

    /// A staged image retains its own document through the pending step.
    /// Once pressed, lack of a reply does not by itself break a held pair.
    func validateDragDocument(continuing: Bool) throws {
        try capturedImage?.screen.validateInputScope(continuingDrag: continuing)
    }

    func validateWindowIdentity() throws {
        guard let nativeWindow else { return }
        var pid: pid_t = 0
        let owner = AXUIElementGetPid(nativeWindow, &pid)
        if (owner == .success && pid != window.pid)
            || NativePointerReadiness.nativeWindowMatches(
                reported: BackgroundEvents.nativeWindowID(nativeWindow), expected: window.id,
                presentedMenu: capturedMenuMappingIsCurrent) == false
        {
            throw DriverError(
                "the retained accessibility window no longer matches the pointer destination", code: .staleTarget)
        }
    }


    private func windowFocus() -> NativePointerReadiness.WindowFocus {
        // Timeout belongs only to this fresh root proxy, never the retained
        // target or another equal AX object used by observation/input.
        let root = AXUIElementCreateApplication(window.pid)
        AXUIElementSetMessagingTimeout(root, 0.1)
        switch AXAccess.read(root, kAXFocusedWindowAttribute) {
        case .unsupported, .unavailable(.noValue): return .absent
        case .value(let raw):
            guard CFGetTypeID(raw) == AXUIElementGetTypeID() else { return .failed }
            let focused = unsafeDowncast(raw, to: AXUIElement.self)
            var pid: pid_t = 0
            guard AXUIElementGetPid(focused, &pid) == .success, pid == window.pid else { return .unresolved }
            let equal = nativeWindow.map { CFEqual(focused, $0) } ?? false
            // Bound this new non-target proxy before even the optional native
            // bridge. Never change the retained target's messaging policy.
            if !equal { AXUIElementSetMessagingTimeout(focused, 0.05) }
            var id = BackgroundEvents.nativeWindowID(focused)
            if id == nil && !equal {
                id = NativeInputWindowQuery.publicIdentity(of: focused, pid: window.pid).window?.id
            }
            return NativePointerReadiness.focusIdentity(nativeID: id, retainedEqual: equal, targetID: window.id)
        default: return .failed
        }
    }

    /// Cell-editor activation checks whether the established foreground route
    /// can receive its preparation gesture. Ordinary background pointer
    /// readiness is determined independently by its dispatch pipeline.
    func canPrepareWindowDirected(kind: NativePointerIntent.Kind = .click) -> Bool {
        kind == .scroll || target.isForeground
    }

    /// The caller supplies an already-checked physical foreground/window hit.
    /// Reuse this for offer sampling, preparation and final event validation.
    private struct Readiness {
        let ready: Bool
        let foreground: Bool
        let focus: NativePointerReadiness.WindowFocus
        let windowKind: NativePointerReadiness.WindowKind
        var foregroundPID: pid_t? = nil
        var hit: NativeInputWindowHit? = nil
        var backgroundPrepared: Bool? = nil
        var backgroundReportedActive: Bool? = nil
    }

    private func contentReadiness(
        foreground: Bool, kind: NativePointerIntent.Kind, declaredWindow: NativePointerReadiness.WindowKind? = nil,
        initialFocus: NativePointerReadiness.WindowFocus? = nil,
        requirement: NativePointerReadiness.Requirement? = nil, at point: CGPoint? = nil
    ) -> Readiness {
        // The declaration class is gesture-local. Rechecking labels for every
        // down/up would add slow provider RPCs to the event cadence. The real
        // object/process/window remain checked throughout. A held capture drag
        // continues its original receiver instead of repeating initial hit tests.
        let effectiveRequirement = requirement ?? pointerRequirement
        let addressed = effectiveRequirement == .addressedWindow
        let declared = declaredWindow ?? (addressed || kind == .scroll ? .visualOnly : windowKind)
        let focus = declared == .keyRequiring ? windowFocus() : .notRequired
        let prepared = !addressed && !foreground && BackgroundEvents.pointerPreparationIsCurrent(
            target, window: window, needsKeyWindow: kind != .scroll)
        let active = !foreground && declared == .keyRequiring ? reportedActive() : nil
        return Readiness(
            ready: (!addressed || BackgroundEvents.capabilities.windowDirectedTransport) && NativePointerReadiness.ready(
                kind: kind, foreground: foreground, windowKind: declared, focus: focus, initialFocus: initialFocus,
                backgroundPrepared: prepared,
                backgroundReportedActive: active, requirement: effectiveRequirement,
                qualifiedDirectedScroll: qualifiedElementScroll && BackgroundEvents.capabilities.windowDirectedTransport,
                presentedMenuReceiver: presentedMenu(at: point)),
            foreground: foreground, focus: focus, windowKind: declared,
            backgroundPrepared: foreground ? nil : prepared, backgroundReportedActive: active)
    }

    private func sampleReadiness(
        at point: CGPoint? = nil, kind: NativePointerIntent.Kind, delivery: NativeClickDelivery? = nil,
        requirement: NativePointerReadiness.Requirement? = nil
    ) -> Readiness {
        let selected = NativePointerDeliveryPolicy.delivery(delivery)
        let foregroundPID = NSWorkspace.shared.frontmostApplication?.processIdentifier
        let hit = foregroundPID == application.processIdentifier ? inputWindowHit(at: point) : nil
        let foreground = foregroundPID == application.processIdentifier && hit?.windowID == window.id
        var result: Readiness
        if selected != .windowDirected {
            result = Readiness(ready: false, foreground: foreground, focus: .notRequired, windowKind: .visualOnly)
        } else {
            result = contentReadiness(foreground: foreground, kind: kind, requirement: requirement, at: point)
        }
        result.foregroundPID = foregroundPID
        result.hit = hit
        return result
    }

    struct PhysicalClickSample {
        let ready: Bool
        let foreground: Bool
        let hit: NativeInputWindowHit?
        let windowKind: NativePointerReadiness.WindowKind
        let focus: NativePointerReadiness.WindowFocus

        init(
            ready: Bool, foreground: Bool, hit: NativeInputWindowHit?,
            windowKind: NativePointerReadiness.WindowKind = .visualOnly,
            focus: NativePointerReadiness.WindowFocus = .notRequired
        ) {
            self.ready = ready
            self.foreground = foreground
            self.hit = hit
            self.windowKind = windowKind
            self.focus = focus
        }
    }

    /// Preserve the already queried physical hit instead of reconstructing it
    /// from a ready boolean when a popup offer needs a typed point proof.
    func physicalClickSample(at point: CGPoint) -> PhysicalClickSample {
        let value = sampleReadiness(at: point, kind: .click)
        return .init(
            ready: value.ready && value.foreground, foreground: value.foreground, hit: value.hit,
            windowKind: value.windowKind,
            focus: value.focus)
    }

    private func diagnoseReadiness(_ value: Readiness, at point: CGPoint, phase: String) {
        guard WindowGeometry.inputDiagnosticsEnabled else { return }
        diagnose([
            "kind": "pointer_preparation_readiness", "phase": phase, "targetPID": application.processIdentifier,
            "window": window.id,
            "windowFrame": [window.frame.minX, window.frame.minY, window.frame.width, window.frame.height],
            "point": [point.x, point.y], "ready": value.ready, "foreground": value.foreground,
            "foregroundPID": value.foregroundPID as Any? ?? NSNull(),
            "windowKind": String(describing: value.windowKind), "windowFocus": String(describing: value.focus),
            "pointerRequirement": String(describing: pointerRequirement),
            "backgroundPrepared": value.backgroundPrepared as Any? ?? NSNull(),
            "backgroundReportedActive": value.backgroundReportedActive as Any? ?? NSNull(),
            "hitQueried": value.hit != nil, "hitWindow": value.hit?.windowID as Any? ?? NSNull(),
            "hitSource": value.hit?.source?.rawValue as Any? ?? NSNull(),
            "windowServerHit": value.hit.map { String(describing: $0.windowServer) } as Any? ?? NSNull(),
            "accessibilityHit": value.hit?.accessibility.map { String(describing: $0) } as Any? ?? NSNull()
        ])
    }

    /// This capture is already the exact live menu surface. Its tracker
    /// receives coordinates directly; it must not be re-prepared as a document.
    private var capturedMenuMappingIsCurrent: Bool {
        guard let capturedImage, let nativeWindow,
            capturedImage.surface.native?.menu != nil
                || observedWindowAttributes?[kAXRoleAttribute]?.value as? String == kAXMenuRole else { return false }
        return NativeMenuSurfaces.matches(nativeWindow, window: window)
    }

    private func presentedMenu(at point: CGPoint?) -> Bool {
        guard let point, window.frame.contains(point) else { return false }
        return capturedMenuMappingIsCurrent
    }

    func addressedPointerReceiver(
        at point: CGPoint,
        mechanismQualification: ((AXUIElement, String?, () -> AXUIElement?) throws -> NativeAddressedPointerReceiver.Qualification?)? = nil
    ) throws -> NativeAddressedPointerReceiver.Qualification {
        // This unit already retains the original WindowServer identity and
        // capture mapping. A physical coordinate can use this window even when the provider
        // does not declare a concrete control or semantic action at its location.
        guard let nativeWindow else { return .originalWindowPoint }
        try RequestDiagnostics.checkCancellation()
        if presentedMenu(at: point) { return .declaredInteraction }
        let sampled = NativeInputWindowQuery.pointHit(at: point, application: window.pid)
        let status = sampled.status
        try RequestDiagnostics.checkCancellation()
        guard status == .success, let hit = sampled.element, !CFEqual(hit, nativeWindow) else {
            diagnose([
                "kind": "pointer_receiver_evidence", "window": window.id, "queryStatus": status.rawValue,
                "nativeType": "AXUIElement", "supported": false,
                "qualification": NativeAddressedPointerReceiver.Qualification.originalWindowPoint.rawValue,
                "reason": "no concrete AX child; captured point retains its event window"
            ])
            return .originalWindowPoint
        }
        let role = AXAccess.read(hit, kAXRoleAttribute).value as? String
        lazy var owner = WindowGeometry.owningWindow(hit, pid: window.pid, in: nativeWindow)
        // Specialized receiver mechanisms consume this same fixed-point hit.
        // They may prove the original popup's forward ownership when Qt's
        // reverse AXWindow names its document, without another AX hit query.
        if let qualified = try mechanismQualification?(hit, role, { owner }) { return qualified }
        var rawActions: CFArray?
        let actionStatus = AXUIElementCopyActionNames(hit, &rawActions)
        let actions = actionStatus == .success ? rawActions as? [String] : nil
        let evidence = NativeAddressedPointerReceiver.query(hit, role: role, actions: actions)
        let within = owner.map { CFEqual($0, nativeWindow) } == true
        let qualification = evidence.qualification(concreteHit: true, sameWindow: within)
        let supported = qualification == .declaredInteraction
        diagnose([
            "kind": "pointer_receiver_evidence", "window": window.id, "queryStatus": status.rawValue,
            "nativeType": "AXUIElement", "role": role as Any? ?? NSNull(), "actions": actions as Any? ?? NSNull(),
            "actionStatus": actionStatus.rawValue, "sameWindow": within, "supported": supported,
            "qualification": qualification.rawValue,
            "reason": supported ? "concrete control with advertised interaction"
                : qualification == .sameWindowPoint
                    ? "concrete hit in original window; captured point retains its event window"
                    : "no addressed interaction capability"
        ])
        return qualification
    }

    func resolvedDelivery(_ selected: NativeClickDelivery?) -> NativeClickDelivery {
        NativePointerDeliveryPolicy.delivery(selected)
    }

    private func requireDirected(_ selected: NativeClickDelivery) throws {
        guard selected == .windowDirected else {
            throw DriverError("window pointer input requires directed delivery", code: .invalidRequest)
        }
    }

    private func reportedActive() -> Bool? {
        let root = AXUIElementCreateApplication(window.pid)
        AXUIElementSetMessagingTimeout(root, 0.1)
        return AXAccess.read(root, kAXFrontmostAttribute).value as? Bool
    }

    private func dragActivitySourceWindow(
        at point: CGPoint, host: WindowGeometry.WindowMapping, foreground: pid_t
    ) -> CGWindowID? {
        guard case .window(let hit) = BackgroundEvents.windowServerHit(at: point) else { return nil }
        if hit == host.id { return hit }
        // A regular document can become locally key underneath a floating
        // window. Its directed first press can still reach the source view.
        guard let cover = WindowServerInfo.window(hit),
              let owner = (cover[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value,
              owner != host.pid, owner != foreground,
              (cover[kCGWindowLayer as String] as? NSNumber)?.intValue
                == Int(CGWindowLevelForKey(.floatingWindow))
        else { return nil }
        return hit
    }

    private func coldDragApplication(
        _ host: WindowGeometry.WindowMapping, destination: CGPoint, foreground: pid_t
    ) -> AXUIElement? {
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == foreground,
              let nativeWindow, foreground != host.pid, BackgroundEvents.nativeWindowID(nativeWindow) == host.id,
              windowKind == .keyRequiring,
              BackgroundEvents.windowServerHit(at: destination) == .window(host.id),
              let ordered = NativeWindowOrder.snapshot()
        else { return nil }
        let root = AXUIElementCreateApplication(host.pid)
        AXUIElementSetMessagingTimeout(root, 0.05)
        guard AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == false,
              let windows = AXAccess.read(root, kAXWindowsAttribute).value as? [AXUIElement],
              windows.contains(where: { CFEqual($0, nativeWindow) })
        else { return nil }
        // A screenshot can create a non-modal sharing control inside the
        // document. A distinct document or an unclassified surface does not
        // establish that the process-wide notice will select this window.
        var auxiliaries = Set<CGWindowID>()
        for other in windows where !CFEqual(other, nativeWindow) {
            AXUIElementSetMessagingTimeout(other, 0.05)
            guard AXAccess.read(other, kAXSubroleAttribute).value as? String == kAXDialogSubrole,
                  AXAccess.read(other, kAXModalAttribute).value as? Bool == false,
                  let id = BackgroundEvents.nativeWindowID(other),
                  let row = ordered.first(where: { $0.id == id && $0.pid == host.pid }),
                  host.frame.contains(row.frame)
            else { return nil }
            auxiliaries.insert(id)
        }
        guard NativePointerReadiness.isolatedExposedDrag(
            host, foreground: foreground, ordered: ordered, auxiliaries: auxiliaries) else { return nil }
        return root
    }

    func backgroundPreparationAvailable(kind: NativePointerIntent.Kind = .click) -> Bool {
        guard pointerRequirement != .foregroundWindowPoint else { return false }
        if pointerRequirement == .addressedWindow { return BackgroundEvents.capabilities.windowDirectedTransport }
        if target.isForeground || kind == .scroll { return true }
        switch windowKind {
        case .keyRequiring, .otherDeclared:
            // A live internal receiver can be prepared without changing the
            // system foreground. Dispatch rechecks that receiver independently
            // of the synthetic transport-preparation record.
            return true
        case .visualOnly, .identityConflict: return false
        }
    }

    func ready(at point: CGPoint? = nil, kind: NativePointerIntent.Kind = .click, delivery: NativeClickDelivery? = nil)
        -> Bool
    {
        let readiness = sampleReadiness(at: point, kind: kind, delivery: delivery)
        if let point { diagnoseReadiness(readiness, at: point, phase: "selectedClickPreparation") }
        return readiness.ready
    }

    func followsImageAfterHover(
        _ request: NativePointerIntent, preparedOrRemote: Bool
    ) -> Bool {
        guard let capturedImage, recipientElement == nil, pointerRequirement == .addressedWindow else { return false }
        if request.kind == .drag { return request.addressedDrag == nil }
        // A prepared receiver, a tracked menu or a physical cursor qualifies
        // its specific point. Only the ordinary image has a movable basis.
        guard !preparedOrRemote, !readsSystemCursor, !request.screen, !NativeInputAuthorization.globalInputRequested,
              capturedImage.surface.native?.level != Int(CGWindowLevelForKey(.popUpMenuWindow))
        else { return false }
        return request.kind == .scroll || request.kind == .click && request.button == "left" && request.count == 1
    }

    enum WindowPreparationOutcome: Equatable { case alreadyReady, contextPrepared }

    /// Prepare only the retained window context. An element caller must refresh
    /// its geometry before testing a point after this potentially moving phase.
    /// A context receipt never authorizes pointer delivery on its own.
    func prepareWindowContext(
        atNative point: CGPoint, kind: NativePointerIntent.Kind = .click,
        delivery: NativeClickDelivery? = nil, check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws -> WindowPreparationOutcome {
        try check()
        try target.validate(input: true)
        try validateWindowIdentity()
        let selected = resolvedDelivery(delivery)
        try requireDirected(selected)
        let initial = sampleReadiness(at: point, kind: kind, delivery: selected)
        diagnoseReadiness(initial, at: point, phase: "beforePreparation")
        try check()
        if initial.ready { return .alreadyReady }
        guard backgroundPreparationAvailable(kind: kind) else {
            throw NativePreparationUnavailable(
                description: "the native content receiver needs foreground preparation; no pointer event sent")
        }
        do {
            try await NativeFocusPipeline.prepare(
                target, window: window, nativeWindow: nativeWindow, needsKeyWindow: kind != .scroll,
                onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown, beforeAction: check)
        } catch let error as DriverError where error.code == .inputUnavailable {
            try check()
            try target.validate(input: true)
            throw NativePreparationUnavailable(description: error.description)
        }
        try check()
        return .contextPrepared
    }

    /// QUERY: validate the caller's current point, without another activation,
    /// input event or preparation attempt.
    func requirePointReadiness(
        atNative point: CGPoint, kind: NativePointerIntent.Kind = .click, delivery: NativeClickDelivery? = nil
    ) throws {
        let selected = resolvedDelivery(delivery)
        let prepared = sampleReadiness(at: point, kind: kind, delivery: selected)
        diagnoseReadiness(prepared, at: point, phase: "afterPreparation")
        guard prepared.ready else {
            throw NativePreparationUnavailable(description: "pointer route is not ready; no pointer event sent")
        }
    }

    /// Coordinate input keeps its original point and preparation/query order.
    func prepare(
        atNative point: CGPoint, kind: NativePointerIntent.Kind = .click,
        delivery: NativeClickDelivery? = nil, check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws {
        let selected = resolvedDelivery(delivery)
        let outcome = try await prepareWindowContext(
            atNative: point, kind: kind, delivery: selected, check: check,
            onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown)
        if outcome == .contextPrepared { try requirePointReadiness(atNative: point, kind: kind, delivery: selected) }
    }

    func point(_ pixel: CGPoint) throws -> CGPoint {
        try NativeCapturedPointerPlan(mapping: window).point(pixel)
    }

    func prepareCaptured(
        _ request: NativePointerIntent, check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws {
        try check()
        let current = try resolvingCaptureTranslation()
        try current.validateParameters(request)
        let point = try current.point(request.start!)
        let delivery = current.resolvedDelivery(nil)
        let outcome = try await current.prepareWindowContext(
            atNative: point, kind: request.kind, delivery: delivery,
            check: check, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown)
        if outcome == .contextPrepared {
            let prepared = try current.resolvingCaptureTranslation()
            try prepared.requirePointReadiness(
                atNative: prepared.point(request.start!), kind: request.kind, delivery: delivery)
        }
    }

    func validateParameters(_ request: NativePointerIntent) throws {
        guard let start = request.start else {
            throw DriverError("window image input requires image coordinates", code: .invalidRequest)
        }
        _ = try point(start)
        if let end = request.end { _ = try point(end) }
        if let pages = request.pages {
            let size = ["up", "down"].contains(request.direction!) ? window.frame.height : window.frame.width
            guard pages * size < Double(Int32.max) else {
                throw DriverError("scroll amount exceeds native event range", code: .invalidRequest)
            }
        }
    }

    func checkedCapture(
        _ request: NativePointerIntent, preparedClick: NativePointerRecipient.PreparedClick?,
        check: @escaping @MainActor () throws -> Void, guardOperation: @escaping @MainActor () throws -> Void
    ) throws -> (unit: Self, afterReadiness: @MainActor (Bool) throws -> Void) {
        try check()
        let current = try resolvingCaptureTranslation()
        try current.validateParameters(request)
        // This directed image click has one synchronous scope check for
        // translation and readiness. A prepared receiver needs its own check.
        // Keep the full target boundary before any preparation or event.
        let imagePoint = capturedImage != nil && pointerRequirement == .addressedWindow && preparedClick == nil
        let singleLeft = request.kind == .click && request.button == "left" && request.count == 1
        return (current, { ready in
            if ready, imagePoint, singleLeft { try guardOperation() }
            else { try check() }
        })
    }

    func deliver(
        _ request: NativePointerIntent, check: @escaping @MainActor () throws -> Void,
        checkHeldCapturedDrag: (@MainActor () throws -> Void)? = nil,
        guardOperation: @escaping @MainActor () throws -> Void, onDispatch: () throws -> Void,
        onPosted: () -> Void, onCleanupUnknown: @escaping @MainActor () -> Void, delivery: NativeClickDelivery? = nil,
        onPreparation: @escaping @MainActor (String) -> Void = { _ in },
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void = { _ in },
        clickPreparation: NativeClickWindowPreparation? = nil,
        willPostPointerPreparation: ((String) throws -> Void)? = nil,
        clickRead: NativeChromiumWindowRead.ClickScope? = nil,
        onPairedGestureDelivered: (() -> Void)? = nil
    ) async throws {
        let captured = try checkedCapture(
            request, preparedClick: clickPreparation?.preparedClick, check: check, guardOperation: guardOperation)
        let current = captured.unit
        let sampleGeometry: @MainActor (WindowGeometry.WindowMapping, Bool) throws -> WindowGeometry.WindowMapping = {
            mapping, continuingDrag in
            guard let image = current.capturedImage else { return mapping }
            return try image.screen.validateInputGeometry(mapping, continuingDrag: continuingDrag)
        }
        try await current.deliver(
            request, from: current.point(request.start!), to: request.end.map(current.point),
            viewport: current.window.frame.size, check: check, guardOperation: guardOperation,
            captureGeometry: sampleGeometry, afterCaptureReadiness: captured.afterReadiness,
            checkHeldCapturedDrag: checkHeldCapturedDrag,
            onDispatch: onDispatch, onPosted: onPosted, onCleanupUnknown: onCleanupUnknown, delivery: delivery,
            onPreparation: onPreparation, onNativePreparation: onNativePreparation,
            clickPreparation: clickPreparation, willPostPointerPreparation: willPostPointerPreparation,
            clickRead: clickRead, onPairedGestureDelivered: onPairedGestureDelivered)
    }

    /// Geometry has one owner: an immutable image transform or a freshly
    /// resolved Element. Both use this exact event route and paired cleanup.
    func deliver(
        _ request: NativePointerIntent, from initialStart: CGPoint, to initialEnd: CGPoint?, viewport: CGSize,
        check: @escaping @MainActor () throws -> Void,
        guardOperation: @escaping @MainActor () throws -> Void,
        captureGeometry: (@MainActor (WindowGeometry.WindowMapping, Bool) throws -> WindowGeometry.WindowMapping)? = nil,
        afterCaptureReadiness: (@MainActor (Bool) throws -> Void)? = nil,
        checkHeldCapturedDrag: (@MainActor () throws -> Void)? = nil,
        onDispatch: () throws -> Void, onPosted: () -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void, delivery: NativeClickDelivery? = nil,
        onPreparation: @escaping @MainActor (String) -> Void = { _ in },
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void = { _ in },
        confirmedService: NativePointerRecipient? = nil,
        continueSecondClick: ((CGPoint) throws -> WindowGeometry.WindowMapping?)? = nil,
        refreshReleasedHit: NativePointerEvents.ReleasedHitCheck? = nil,
        bufferedSecondPress: NativeChromiumBufferedPress? = nil,
        clickPreparation: NativeClickWindowPreparation? = nil,
        willPostPointerPreparation: ((String) throws -> Void)? = nil,
        liveWheelGeometry: (() throws -> NativePointerEvents.WheelGeometry)? = nil,
        elementPoint: ElementPoint? = nil,
        checkPositionedDrag: ((_ canRefresh: Bool) throws -> NativeAddressedDrag.Position?)? = nil,
        clickRead: NativeChromiumWindowRead.ClickScope? = nil,
        onPairedGestureDelivered: (() -> Void)? = nil
    ) async throws {
        // Wheel and single Element clicks checked scope when selecting
        // their point, captured clicks when translating their image. Validate
        // the selected target after readiness and before any preparation or post.
        let checkPositionedElement = elementPoint?.refresh
        let selectedElement = request.count == 1 && elementPoint != nil
        if request.kind == .scroll || request.kind == .click && (afterCaptureReadiness != nil || selectedElement) {
            try guardOperation()
        } else { try check() }
        try target.validate(input: true)
        try validateWindowIdentity()
        let selected = resolvedDelivery(delivery)
        try requireDirected(selected)
        let requirement = pointerRequirement
        let preparedClick = clickPreparation?.preparedClick
        let initial = sampleReadiness(at: initialStart, kind: request.kind, delivery: selected, requirement: requirement)
        if let afterCaptureReadiness { try afterCaptureReadiness(initial.ready) }
        else { try check() }
        guard initial.ready else { throw DriverError("pointer route changed before dispatch", code: .inputUnavailable) }
        // The object gesture remains addressed after activation. Actual global
        // input has no window unit, receiver selection or object boundary.
        let source = try Input.source()
        let capturedDrag = capturedImage != nil && request.kind == .drag
        let windowBoundDrag = request.bindsDragToWindow(hasCapture: capturedImage != nil)
        // Preparation or the directed hover may translate the original
        // image before down. Held motion keeps its resolved screen path.
        var gestureWindow = window
        var start = initialStart
        var end = initialEnd
        try BackgroundEvents.requirePointerRoute(window: window)
        guard let process = NativeProcessIdentity.read(window.pid) else {
            throw DriverError("pointer recipient disappeared", code: .staleTarget)
        }
        let guardGridCursor = request.kind == .click && readsSystemCursor
        func checkGridCursor(at point: CGPoint) throws {
            guard guardGridCursor else { return }
            let hit = NativeInputWindowQuery.pointHit(at: point, application: process.pid).element
            let cell = hit.flatMap { NativeVCLGridCell.sample($0, role: AXAccess.read($0, kAXRoleAttribute).value as? String,
                                                              in: application) }
            guard cell?.windowID == window.id else {
                throw DriverError("The physical cursor route lost the original spreadsheet window.", code: .inputUnavailable)
            }
            try NativeVCLGridCell.requireMousePosition(CGEvent(source: nil)?.location, at: point)
        }
        let rechecksCapturedPosition = capturedImage != nil && recipientElement == nil
            && (request.kind == .drag || request.kind == .scroll)
        let capturedWheel = rechecksCapturedPosition && request.kind == .scroll
        let singleLeftClick = request.kind == .click && request.button == "left" && request.count == 1
        let checksCapturedMenuTracking = singleLeftClick
            && capturedImage?.surface.native?.level == Int(CGWindowLevelForKey(.popUpMenuWindow))
        func originalForegroundHit(_ host: WindowGeometry.WindowMapping) throws -> NativeInputWindowHit {
            try check()
            let hit = BackgroundEvents.inputWindowHit(at: start, retained: host, nativeWindow: nativeWindow)
            guard target.isForeground, hit.windowID == host.id else {
                throw DriverError("the original drag point has lost foreground ownership", code: .inputUnavailable)
            }
            return hit
        }
        let resolvesCapturedDrag = capturedDrag && requirement == .addressedWindow
            && rechecksCapturedPosition && confirmedService == nil
        // Another surface can expose the original point after positioning. Only
        // sample an already foreground original window; never acquire it for a drag.
        let sampleForegroundDrag: NativePointerRecipient.ForegroundDragSample?
        if resolvesCapturedDrag {
            sampleForegroundDrag = {
                try check()
                guard target.isForeground else { throw NativePointerRecipient.IncompatibleBackgroundDragEndpoint() }
                let current = try resolvingCaptureTranslation()
                let point = try current.point(request.start!)
                let hit = BackgroundEvents.inputWindowHit(at: point, retained: current.window, nativeWindow: nativeWindow)
                guard target.isForeground, hit.windowID == current.window.id else {
                    throw NativePointerRecipient.IncompatibleBackgroundDragEndpoint()
                }
                gestureWindow = current.window
                start = point
                end = try request.end.map(current.point)
                return (gestureWindow, start, hit)
            }
        } else { sampleForegroundDrag = nil }
        var recipient: NativePointerRecipient
        var foregroundRecoveredDrag = false
        if resolvesCapturedDrag, initial.foreground || sampleForegroundDrag != nil {
            let resolved = try await NativePointerRecipient.resolveCapturedDrag(
                window, nativeWindow: nativeWindow, at: initialStart, foregroundHit: initial.foreground ? initial.hit : nil,
                sampleForeground: sampleForegroundDrag)
            recipient = resolved.recipient
            foregroundRecoveredDrag = resolved.foregroundRecovered
        } else {
            recipient = try confirmedService ?? preparedClick?.serviceRecipient ?? NativePointerRecipient.resolve(
                window, nativeWindow: nativeWindow, element: recipientElement, at: start,
                foregroundHit: initial.foreground ? initial.hit : nil,
                capturedPositionPhase: rechecksCapturedPosition ? .beforePositioning : nil,
                singleLeftClick: singleLeftClick, capturedWheel: capturedWheel)
        }
        var hostEventWindow = gestureWindow
        var eventWindow = try (confirmedService ?? preparedClick?.serviceRecipient)?.validate(host: gestureWindow) ?? recipient.eventWindow
        if !initial.foreground, !recipient.isRemote, eventWindow.id == window.id,
            request.kind == .click || request.kind == .drag {
            NativeWindowTrackingRegion.shared.observe(process, window: window.id)
        }
        var serviceWindowPubliclyListed: Bool?
        var capturedInputPoint: CGPoint?
        var preparedPress: CGPoint?
        var fileAtFirstPress: NativePointerRecipient.FileAtPress?
        let refreshesLocalElement = checkPositionedElement != nil && !recipient.isRemote
        var positionedInput = false
        var positionedElementPoint: CGPoint?
        var entry: CGEvent?
        if requirement != .addressedWindow {
            // Some existing content mechanisms prepare AppKit tracking areas explicitly.
            // A direct image click already has a window and point and needs no hover.
            guard let event = NSEvent.enterExitEvent(
                with: .mouseEntered,
                location: NSPoint(x: start.x - eventWindow.frame.minX, y: eventWindow.frame.maxY - start.y),
                modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: Int(eventWindow.id),
                context: nil, eventNumber: 0, trackingNumber: 0, userData: nil)?.cgEvent
            else { throw DriverError("cannot allocate pointer entry event", code: .inputUnavailable) }
            entry = event
        }
        let followsImage = confirmedService == nil && followsImageAfterHover(
            request, preparedOrRemote: clickPreparation?.hasFixedPressPoint == true
                || recipient.isRemote || eventWindow.id != window.id)
        var positionedImage = WindowCapture.PositionedImage()
        func post(_ event: CGEvent, point planned: CGPoint) {
            let point = positionedElementPoint ?? positionedImage.point(planned)
            AgentPointer.current?.move(
                to: point, window: hostEventWindow,
                pulse: request.kind == .click
                    && [.leftMouseDown, .rightMouseDown, .otherMouseDown].contains(event.type), count: request.count,
                dragging: request.kind == .drag ? (event.type == .leftMouseDown || event.type == .leftMouseDragged) : nil)
            BackgroundEvents.post(event, window: eventWindow, point: point,
                                  presenterPID: hostEventWindow.pid, presenterWindow: hostEventWindow.id,
                                  sourceTime: bufferedSecondPress?.sourceTime(for: event))
        }
        func queryRecipient(continuingDrag: Bool, pressPoint: CGPoint? = nil) throws {
            try target.validate(input: true)
            guard NativeProcessIdentity.read(window.pid) == process else {
                throw DriverError("pointer recipient changed", code: .staleTarget)
            }
            if let captureGeometry {
                if !continuingDrag, followsImage, !foregroundRecoveredDrag, let positioned = capturedInputPoint,
                    let capturedImage
                {
                    let previous = gestureWindow
                    gestureWindow = try positionedImage.confirm(previous, screen: capturedImage.screen)
                    hostEventWindow = gestureWindow
                    // Wheel and drag already resample on every hover. For a local
                    // image click this extra hit is needed only after translation.
                    capturedInputPoint = singleLeftClick && gestureWindow.frame == previous.frame
                        ? nil : positionedImage.point(positioned)
                } else {
                    hostEventWindow = try captureGeometry(gestureWindow, continuingDrag)
                }
            }
            var resolvedCapturePoint: CGPoint?
            if foregroundRecoveredDrag, !continuingDrag {
                recipient = try recipient.recheckCapturedForegroundDrag(
                    hostEventWindow, nativeWindow: nativeWindow, at: start, hit: originalForegroundHit(hostEventWindow))
            } else if let point = capturedInputPoint {
                capturedInputPoint = nil
                let hadFileAtPoint = recipient.fileAtPress != nil
                recipient = try recipient.recheckCapturedPosition(
                    host: hostEventWindow, nativeWindow: nativeWindow, point: point, kind: request.kind,
                    windowHit: {
                        BackgroundEvents.inputWindowHit(at: point, retained: hostEventWindow, nativeWindow: nativeWindow)
                    }, allowForegroundDragRecovery: sampleForegroundDrag != nil, singleLeftClick: singleLeftClick)
                resolvedCapturePoint = point
                if hadFileAtPoint { fileAtFirstPress = recipient.fileAtPress }
            }
            eventWindow = try recipient.validate(host: hostEventWindow, continuingDrag: continuingDrag,
                                                  pressPoint: (capturedWheel ? start : pressPoint).map(positionedImage.point),
                                                  onServiceWindow: { serviceWindowPubliclyListed = $0 })
            if pressPoint != nil, let point = preparedPress, let original = preparedClick {
                if let file = try original.recheck(recipient, host: hostEventWindow, at: point,
                                                   capturedPointJustResolved: resolvedCapturePoint == point) {
                    fileAtFirstPress = file
                }
            }
            if pressPoint != nil, let capturedImage {
                try recipient.requireCapturedPressSurface(declaredWindow: capturedImage.surface.declaredCaptureWindowID)
            }
        }
        func validate(_ point: CGPoint, held: Bool) throws {
            let continuingDrag = windowBoundDrag && held
            var readiness: Readiness?
            var checkedElement: NativeElementPointerUnit.Geometry?
            try ValidateNativePointerEventPass.run(
                kind: request.kind, continuingDrag: continuingDrag,
                guardOperation: guardOperation, checkTarget: {
                    if continuingDrag, let checkHeldCapturedDrag { try checkHeldCapturedDrag() }
                    else if positionedInput, let checkPositionedElement {
                        checkedElement = try checkPositionedElement()
                    } else { try check() }
                },
                queryRecipient: {
                    try queryRecipient(continuingDrag: continuingDrag, pressPoint: singleLeftClick && !held ? point : nil)
                }, queryReadiness: {
                    if requirement == .addressedWindow { return true }  // queryRecipient just revalidated the bound window.
                    let current = contentReadiness(
                        foreground: foregroundWindow(at: point), kind: request.kind,
                        declaredWindow: initial.windowKind, initialFocus: initial.focus, requirement: requirement, at: point)
                    readiness = current
                    return current.ready
                }, checkPhysicalInput: {
                    if !held { try checkGridCursor(at: point) }
                    if let file = fileAtFirstPress {
                        try file.check()
                        fileAtFirstPress = nil
                    }
                    if checksCapturedMenuTracking {
                        try NativeCoordinateMenuPress.requirePointerTracking(
                            at: point, window: hostEventWindow,
                            requiresTrackingPointer: { NativeCoordinateMenuPress.needsTrackingPointer($0, in: application) },
                            physicalPopup: { BackgroundEvents.inputWindow(at: $0) == hostEventWindow.id }, physicalPointer: { CGEvent(source: nil)?.location })
                    }
                }, unavailable: {
                    if let current = readiness, let missing = NativePointerActivityRecovery.missing(
                        window: window.id, kind: request.kind, delivery: selected,
                        requirement: requirement, remote: recipient.isRemote,
                        initialReady: initial.ready, initialFocus: initial.focus,
                        initialForeground: initial.foreground, initialPrepared: initial.backgroundPrepared,
                        currentReady: current.ready, currentForeground: current.foreground,
                        windowKind: current.windowKind, currentFocus: current.focus,
                        currentActive: current.backgroundReportedActive)
                    { return missing }
                    return DriverError("background pointer route changed", code: .inputUnavailable)
                })
            if let checkedElement {
                // Commit the final point and its original local window together.
                // The wheel or both click packets use that same transform.
                positionedElementPoint = checkedElement.point
                hostEventWindow = checkedElement.mapping
                eventWindow = checkedElement.mapping
            }
            // Recovery can suspend after the recipient query. Consume its
            // first-press check only when the entire validation succeeds.
            preparedPress = nil
        }
        func restoreLocalActivity(_ point: CGPoint, _ missing: NativePointerActivityRecovery.Missing) async throws {
            guard missing.window == window.id else { throw missing }
            let checkOriginal: @MainActor () throws -> Void = {
                try guardOperation()
                try queryRecipient(continuingDrag: false)
                try check()
            }
            try checkOriginal()
            diagnose(["kind": "pointer_activity_recovery", "phase": "prepare", "window": window.id,
                      "requestedMouseDownAttempted": false, "replayedPointerEvents": 0,
                      "selectedDelivery": "windowDirected", "reason": "knownLocalActivityLost"])
            var outcome = "failed"
            defer {
                diagnose(["kind": "pointer_activity_recovery", "phase": "completed", "window": window.id,
                          "outcome": outcome, "requestedMouseDownAttempted": false,
                          "replayedPointerEvents": 0,
                          "foregroundPID": NSWorkspace.shared.frontmostApplication?.processIdentifier as Any? ?? NSNull()])
            }
            let active = try await NativeApplicationContextUnit(application: application, commandWindow: window.id).prepare(
                requirement: .activeWhenKnownInactive, check: checkOriginal,
                onPreparation: onPreparation, onCleanupUnknown: { onCleanupUnknown() },
                onNativePreparation: { event in
                    onNativePreparation(.init(
                        kind: event.kind, phase: event.phase,
                        detail: "beforeFirstMouseDown; requestedMouseDownAttempted=false; replayedPointerEvents=0; " + event.detail,
                        window: window.id))
                })
            try checkOriginal()
            // No window selection/raise is permitted here. A local activation
            // must restore this same receiver itself; another document or an
            // absent/unknown key window stops the still-unpressed gesture.
            guard active == .activityObserved, !target.isForeground,
                reportedActive() == true, windowFocus() == .target
            else { throw missing }
            try BackgroundEvents.requirePointerRoute(window: window)
            try SyntheticFocusCoordinator.shared.remember(target, window: window, needsKeyWindow: true)
            try checkOriginal()
            outcome = "localActivityAndOriginalReceiverConfirmed"
        }
        func canRelease() -> Bool {
            if windowBoundDrag, let captureGeometry {
                // The drag may move or close the host while its remote
                // receiver survives. Refresh only the retained destination;
                // ordinary scope/readiness failures must not strand the up.
                let current = try? captureGeometry(gestureWindow, true)
                if let current { hostEventWindow = current }
                eventWindow = recipient.releaseWindow(host: current, lastConfirmed: eventWindow)
            }
            if recipient.isRemote { return recipient.canRelease(publiclyListed: serviceWindowPubliclyListed) }
            let captured = capturedImage?.surface.native
            return NativePointerRecipient.canReleaseLocal(eventWindow, process: process,
                capturedPublicWindow: captured?.process == process ? captured?.mapping.id : nil)
        }
        func validateSecondDown(_ point: CGPoint) throws -> Bool {
            guard let continueSecondClick, !recipient.isRemote, point == start else { return false }
            try guardOperation()
            try queryRecipient(continuingDrag: false)
            guard let child = try continueSecondClick(point) else { return false }
            guard child.id != window.id, child.pid == window.pid, child.frame.contains(point),
                NativeProcessIdentity.read(child.pid) == process
            else { throw DriverError("the cell editor pointer endpoint changed", code: .staleTarget) }
            try BackgroundEvents.requirePointerRoute(window: child)
            try guardOperation()
            // After the first up, the second down and its cleanup can keep
            // this one proved endpoint without a new move or gesture.
            eventWindow = child
            return true
        }
        let secondDown: ((CGPoint) throws -> Bool)?
        if continueSecondClick != nil { secondDown = { try validateSecondDown($0) } }
        else { secondDown = nil }
        let recheckServiceClick = capturedImage != nil && recipientElement == nil && recipient.isRemote
            && request.kind == .click && request.button == "left" && request.count == 1
        let checksAfterHover = rechecksCapturedPosition || followsImage
        let recheckBeforeInput: ((CGPoint, Bool) throws -> Void)?
        if preparedClick != nil || recheckServiceClick || checksAfterHover || refreshesLocalElement {
            recheckBeforeInput = { point, positioned in
                // There is a queue delay even for a press that required no move.
                // A live old endpoint does not prove that it still covers the point.
                if recheckServiceClick { capturedInputPoint = point }
                if preparedClick != nil { preparedPress = point }
                guard positioned else { return }
                if checksAfterHover && !foregroundRecoveredDrag { capturedInputPoint = point }
                positionedInput = refreshesLocalElement
            }
        } else { recheckBeforeInput = nil }
        var waitForCoveredDragArming = false
        // A retained element source and destination also establish an original
        // window and live endpoint checks. Local activity needs that binding,
        // independently of how the caller located the points.
        if windowBoundDrag, requirement == .addressedWindow, !initial.foreground, !recipient.isRemote,
            eventWindow.id == window.id, let end, let foreground = initial.foregroundPID,
            let sourceWindow = dragActivitySourceWindow(at: start, host: hostEventWindow, foreground: foreground),
            let root = coldDragApplication(hostEventWindow, destination: end, foreground: foreground)
        {
            _ = try checkPositionedDrag?(false)
            let checkOriginal: @MainActor () throws -> Void = {
                try guardOperation()
                try queryRecipient(continuingDrag: false)
                try check()
            }
            var activityPosted = false
            var orderBeforeActivity: [NativeWindowOrder.Window]?
            defer {
                if activityPosted, WindowGeometry.inputDiagnosticsEnabled {
                    let passed = orderBeforeActivity.flatMap { order in
                        order.first { $0.id == window.id && $0.pid == window.pid }.flatMap {
                            NativeWindowOrder.foreignWindowsPassed(by: $0, from: order, to: NativeWindowOrder.snapshot())
                        }
                    }
                    diagnose([
                        "kind": "drag_activity_window_order", "window": window.id, "targetPID": window.pid,
                        "forwardChangeRelativeToOtherProcesses": passed.map { $0.isEmpty ? "no" : "yes" } ?? "unknown",
                        "passedWindowIDs": passed?.map(\.id) ?? [],
                        "overlappingPassedWindowIDs": passed?.filter { $0.frame.intersects(window.frame) }.map(\.id) ?? []
                    ])
                }
            }
            let activity: NativeApplicationContextUnit.Outcome
            do {
                activity = try await NativeApplicationContextUnit(
                    application: application, commandWindow: hostEventWindow.id).prepare(
                    requirement: .activeWhenKnownInactive, check: {
                        try checkOriginal()
                        guard activityPosted || (
                            NSWorkspace.shared.frontmostApplication?.processIdentifier == foreground
                                && dragActivitySourceWindow(at: start, host: hostEventWindow, foreground: foreground)
                                    == sourceWindow
                                && BackgroundEvents.windowServerHit(at: end) == .window(eventWindow.id)
                        ) else { throw NativePreparationUnavailable(description: "drag activity lost its endpoint qualification") }
                    }, onPreparation: { detail in
                        activityPosted = true
                        if WindowGeometry.inputDiagnosticsEnabled { orderBeforeActivity = NativeWindowOrder.snapshot() }
                        onPreparation(detail)
                    }, onCleanupUnknown: onCleanupUnknown, onNativePreparation: onNativePreparation)
            } catch is NativePreparationUnavailable { activity = .skipped }
            if activity == .posted {
                let deadline = min(ProcessInfo.processInfo.systemUptime + 0.12, RequestDiagnostics.deadline ?? .infinity)
                while ProcessInfo.processInfo.systemUptime + 0.005 < deadline {
                    try await Task.sleep(for: .milliseconds(5))
                    try checkOriginal()
                    let remaining = deadline - ProcessInfo.processInfo.systemUptime
                    guard remaining > 0 else { break }
                    AXUIElementSetMessagingTimeout(root, Float(min(remaining, 0.025)))
                    if AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == true { break }
                }
            }
            try checkOriginal()
            waitForCoveredDragArming = activityPosted && sourceWindow != hostEventWindow.id
        } else if windowBoundDrag, requirement == .addressedWindow, !initial.foreground,
                  recipient.forwardedWebArea != nil {
            _ = try checkPositionedDrag?(false)
            try await recipient.prepareWebContentDrag(
                host: hostEventWindow,
                activity: NativeApplicationContextUnit(application: application, commandWindow: hostEventWindow.id),
                check: {
                    try queryRecipient(continuingDrag: false)
                    try check()
                }, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
                onNativePreparation: onNativePreparation)
        }
        if capturedDrag, requirement == .addressedWindow, !recipient.isRemote,
            let willPostPointerPreparation, let front = NSWorkspace.shared.frontmostApplication?.processIdentifier,
            NativeChromiumDragFocus.floatingWindow(hostEventWindow, foreground: front)
        {
            try validate(start, held: false)
            if let preparation = try NativeChromiumDragFocus.candidate(
                application: application, host: hostEventWindow, point: start, foreground: front)
            {
                let status: AXError?
                do {
                    status = try NativeInputActivity.$stage.withValue(.preparation) {
                        try AXMessaging.setAttributeValue(preparation.root, kAXFocusedAttribute as CFString, kCFBooleanTrue) {
                            guard NativeChromiumDragFocus.floatingWindow(hostEventWindow, foreground: front) else {
                                throw NativePreparationUnavailable(description: "floating drag preparation lost qualification")
                            }
                            try willPostPointerPreparation("focus original floating Chromium drag view")
                        }
                    }
                } catch is NativePreparationUnavailable { status = nil }
                if let status {
                    diagnose(["kind": "chromium_drag_focus", "window": hostEventWindow.id, "status": status.rawValue])
                }
                if status == .success || status == .cannotComplete {
                    try validate(start, held: false)
                    guard try NativeChromiumDragFocus.remainsOriginal(
                        preparation, application: application, host: hostEventWindow, point: start)
                    else {
                        throw DriverError("the prepared web drag document or its focus changed", code: .inputUnavailable)
                    }
                }
            }
        }
        var pairedDelivery = onPairedGestureDelivered
        if let clickRead {
            pairedDelivery = {
                onPairedGestureDelivered?()
                clickRead.updates.recordPairedClick(
                    request, input: .init(process: process, window: window.id, pairedClick: clickRead.operation),
                    scope: clickRead.scope, recipientPID: eventWindow.pid, recipientWindow: eventWindow.id,
                    remote: recipient.isRemote)
            }
        }
        var trackingExitUnconfirmed = false
        var fileDrag = windowBoundDrag ? NativeFileDrag(recipient, host: hostEventWindow, nativeWindow: nativeWindow) : nil
        func deliverSequence() async throws {
            // Some controls select their press target from the last hover.
            // Position the window-local pointer before delivering the click.
            func events() throws -> NativePointerEvents {
                try NativePointerEvents(
                    request: request, from: start, to: end, viewport: viewport, source: source, windowID: eventWindow.id,
                    capturedDrag: capturedDrag, backgroundButtonPress: !initial.foreground && clickPreparation?.backgroundButtonPress == true
                        && preparedClick == nil && !recipient.isRemote && recipient.forwardedWebArea == nil
                        && eventWindow.id == window.id)
            }
            let sequence = try events()
            let recheck: (() throws -> NativePointerEvents?)?
            if let checkPositionedDrag {
                recheck = {
                    let canRefresh = request.addressedDrag != nil && !recipient.isRemote && eventWindow.id == window.id
                    guard let fresh = try checkPositionedDrag(canRefresh) else { return nil }
                    let current = try NativePointerRecipient.resolve(
                        fresh.window, nativeWindow: nativeWindow, element: recipientElement, at: fresh.start)
                    guard !current.isRemote, current.eventWindow.id == eventWindow.id,
                          current.eventWindow.pid == eventWindow.pid else {
                        throw DriverError("the original drag recipient changed on hover", code: .staleTarget)
                    }
                    recipient = current
                    gestureWindow = fresh.window
                    start = fresh.start
                    end = fresh.end
                    return try events()
                }
            } else { recheck = nil }
            let beginTracking: ((TimeInterval) throws -> NativePointerEvents.TrackingPreparation?)?
            if windowBoundDrag, !foregroundRecoveredDrag, requirement == .addressedWindow, !recipient.isRemote,
                eventWindow.id == window.id, let willPostPointerPreparation
            {
                beginTracking = { deadline in
                    let original = eventWindow
                    guard let tracked = try NativeWindowTrackingRegion.shared.beginDrag(
                        original, process: process, at: start, until: deadline, stillTarget: {
                            try validate(start, held: false)
                            return !recipient.isRemote && eventWindow.id == original.id && eventWindow.frame == original.frame
                        }, record: willPostPointerPreparation)
                    else { return nil }
                    return .init(
                        awaitRegistration: { try await tracked.awaitRegistration(until: deadline) },
                        finish: tracked.finish)
                }
            } else { beginTracking = nil }
            let dragImages: (() -> NativePointerEvents.DragImages?)?
            if windowBoundDrag, requirement == .addressedWindow {
                let owner = window.pid, originalWindow = window.id
                dragImages = {
                    guard !recipient.isRemote, eventWindow.pid == owner, eventWindow.id == originalWindow,
                          let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]]
                    else { return nil }
                    return NativePointerEvents.dragImages(
                        in: rows, owner: owner, window: originalWindow, displayBounds: NativePointerEvents.activeDisplayBounds)
                }
            } else { dragImages = nil }
            try await sequence.deliver(
                entry: entry, check: validate, post: post,
                canRelease: canRelease, skipped: onCleanupUnknown,
                onDispatch: onDispatch, onPosted: onPosted, recoverLocalActivity: restoreLocalActivity,
                refreshReleasedHit: recipient.isRemote ? nil : refreshReleasedHit,
                bufferedSecondPress: recipient.isRemote ? nil : bufferedSecondPress, validateSecondDown: secondDown,
                willPostPointerPreparation: willPostPointerPreparation,
                onNativePreparation: onNativePreparation, liveWheelGeometry: liveWheelGeometry,
                preparePointerContext: clickPreparation?.preparePointerContext, beforeFirstInput: recheckBeforeInput,
                recheckAddressedDrag: recheck, onPairedGestureDelivered: pairedDelivery,
                beginTracking: beginTracking, onUnconfirmedTrackingExit: {
                    trackingExitUnconfirmed = true
                    onCleanupUnknown()
                }, checkFileDrag: { planned, pressing in
                    guard windowBoundDrag else { return }
                    let point = positionedImage.point(planned)
                    if pressing {
                        if fileDrag == nil {
                            fileDrag = NativeFileDrag(recipient, host: hostEventWindow, nativeWindow: nativeWindow)
                        }
                        try fileDrag?.requireSource(recipient, at: point)
                        if let end { try fileDrag?.require(positionedImage.point(end)) }
                        fileDrag?.willPress()
                    } else { try fileDrag?.require(point) }
                }, dragImages: dragImages, waitForCoveredDragArming: waitForCoveredDragArming,
                physicalPointer: { CGEvent(source: nil)?.location },
                physicalMotion: {
                    [CGEventType.mouseMoved, .leftMouseDragged, .rightMouseDragged, .otherMouseDragged].reduce(0) { count, type in
                        count &+ CGEventSource.counterForEventType(.hidSystemState, eventType: type)
                    }
                })
        }
        do {
            try await fileDrag?.prepare(
                application, start: start, end: end, held: false, check: check, onPreparation: onPreparation,
                onCleanupUnknown: onCleanupUnknown)
            if !foregroundRecoveredDrag, let sampleForegroundDrag {
                try await NativePointerRecipient.deliverWithCapturedDragRecovery(
                    nativeWindow: nativeWindow, sampleForeground: sampleForegroundDrag,
                    hasUnsubmittedTrackingExit: { trackingExitUnconfirmed }
                ) { recovered in
                    if let recovered {
                        recipient = recovered
                        positionedImage = .init()
                        foregroundRecoveredDrag = true
                        hostEventWindow = gestureWindow
                        eventWindow = recovered.eventWindow
                    }
                    try await deliverSequence()
                }
            } else {
                try await deliverSequence()
            }
        } catch {
            if let fileDrag, !(await fileDrag.finish()) { onCleanupUnknown() }
            throw error
        }
        if let fileDrag, !(await fileDrag.finish()) { onCleanupUnknown() }
    }
}

/// Event construction and bounded delivery. The chosen route supplies posting
/// and live checks; tests exercise the same sequence without posting OS input.
@MainActor struct NativePointerEvents {
    typealias WheelGeometry = (direction: String, pages: Double, viewport: CGSize)
    typealias ReleasedHitCheck = (_ deadline: TimeInterval, _ firstPressCheckDuration: TimeInterval?) async throws -> Void

    struct Item {
        let event: CGEvent?
        let release: CGEvent?
        let point: CGPoint
        let delayMs: Int
        var positionsPointer = false
    }
    struct TrackingPreparation {
        let awaitRegistration: @MainActor () async throws -> Void
        let finish: @MainActor (CGPoint) -> Bool
    }

    private let usesBoundTracking: Bool
    let items: [Item]
    private let source: CGEventSource
    private let settleUnpaired: Bool
    private let isClick: Bool
    private let singleLeft: Bool
    private let trackingWindow: CGWindowID?
    private let doubleClickInterval: TimeInterval?
    private let preparesWindowTracking: Bool
    private let wheel: WheelGeometry?

    /// A nested preparation and global input each keep their own timing.
    private var directedInput: Bool {
        trackingWindow != nil && NativeInputActivity.stage == .input && !NativeInputAuthorization.globalInputRequested
    }

    func settleDelivery(
        requested: Bool, waitPrecisely: @MainActor (Int) async throws -> Void = {
            try await NativeDirectedInputDelay.wait($0)
        }
    ) async {
        await NativeDirectedInputDelay.settleDelivery(prompt: requested && directedInput, waitPrecisely: waitPrecisely)
    }

    struct DragImages: Equatable {
        let visible: Set<CGWindowID>
        let spanningDisplays: Set<CGWindowID>
    }

    static func activeDisplayBounds() -> CGRect? {
        var count: UInt32 = 0
        guard CGGetActiveDisplayList(0, nil, &count) == .success, count > 0 else { return nil }
        var ids = [CGDirectDisplayID](repeating: kCGNullDirectDisplay, count: Int(count))
        guard CGGetActiveDisplayList(count, &ids, &count) == .success, count <= ids.count else { return nil }
        let bounds = ids.prefix(Int(count)).reduce(CGRect.null) { $0.union(CGDisplayBounds($1)) }
        return bounds.isEmpty || bounds.isInfinite ? nil : bounds
    }

    static func dragImages(
        in rows: [[String: Any]], owner: pid_t, window: CGWindowID, displayBounds: () -> CGRect?
    ) -> DragImages? {
        let level = Int(CGWindowLevelForKey(.draggingWindow))
        var originalVisible = false
        var images = Set<CGWindowID>()
        var frames = [CGWindowID: CGRect]()
        for row in rows {
            guard let pid = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value else { return nil }
            guard pid == owner else { continue }
            guard let id = (row[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
                  let layer = (row[kCGWindowLayer as String] as? NSNumber)?.intValue else { return nil }
            if id == window { originalVisible = true }
            else if layer == level {
                guard let alpha = (row[kCGWindowAlpha as String] as? NSNumber)?.doubleValue else { return nil }
                if alpha > 0 {
                    images.insert(id)
                    if let bounds = row[kCGWindowBounds as String] as? NSDictionary {
                        frames[id] = CGRect(dictionaryRepresentation: bounds as CFDictionary)
                    }
                }
            }
        }
        guard originalVisible else { return nil }
        // AppKit also shows thumbnails at the dragging level. Only the newly
        // visible native surface spanning the active desktop selects the drop path.
        guard !images.isEmpty, frames.count == images.count, let desktop = displayBounds() else {
            return DragImages(visible: images, spanningDisplays: [])
        }
        return DragImages(visible: images, spanningDisplays: Set(frames.compactMap {
            $0.value == desktop ? $0.key : nil
        }))
    }

    private static func wheelEvent(
        direction: String, pages: Double, viewport: CGSize, source: CGEventSource, at point: CGPoint
    ) throws -> CGEvent {
        let vertical = direction == "up" || direction == "down"
        let distance = pages * (vertical ? viewport.height : viewport.width)
        guard distance.isFinite, distance > 0, distance < Double(Int32.max) else {
            throw DriverError("invalid native scroll distance", code: .invalidRequest)
        }
        let delta = Int32(max(1, distance.rounded())) * (direction == "down" || direction == "right" ? -1 : 1)
        guard let event = CGEvent(
            scrollWheelEvent2Source: source, units: .pixel, wheelCount: 2, wheel1: vertical ? delta : 0,
            wheel2: vertical ? 0 : delta, wheel3: 0)
        else { throw DriverError("cannot allocate scroll event", code: .inputUnavailable) }
        event.flags = []
        event.location = point
        return event
    }

    /// The initial window-addressed move for a drag or a positioned key has no press state.
    static func windowPosition(_ point: CGPoint, windowID: CGWindowID) throws -> CGEvent {
        try mouseEvent(.mouseMoved, at: point, source: nil, windowID: windowID, eventNumber: 0,
                       count: 0, button: .left, pressed: false)
    }

    private static func mouseEvent(
        _ type: CGEventType, at point: CGPoint, source: CGEventSource?, windowID: CGWindowID?,
        eventNumber: Int64, count: Int, button: CGMouseButton, pressed: Bool
    ) throws -> CGEvent {
        let encoded: CGEvent?
        if let windowID, let nativeType = NSEvent.EventType(rawValue: UInt(type.rawValue)) {
            encoded = NSEvent.mouseEvent(
                with: nativeType, location: point, modifierFlags: [], timestamp: 0,
                windowNumber: Int(windowID), context: nil, eventNumber: Int(eventNumber),
                clickCount: count, pressure: pressed ? 1 : 0)?.cgEvent
        } else {
            encoded = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: point, mouseButton: button)
        }
        guard let event = encoded else { throw DriverError("cannot allocate pointer event", code: .inputUnavailable) }
        if windowID != nil {
            event.setIntegerValueField(.mouseEventButtonNumber, value: Int64(button.rawValue))
            // Keep the window-routed mouse subtype from the addressed
            // transport. The NSEvent bridge alone leaves this field zero.
            event.setIntegerValueField(.mouseEventSubtype, value: 3)
        }
        event.flags = []
        // Down/up and the initial positioning event carry no relative
        // motion. Do not inherit a previous event source's delta.
        event.setIntegerValueField(.mouseEventDeltaX, value: 0)
        event.setIntegerValueField(.mouseEventDeltaY, value: 0)
        event.setIntegerValueField(.mouseEventClickState, value: Int64(count))
        event.setIntegerValueField(.mouseEventNumber, value: eventNumber)
        event.setDoubleValueField(.mouseEventPressure, value: pressed ? 1 : 0)
        return event
    }

    init(
        request: NativePointerIntent, from: CGPoint, to: CGPoint?, viewport: CGSize, source: CGEventSource,
        windowID: CGWindowID? = nil, positionBeforeGesture: Bool = true, capturedDrag: Bool = false,
        backgroundButtonPress: Bool = false,
        doubleClickInterval: @autoclosure () -> TimeInterval = NSEvent.doubleClickInterval
    ) throws {
        let points = [from] + (to.map { [$0] } ?? [])
        guard points.allSatisfy({ $0.x.isFinite && $0.y.isFinite }), viewport.width.isFinite, viewport.height.isFinite,
            viewport.width > 0, viewport.height > 0
        else { throw DriverError("invalid native pointer geometry", code: .invalidRequest) }
        self.source = source
        settleUnpaired = request.kind == .scroll
        isClick = request.kind == .click
        singleLeft = isClick && request.button == "left" && request.count == 1
        trackingWindow = request.screen ? nil : windowID
        preparesWindowTracking = windowID != nil && (request.kind == .scroll || request.kind == .drag)
        usesBoundTracking = request.bindsDragToWindow(hasCapture: capturedDrag)
        self.doubleClickInterval = isClick && request.count == 2 ? doubleClickInterval() : nil
        wheel = request.kind == .scroll ? (request.direction!, request.pages!, viewport) : nil
        let preparesAddressedDrag = windowID != nil && request.kind == .drag
        let group: Int64
        if windowID != nil, request.button == "left", request.kind == .click || request.kind == .drag {
            // Zero can raise a covered window. A negative event number changes
            // text selection, so use it only for the original local button.
            // Its positioning, down and up must share that number.
            let local = backgroundButtonPress && request.kind == .click && request.count == 1 && request.start == nil
                && NativeInputActivity.stage == .input && !request.screen && !NativeInputAuthorization.globalInputRequested
            group = local ? -1 : 0
        } else {
            // Explicit sequence numbers must fit NSEvent's signed 16-bit field.
            group = Int64.random(in: 1...Int64(Int16.max))
        }
        let button: CGMouseButton = request.button == "right" ? .right : request.button == "middle" ? .center : .left
        let down: CGEventType =
            request.button == "right" ? .rightMouseDown : request.button == "middle" ? .otherMouseDown : .leftMouseDown
        let up: CGEventType =
            request.button == "right" ? .rightMouseUp : request.button == "middle" ? .otherMouseUp : .leftMouseUp
        func mouse(_ type: CGEventType, at point: CGPoint, count: Int = 1) throws -> CGEvent {
            try Self.mouseEvent(type, at: point, source: source, windowID: windowID,
                                eventNumber: preparesAddressedDrag && type == .mouseMoved ? 0 : group,
                                count: count, button: button, pressed: type == down || type == .leftMouseDragged)
        }
        var result = [Item]()
        if positionBeforeGesture || preparesAddressedDrag {
            let position = try mouse(.mouseMoved, at: from, count: preparesAddressedDrag ? 0 : 1)
            result.append(Item(event: position, release: nil, point: from, delayMs: 0,
                positionsPointer: preparesWindowTracking))
        }
        switch request.kind {
        case .click:
            if request.screen {
                // The first HID move can queue an AppKit tracking area's
                // enter. Send one more move at that same point after the
                // queued enter has had time to run, before any button down.
                result.append(.init(event: try mouse(.mouseMoved, at: from), release: nil, point: from, delayMs: 15))
            }
            for count in 1...request.count {
                result.append(
                    .init(
                        event: try mouse(down, at: from, count: count), release: try mouse(up, at: from, count: count),
                        point: from, delayMs: count == 1 ? 15 : 0))
                result.append(.init(event: nil, release: nil, point: from, delayMs: 25))
            }
        case .scroll:
            let event = try Self.wheelEvent(
                direction: request.direction!, pages: request.pages!, viewport: viewport, source: source, at: from)
            result.append(.init(event: event, release: nil, point: from, delayMs: 15))
        case .drag:
            guard let to else { throw DriverError("drag endpoint missing", code: .invalidRequest) }
            // Some content views attach a resize handle on their next frame
            // after a move. Allow two nominal 60 Hz frame intervals before
            // the original press, within the same addressed gesture.
            let beforePressMs = preparesAddressedDrag ? 34 : 15
            result.append(
                .init(event: try mouse(down, at: from), release: try mouse(up, at: from), point: from, delayMs: beforePressMs))
            // Establish tracking at the press location before any displacement.
            // A first moved sample can both initiate native window tracking and
            // be consumed as movement, duplicating that first displacement.
            result.append(.init(event: try mouse(.leftMouseDragged, at: from), release: nil, point: from, delayMs: 12))
            let count = max(8, Int(min(60, ceil(hypot(to.x - from.x, to.y - from.y) / 8))))
            var previous = from
            for step in 1...count {
                let fraction = Double(step) / Double(count)
                let point = CGPoint(x: from.x + (to.x - from.x) * fraction, y: from.y + (to.y - from.y) * fraction)
                // Check before converting to native integer deltas. Real window
                // geometry is much smaller; malformed input must never trap.
                // Quantize cumulative displacement, then take the difference.
                // Rounding each small segment independently accumulates drift
                // in consumers that use deltas (including titlebar dragging).
                let dx = (point.x - from.x).rounded() - (previous.x - from.x).rounded()
                let dy = (point.y - from.y).rounded() - (previous.y - from.y).rounded()
                guard dx.isFinite, dy.isFinite, abs(dx) < Double(Int64.max), abs(dy) < Double(Int64.max) else {
                    throw DriverError("drag delta exceeds native event range", code: .invalidRequest)
                }
                let event = try mouse(.leftMouseDragged, at: point)
                event.setIntegerValueField(.mouseEventDeltaX, value: Int64(dx))
                event.setIntegerValueField(.mouseEventDeltaY, value: Int64(dy))
                result.append(.init(event: event, release: nil, point: point, delayMs: 12))
                previous = point
            }
            result.append(.init(event: nil, release: nil, point: to, delayMs: 12))
        }
        items = result
    }

    func deliver(
        entry: CGEvent? = nil, check: (CGPoint, Bool) throws -> Void, post: @escaping (CGEvent, CGPoint) -> Void,
        canRelease: @escaping () -> Bool, skipped: @escaping () -> Void, onDispatch: () throws -> Void,
        onPosted: () -> Void,
        recoverLocalActivity: ((CGPoint, NativePointerActivityRecovery.Missing) async throws -> Void)? = nil,
        refreshReleasedHit: ReleasedHitCheck? = nil,
        bufferedSecondPress: NativeChromiumBufferedPress? = nil,
        validateSecondDown: ((CGPoint) throws -> Bool)? = nil,
        willPostPointerPreparation: ((String) throws -> Void)? = nil,
        onNativePreparation: (NativePreparationEffect) -> Void = { _ in },
        liveWheelGeometry: (() throws -> WheelGeometry)? = nil,
        preparePointerContext: (() async throws -> Void)? = nil,
        beforeFirstInput: ((CGPoint, Bool) throws -> Void)? = nil,
        recheckAddressedDrag: (() throws -> NativePointerEvents?)? = nil,
        onPairedGestureDelivered: (() -> Void)? = nil,
        beginTracking: ((TimeInterval) throws -> TrackingPreparation?)? = nil,
        onUnconfirmedTrackingExit: (() -> Void)? = nil,
        checkFileDrag: ((_ point: CGPoint, _ pressing: Bool) throws -> Void)? = nil,
        dragImages: (() -> DragImages?)? = nil,
        waitForCoveredDragArming: Bool = false,
        physicalPointer: () -> CGPoint? = { nil },
        physicalMotion: () -> UInt32 = { 0 },
        uptime: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        waitPrecisely: @MainActor (Int) async throws -> Void = { try await NativeDirectedInputDelay.wait($0) },
        sleep customSleep: (@MainActor (Duration) async throws -> Void)? = nil
    ) async throws {
        let sleep: @MainActor (Duration) async throws -> Void = customSleep ?? { try await Task.sleep(for: $0) }
        // Only the requested click's window route journals each tracking
        // event separately. Editor/menu activation still owns its whole gesture.
        let clickTrackingWindow = isClick && willPostPointerPreparation != nil ? trackingWindow : nil
        let preciseClick = singleLeft && willPostPointerPreparation != nil && directedInput
        let clickTransport = isClick && NativeInputActivity.stage == .input ? NativeClickEvidence.pointerTransport : nil
        clickTransport?.expectPointerPackets(items.count(where: { $0.release != nil }) * 2)
        var items = self.items
        var lastPoint = items[0].point
        let tracking: TrackingPreparation?
        if usesBoundTracking, let beginTracking {
            // No optional registration may spend the planned move, press,
            // displacement and release dwell of this same gesture.
            let trajectory = TimeInterval(items.reduce(0) { $0 + $1.delayMs }) / 1_000
            let registrationDeadline = (RequestDiagnostics.deadline ?? .infinity) - trajectory
            tracking = uptime() < registrationDeadline ? try beginTracking(registrationDeadline) : nil
        } else { tracking = nil }
        defer {
            if tracking?.finish(lastPoint) == false { (onUnconfirmedTrackingExit ?? skipped)() }
        }
        try await tracking?.awaitRegistration()
        var releaseMetric: NativeMetrics.Interval?
        var requestedMouseDownAttempted = false
        var positioned = false
        var localActivityRecoveryAttempted = false
        var secondDownDeadline: TimeInterval?
        var firstPressCheckDuration: TimeInterval?
        var finalRequiredEvent: Int?
        if onPairedGestureDelivered == nil { finalRequiredEvent = nil }
        else if isClick { finalRequiredEvent = items.lastIndex { $0.release != nil } }
        else { finalRequiredEvent = items.lastIndex { $0.event?.type == .leftMouseDragged } }
        var finalRequiredEventPosted = false
        let armingIndex = dragImages != nil && trackingWindow != nil
            ? items.firstIndex { $0.event?.type == .leftMouseDragged } : nil
        var existingDragImages: Set<CGWindowID>?
        // Time the existing release eligibility + post/skip path. Its bounded
        // settling interval remains included in the enclosing clickDispatch.
        func endReleaseMetric() {
            releaseMetric?.end()
            releaseMetric = nil
        }
        let pair = PairedInput<CGEvent>(
            source: source,
            post: {
                post($0, lastPoint)
                clickTransport?.recordPointerPacket()
            },
            canRelease: {
                releaseMetric = isClick ? RequestDiagnostics.metrics?.start(.clickRelease) : nil
                return canRelease()
            }, postRelease: {
                defer { endReleaseMetric() }
                post($0, lastPoint)
                clickTransport?.recordPointerPacket()
                // Cleanup can submit the final paired release after cancellation in its wait.
                if finalRequiredEventPosted { onPairedGestureDelivered?() }
            },
            skipped: {
                defer { endReleaseMetric() }
                skipped()
            }, settleUnpaired: settleUnpaired, settle: {
                await settleDelivery(requested: willPostPointerPreparation != nil)
            })
        func validate(_ point: CGPoint, _ held: Bool) throws {
            let metric = isClick ? RequestDiagnostics.metrics?.start(.clickTargetValidation) : nil
            defer { metric?.end() }
            try check(point, held)
        }
        func requireSecondDownTime(_ deadline: TimeInterval) throws {
            guard uptime() <= deadline else {
                throw DriverError("the system double-click interval elapsed after the first click", code: .inputUnavailable)
            }
        }
        func recover(_ missing: NativePointerActivityRecovery.Missing, at point: CGPoint, held: Bool) async throws {
            guard isClick, !held, !requestedMouseDownAttempted, !localActivityRecoveryAttempted,
                let recoverLocalActivity
            else { throw missing }
            // Consume once before awaiting: no requested-down outcome, failed
            // preparation, or later click may reopen this allowance.
            localActivityRecoveryAttempted = true
            try await recoverLocalActivity(point, missing)
        }
        func postPreparation(_ event: CGEvent, at point: CGPoint, step: String) throws {
            // Enter and hover can change the receiver before the requested gesture.
            try NativeInputActivity.$stage.withValue(.preparation) {
                try willPostPointerPreparation?(step)
                if let clickTrackingWindow {
                    onNativePreparation(.init(kind: .viewport, phase: .willSend, detail: step, window: clickTrackingWindow))
                }
                post(event, point)
                if let clickTrackingWindow {
                    onNativePreparation(.init(kind: .viewport, phase: .returned, detail: step, window: clickTrackingWindow))
                }
            }
        }
        try await pair.run {
            var held = false
            var pendingContextPreparation = preparePointerContext
            var initialHover: (event: CGEvent, point: CGPoint, cursor: CGPoint?, motion: UInt32)?
            if let entry {
                do { try validate(lastPoint, false) }
                catch let missing as NativePointerActivityRecovery.Missing {
                    try await recover(missing, at: lastPoint, held: false)
                    try validate(lastPoint, false)
                }
                if preparesWindowTracking || clickTrackingWindow != nil {
                    try postPreparation(entry, at: lastPoint, step: "window-directed tracking entry")
                } else {
                    try onDispatch()
                    post(entry, lastPoint)
                    onPosted()
                }
            }
            var index = 0
            while index < items.count {
                defer { index += 1 }
                var item = items[index]
                if item.delayMs > 0 {
                    // Keep the planned hover and hold intervals. The target is
                    // checked after waking, before its first requested press.
                    let track = held && usesBoundTracking && trackingWindow != nil && item.event?.type == .leftMouseDragged
                    let press = positioned && !held && item.release != nil
                    let release = held && item.event == nil
                    if customSleep == nil, track || preciseClick && (press || release) {
                        try await waitPrecisely(item.delayMs)
                    } else { try await sleep(.milliseconds(item.delayMs)) }
                }
                try Task.checkCancellation()
                // A named drag may move its own source on hover. Keep the
                // submitted hover and its elapsed wait. Only replace the
                // unsent press, tracking, trajectory and paired release.
                if usesBoundTracking, positioned, !requestedMouseDownAttempted,
                    item.release != nil, let current = try recheckAddressedDrag?()
                {
                    guard current.trackingWindow == trackingWindow, current.usesBoundTracking,
                          current.items.firstIndex(where: { $0.release != nil }) == index else {
                        throw DriverError("the original drag window changed", code: .staleTarget)
                    }
                    items = current.items
                    item = items[index]
                    if finalRequiredEvent != nil {
                        finalRequiredEvent = items.lastIndex { $0.event?.type == .leftMouseDragged }
                    }
                }
                // Mouse-up belongs to the original event route, even when the
                // down closed its window. Do not require post-action UI state.
                guard var event = item.event else {
                    try pair.release()
                    held = false
                    continue
                }
                if !requestedMouseDownAttempted, item.release != nil || event.type == .scrollWheel {
                    try beforeFirstInput?(item.point, positioned)
                }
                var continued = false
                if var deadline = secondDownDeadline, let release = item.release {
                    // A slow first release or receiver query can use up the interval.
                    // Start each new query only while a second press is still possible.
                    try requireSecondDownTime(deadline)
                    if let refreshReleasedHit {
                        if let bufferedSecondPress, let doubleClickInterval {
                            let originalDeadline = deadline
                            deadline = try await bufferedSecondPress.validate(
                                down: event, up: release, until: originalDeadline, interval: doubleClickInterval
                            ) {
                                try await refreshReleasedHit(originalDeadline, firstPressCheckDuration)
                            }
                            secondDownDeadline = deadline
                        } else {
                            try await refreshReleasedHit(deadline, firstPressCheckDuration)
                        }
                        try requireSecondDownTime(deadline)
                    }
                    if let validateSecondDown {
                        // A cell can attach an editor in response to the first release.
                        try await Task.sleep(for: .milliseconds(45))
                        try requireSecondDownTime(deadline)
                        continued = try validateSecondDown(item.point)
                        try requireSecondDownTime(deadline)
                    }
                }
                let firstPressCheckStarted = item.release != nil && secondDownDeadline == nil && refreshReleasedHit != nil
                    ? uptime() : nil
                if !continued {
                    do { try validate(item.point, held) }
                    catch let missing as NativePointerActivityRecovery.Missing {
                        try await recover(missing, at: item.point, held: held)
                        try validate(item.point, held)
                    }
                }
                if isClick, trackingWindow != nil, let prepare = pendingContextPreparation,
                    event.type == .mouseMoved || item.release != nil
                {
                    pendingContextPreparation = nil
                    // Activation can resample the physical pointer in the target.
                    // Establish that context before positioning at the requested point.
                    try await NativeInputActivity.$stage.withValue(.preparation) { try await prepare() }
                    if item.release != nil { try beforeFirstInput?(item.point, positioned) }
                    try validate(item.point, held)
                }
                if item.positionsPointer || clickTrackingWindow != nil && event.type == .mouseMoved {
                    if clickTrackingWindow != nil {
                        initialHover = (event, item.point, physicalPointer(), physicalMotion())
                    }
                    try postPreparation(event, at: item.point, step: "window-directed hover")
                    positioned = true
                    continue
                }
                // Encode the verified current wheel distance before marking dispatch.
                if event.type == .scrollWheel, let wheel, let current = try liveWheelGeometry?(), current != wheel
                {
                    event = try Self.wheelEvent(direction: current.direction, pages: current.pages,
                                               viewport: current.viewport, source: source, at: item.point)
                }
                var point = item.point
                var releaseAtDestination = false
                if held, let armingIndex, let dragImages, let trackingWindow, event.type == .leftMouseDragged {
                    if index == armingIndex {
                        existingDragImages = dragImages()?.visible
                    } else if let destination = items.last?.point, let baseline = existingDragImages {
                        var current = dragImages()?.spanningDisplays
                        if waitForCoveredDragArming, index == armingIndex + 1, baseline.isEmpty,
                            current?.isEmpty == true
                        {
                            // The arming packet can start AppKit's session before its drag image is visible.
                            // Keep the first displacement available for the endpoint without sending another packet.
                            let remainingMs = items.dropFirst(index + 1).reduce(0) { $0 + $1.delayMs }
                            if uptime() + Double(remainingMs + 16) / 1_000 < (RequestDiagnostics.deadline ?? .infinity) {
                                try await sleep(.milliseconds(16))
                                try Task.checkCancellation()
                                try validate(item.point, held)
                                current = dragImages()?.spanningDisplays
                            }
                        }
                        if let current, current.count == 1, let image = current.first, !baseline.contains(image) {
                            // After a native handoff the next addressed motion can
                            // itself commit the drop. Let AppKit update the destination
                            // and conclude the session on the same paired release.
                            point = destination
                            releaseAtDestination = true
                            diagnose(["kind": "addressed_drag_session", "window": trackingWindow,
                                      "dragImageWindow": image, "precedingDisplacements": index - armingIndex - 1,
                                      "outcome": "selectedOriginalEndpoint", "endpointPacket": "mouseUp"])
                        }
                    }
                }
                if item.release != nil, !requestedMouseDownAttempted, let hover = initialHover, hover.point == point {
                    let cursorChanged = hover.cursor.flatMap { initial in physicalPointer().map { $0 != initial } } ?? false
                    // An intervening HID move can replace the receiver's hover even when
                    // the physical pointer ends up at its original coordinates.
                    if cursorChanged || physicalMotion() != hover.motion {
                        try postPreparation(hover.event, at: point, step: "refresh window-directed hover")
                        // The refreshed hover can open a sheet or move the hit.
                        // Consume the fresh single press check only once, without
                        // reopening hover or local activity recovery.
                        if event.type == .leftMouseDown, doubleClickInterval == nil {
                            try Task.checkCancellation()
                            try beforeFirstInput?(point, positioned)
                            try validate(point, held)
                        }
                    }
                }
                // Check the actual file destination, including a substituted release point.
                if event.type == .leftMouseDown || event.type == .leftMouseDragged {
                    try checkFileDrag?(point, event.type == .leftMouseDown)
                }
                try onDispatch()
                // Recheck after final receiver and dispatch checks. Only an
                // already-timed, verified Chromium pair can extend delivery.
                if let doubleClickInterval, item.release != nil {
                    if let secondDownDeadline {
                        try requireSecondDownTime(secondDownDeadline)
                    } else {
                        let now = uptime()
                        if let firstPressCheckStarted, !localActivityRecoveryAttempted {
                            firstPressCheckDuration = now - firstPressCheckStarted
                        }
                        secondDownDeadline = now + doubleClickInterval
                    }
                }
                if [.leftMouseDown, .rightMouseDown, .otherMouseDown].contains(event.type) {
                    requestedMouseDownAttempted = true
                }
                // Cleanup releases at the last submitted point if a later dispatch guard throws.
                lastPoint = point
                if releaseAtDestination {
                    finalRequiredEventPosted = true
                    try pair.release()
                    onPosted()
                    break
                }
                if let release = item.release {
                    try pair.press(event, release: release)
                    held = true
                } else {
                    post(event, lastPoint)
                }
                if index == finalRequiredEvent { finalRequiredEventPosted = true }
                onPosted()
            }
        }
    }
}
