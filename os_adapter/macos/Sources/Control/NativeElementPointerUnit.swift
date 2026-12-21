// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

enum NativeClickPointUnavailable: NativeClickMechanismFailure, CustomStringConvertible {
    case frozenPointChanged, competingControl

    var code: FailureCode { .inputUnavailable }
    var description: String {
        switch self {
        case .frozenPointChanged: return "element pointer geometry changed during the sequence"
        case .competingControl: return "no sampled pointer point belongs to this native target or its available window route"
        }
    }

    func recovery(in context: NativeClickRecoveryContext) -> NativeClickRecovery {
        // Only a plain click on the same logical element can seek an independent equivalent.
        guard context.originalElement, context.request.isPlainAddressedClick, !context.request.windowCloseControl,
            !context.prepared, context.offer?.delivery == .windowDirected,
            context.offer?.routeFamily == "macos.windowDirected.v1"
        else { return .refreshCandidate }
        return .refreshWithinScope
    }
}

/// Candidate points within an original scrolling viewport or a content region
/// bounded by a broader scroll host.
enum NativeAnchoredWheelHit {
    typealias Candidate = NativeElementHitSelection.Candidate
    typealias Selection<Hit> = NativeElementHitSelection.Selection<Hit>

    enum RefreshAllowance<Node> {
        case initial, firstAttempt, repeatedHit(Node), finished

        func permits(_ hit: Node, same: (Node, Node) -> Bool) -> Bool {
            switch self {
            case .initial: return true
            case .repeatedHit(let previous): return same(previous, hit)
            case .firstAttempt, .finished: return false
            }
        }

        mutating func begin() {
            if case .initial = self { self = .firstAttempt } else { self = .finished }
        }

        mutating func recordReplacement(of hit: Node, provisionalRole: String?) {
            // The coarse same-document object proved refreshable, but its
            // corrected slider cannot serve as a provisional wheel receiver.
            if case .firstAttempt = self, provisionalRole == kAXSliderRole { self = .repeatedHit(hit) }
        }
    }

    static func candidates(in bounds: CGRect, preferredLeafFrame: CGRect? = nil) -> [Candidate] {
        guard !bounds.isEmpty, !bounds.isInfinite,
            [bounds.minX, bounds.minY, bounds.width, bounds.height].allSatisfy(\.isFinite)
        else { return [] }
        let center = CGPoint(x: bounds.midX, y: bounds.midY)
        // A parent's overlaid scrollbar can get wheel input at a child edge
        // even when the accessibility hit still names that child. Sample the
        // middle of each outer quarter, inside the explicit region.
        let horizontal = bounds.width * 3 / 8
        let vertical = bounds.height * 3 / 8
        let ordinary = [Candidate(point: center, source: .center)] + [
            CGPoint(x: center.x - horizontal, y: center.y), CGPoint(x: center.x + horizontal, y: center.y),
            CGPoint(x: center.x, y: center.y - vertical), CGPoint(x: center.x, y: center.y + vertical),
        ].map { Candidate(point: $0, source: .edge) }
        guard let visibleLeaf = preferredLeafFrame?.intersection(bounds), !visibleLeaf.isEmpty else { return ordinary }
        let point = CGPoint(x: visibleLeaf.midX, y: visibleLeaf.midY)
        guard bounds.contains(point) else { return ordinary }
        return [Candidate(point: point, source: .memberCenter)] + ordinary.filter { $0.point != point }
    }

    /// Locate a candidate beside a known obstruction at a containing viewport's
    /// actual horizontal clip. Geometry proposes a point for a fresh AX query.
    static func clippedOpening(in bounds: CGRect, content: CGRect, blocker: CGRect) -> Candidate? {
        let clipped = bounds.intersection(content)
        let y = bounds.midY
        guard !clipped.isEmpty, y >= clipped.minY, y < clipped.maxY,
            y >= blocker.minY, y < blocker.maxY, clipped.intersects(blocker),
            clipped.minX > bounds.minX || clipped.maxX < bounds.maxX
        else { return nil }
        let openings = WindowGeometry.uncoveredParts(of: clipped, excluding: blocker)
            .filter { y >= $0.minY && y < $0.maxY }
        guard openings.count == 1, let opening = openings.first,
            (opening.minX == clipped.minX && clipped.minX > bounds.minX)
                || (opening.maxX == clipped.maxX && clipped.maxX < bounds.maxX)
        else { return nil }
        return Candidate(point: CGPoint(x: opening.midX, y: y), source: .exposedStrip)
    }

    static func select<Node>(
        _ candidates: [Candidate], expected: Node, allowProvisional: Bool,
        same: (Node, Node) -> Bool, canContinue: (Candidate) throws -> Bool,
        query: (Candidate) throws -> (AXError, Node?), belongs: (Node) throws -> Bool,
        provisionalRole: (Node) -> String? = { _ in nil }
    ) rethrows -> Selection<Node>? {
        var rejected: Selection<Node>?
        for candidate in candidates {
            guard try canContinue(candidate) else { break }
            let (status, hit) = try query(candidate)
            if status == .success, let hit, try belongs(hit) {
                let exact = same(hit, expected)
                // A slider can belong to the region while consuming wheel as
                // value input. Leave it to its own route and keep sampling.
                if exact || (allowProvisional && provisionalRole(hit) != kAXSliderRole) {
                    if !exact, try !canContinue(candidate) { break }
                    // The public resolver may qualify this exact descendant.
                    // Until it does, a provisional observation cannot dispatch.
                    return Selection(candidate: candidate, observation: .init(
                        evidence: .result(status, relation: exact ? .target : .otherControl), hit: hit, foreground: true),
                        basis: exact ? .exactHit : .rejected)
                }
            }
            let evidence = NativeElementHitEvidence.result(status, relation: hit == nil ? nil : .otherControl)
            if rejected == nil {
                rejected = Selection(candidate: candidate, observation: .init(
                    evidence: evidence, hit: nil, foreground: true), basis: .rejected)
            }
        }
        return rejected
    }

    static func refineViewport<Node>(
        _ initial: Selection<Node>, in bounds: CGRect, member: Node, viewport: Node,
        same: (Node, Node) -> Bool, coversViewport: (Node) throws -> Bool,
        canContinue: (Candidate) throws -> Bool, query: (Candidate) throws -> (AXError, Node?),
        belongs: (Node) throws -> Bool, role: (Node) -> String?
    ) rethrows -> Selection<Node> {
        guard initial.basis == .rejected, initial.candidate.source == .center,
              let coarse = initial.observation.hit, try coversViewport(coarse) else { return initial }
        let alternatives = candidates(in: bounds).filter { $0.point != initial.candidate.point }
        guard let refined = try select(
            alternatives, expected: member, allowProvisional: same(member, viewport), same: same,
            canContinue: canContinue, query: query, belongs: belongs, provisionalRole: role),
            refined.observation.hit != nil else { return initial }
        return refined
    }

    static func changedHit<Node>(
        from previous: Node, same: (Node, Node) -> Bool, canContinue: () throws -> Bool,
        read: () throws -> Node?, pause: () throws -> Void
    ) rethrows -> Node? {
        while try canContinue() {
            try pause()
            guard try canContinue() else { break }
            if let reply = try read(), !same(reply, previous), try canContinue() { return reply }
        }
        return nil
    }

    static func preferredLeafHit<Node>(
        _ hit: Node, leaf: Node?, same: (Node, Node) -> Bool, isAncestor: (Node, Node) throws -> Bool,
        refresh: (Node) throws -> Node?
    ) rethrows -> Node {
        guard let leaf, !same(hit, leaf), try isAncestor(hit, leaf) else { return hit }
        return try refresh(hit) ?? hit
    }

    static func belongs<Node>(
        _ hit: Node, to anchor: Node, same: (Node, Node) -> Bool, parent: (Node) throws -> Node?,
        crossesBoundary: (Node) throws -> Bool, canContinue: () throws -> Bool
    ) rethrows -> Bool {
        guard try canContinue() else { return false }
        if same(hit, anchor) { return true }
        guard try !crossesBoundary(hit) else { return false }
        return try NativeElementHitSelection.reachesWindow(
            hit, window: anchor, same: same, parent: parent, isSurface: crossesBoundary, canContinue: canContinue)
    }

    @MainActor static func contains(
        _ node: AXUIElement, anchor: AXUIElement, provider: pid_t, timeout: Float? = nil,
        canContinue: () throws -> Bool
    ) throws -> Bool {
        guard BackgroundEvents.accessibilityProcessID(node) == provider else { return false }
        return try belongs(
            node, to: anchor, same: { CFEqual($0, $1) }, parent: { object in
                try canContinue() ? AXAccess.element(object, kAXParentAttribute) : nil
            }, crossesBoundary: { object in
                guard try canContinue() else { return true }
                if let timeout { AXUIElementSetMessagingTimeout(object, timeout) }
                guard let role = AXAccess.read(object, kAXRoleAttribute).value as? String,
                    ![kAXWindowRole, kAXSheetRole, kAXScrollAreaRole, kAXScrollBarRole,
                      "AXPopover", "AXWebArea"].contains(role), try canContinue()
                else { return true }
                switch AXAccess.read(object, kAXSubroleAttribute) {
                case .value(let value):
                    guard let subrole = value as? String else { return true }
                    return subrole == "AXLandmarkRegion"
                case .unsupported, .unavailable(.noValue): return false
                default: return true
                }
            }, canContinue: canContinue)
    }
}

/// Addressed pointer input on one retained native geometry object. A click
/// uses its control; a scroll uses Python's selected scroll area and hit member.
/// This unit never chooses another target/member or invokes a semantic AX action.
@MainActor struct NativeElementPointerUnit {
    let application: NSRunningApplication
    let window: AXUIElement
    let element: AXUIElement
    var member: AXUIElement? = nil
    var kind: NativePointerIntent.Kind = .click
    var singleLeftClick = false
    var requiresPassiveCellMember = false
    var directChildDragDestination: CGPoint?
    var logicalWindow: AXUIElement? = nil
    var qtComboChoice: NativeQtComboChoice? = nil
    var comboList: NativeComboListChoice? = nil
    /// Only the selected qualified-popup adapter sets this. Ordinary pointers
    /// retain their existing fresh gesture geometry and exposure preparation.
    var frozenGeometry: Geometry? = nil
    var retainedWheelPoint: Geometry? = nil
    // Supplied only by the retained native offer. A fresh point query is still
    // required at preparation and before dispatch.
    var textGroupPoint: NativeTextGroupPoint? = nil
    var interiorCandidate: NativeElementHitSelection.Candidate? = nil
    // This point has already qualified under the selected UIKit offer.
    // It still needs an exact live hit before any button goes down.
    var exposedButtonCandidate: NativeElementHitSelection.Candidate? = nil
    var pointerRequirement: NativePointerReadiness.Requirement = .contentReceiver
    var readsSystemCursor = false
    var requiresForegroundGeometry = false
    private(set) var hitRequirement: HitRequirement = .ordinary
    var scrollAnchorRequired = false
    var scrollPageHost: AXUIElement? = nil
    var scrollOrigin: AXUIElement? = nil

    func requiring(
        _ requirement: NativePointerReadiness.Requirement, foregroundGeometry: Bool = false, exactElementHit: Bool = false
    ) -> Self {
        var unit = self
        unit.pointerRequirement = requirement
        unit.requiresForegroundGeometry = foregroundGeometry
        unit.hitRequirement = exactElementHit ? .exactElement : .ordinary
        return unit
    }

    enum HitRequirement {
        case ordinary, exactElement, revealedToggle

        static func afterReveal(role: String?, plainClick: Bool) -> Self {
            plainClick && (role == kAXRadioButtonRole || role == kAXCheckBoxRole) ? .revealedToggle : .exactElement
        }

        var permitsServiceCellPart: Bool { self != .revealedToggle }

        func accepts(_ basis: NativeElementHitSelection.Basis) -> Bool {
            switch self {
            case .ordinary: return true
            case .exactElement: return basis == .exactHit
            case .revealedToggle: return basis == .exactHit || basis == .ownedControlPart
            }
        }
    }

    func requiringRevealedControlHit(role: String? = nil) -> Self {
        var unit = self
        unit.hitRequirement = .exactElement
        if kind == .click, singleLeftClick, member == nil {
            let role = role ?? (AXAccess.read(element, kAXRoleAttribute).value as? String)
            unit.hitRequirement = .afterReveal(role: role, plainClick: true)
        }
        return unit
    }

    /// Preparation, refreshed geometry and dispatch consume the same selected
    /// requirement. New local window units cannot silently restore the default.
    func pointerUnit(mapping: WindowGeometry.WindowMapping) -> NativePointerUnit {
        NativePointerUnit(
            application: application, window: mapping, nativeWindow: comboList?.scroll ?? window,
            pointerRequirement: requiresForegroundGeometry ? .foregroundWindowPoint : pointerRequirement,
            recipientElement: member ?? element, qualifiedElementScroll: kind == .scroll && member != nil,
            readsSystemCursor: readsSystemCursor)
    }

    func exposurePointerUnit(_ exposure: NativeElementViewport.Exposure) -> NativePointerUnit {
        let mapping = exposure.mapping
        let process = BackgroundEvents.accessibilityProcessID(exposure.region)
        let remote = process.map { $0 != mapping.pid } == true
        return NativePointerUnit(
            application: application, window: mapping, nativeWindow: comboList?.scroll ?? window,
            pointerRequirement: requiresForegroundGeometry ? .foregroundWindowPoint : pointerRequirement,
            recipientElement: remote ? exposure.region : nil)
    }

    static func allowsDispatchBasis(
        _ basis: NativeElementHitSelection.Basis, requirement: NativePointerReadiness.Requirement,
        exactOriginalHit: Bool, hasMember: Bool, kind: NativePointerIntent.Kind = .click,
        hitRequirement: HitRequirement = .ordinary
    ) -> Bool {
        if hitRequirement != .ordinary {
            return !hasMember && hitRequirement.accepts(basis) && (basis != .exactHit || exactOriginalHit)
        }
        if basis == .localChildRegion { return !hasMember && kind == .click && requirement == .addressedWindow }
        if kind == .click, hasMember { return requirement == .contentReceiver && basis == .exactHit }
        guard requirement != .contentReceiver else { return basis != .rejected }
        return !hasMember && (basis == .exactHit && exactOriginalHit || basis == .ownedControlPart
            || kind == .click && requirement == .addressedWindow && basis == .nativeTabGroupCenter)
    }

    struct Geometry {
        let mapping: WindowGeometry.WindowMapping
        let frame: CGRect
        // The window/known scroll-ancestor intersection, not a claim that all
        // pixels are visible. AX hit evidence owns coverage at the chosen point.
        let visible: CGRect
        let candidate: NativeElementHitSelection.Candidate
        var serviceRecipient: NativePointerRecipient? = nil
        var wheelPageSize: CGSize? = nil
        var refreshedWheelHit = false
        var usedDirectChildDragGeometry = false
        var point: CGPoint { candidate.point }

        func same(as other: Geometry) -> Bool {
            mapping.id == other.mapping.id && mapping.pid == other.mapping.pid && mapping.frame == other.mapping.frame
                && frame == other.frame && point == other.point
        }

        /// Keep a still-valid point. If positioning moved this local control,
        /// one fresh exact hit can replace only the unsent point. A second
        /// move or a different window cannot carry that qualification.
        func positionedPoint(
            canRefresh: Bool, verify: (Self) throws -> Self, resample: () throws -> Self?
        ) throws -> Self {
            do { return try verify(self) }
            catch NativeClickPointUnavailable.frozenPointChanged {
                guard canRefresh, serviceRecipient == nil, let next = try resample(), next.serviceRecipient == nil,
                    next.mapping.id == mapping.id, next.mapping.pid == mapping.pid,
                    next.mapping.frame != mapping.frame || next.frame != frame, next.visible.contains(next.point)
                else { throw NativeClickPointUnavailable.frozenPointChanged }
                let confirmed = try verify(next)
                guard confirmed.serviceRecipient == nil, confirmed.same(as: next) else {
                    throw NativeClickPointUnavailable.frozenPointChanged
                }
                return confirmed
            }
        }

        /// A live hit on the element or its proved passive part can retain the
        /// original point through a layout change. Geometry-only fallbacks and
        /// qualified popup proofs remain stricter.
        func permitsFrozenDispatch(
            from original: Geometry, basis: NativeElementHitSelection.Basis, preservesFrame: Bool,
            kind: NativePointerIntent.Kind, exactOriginalHit: Bool, allowWindowTranslation: Bool = false,
            allowLocalWheelWindowResize: Bool = false
        ) -> Bool {
            guard basis != .rejected, mapping.id == original.mapping.id, mapping.pid == original.mapping.pid,
                point == original.point, visible.contains(point)
            else { return false }
            if original.usedDirectChildDragGeometry,
                basis != .directDragChildGeometry && !(basis == .exactHit && exactOriginalHit)
            { return false }
            let exactLiveWheel = kind == .scroll && basis == .exactHit && exactOriginalHit
            if mapping.frame != original.mapping.frame {
                if allowLocalWheelWindowResize, exactLiveWheel, !preservesFrame,
                    mapping.frame.origin == original.mapping.frame.origin
                { return true }
                return allowWindowTranslation && !preservesFrame && kind == .click && basis == .exactHit
                    && exactOriginalHit && mapping.frame.size == original.mapping.frame.size
            }
            let requiresExactGeometry = preservesFrame || (kind != .click && !exactLiveWheel)
            return frame == original.frame || !requiresExactGeometry && (basis == .exactHit || basis == .ownedControlPart)
        }
    }

    @MainActor struct WheelPointHandoff {
        let binding: [String: Any]
        let anchor: String
        let host: String
        let member: String
        let window: AXUIElement
        let hit: AXUIElement
        let geometry: Geometry

        func apply(to unit: NativeElementPointerUnit, binding: [String: Any], actuator: NativeInspectQuery.Actuator?)
            throws -> NativeElementPointerUnit
        {
            guard actuator?.relation == "scrollPointer", actuator?.anchor == anchor, actuator?.region == host,
                actuator?.node == member, NSDictionary(dictionary: self.binding).isEqual(to: binding)
            else { return unit }
            guard CFEqual(unit.window, window), unit.member.map({ CFEqual($0, hit) }) == true else {
                throw DriverError("the retained scrolling receiver changed", code: .staleTarget)
            }
            var result = unit
            result.retainedWheelPoint = geometry
            return result
        }
    }

    struct Observation {
        let geometry: Geometry
        let hit: AXUIElement?
        let basis: NativeElementHitSelection.Basis
        let preparation: NativeElementHitSelection.Preparation
        var coveredUIKitActivation = false
        var recreatedOriginalHit = false
        var dispatchGeometryReady: Bool { basis != .rejected }
    }

    private struct Sample {
        let geometry: Geometry
        let selection: NativeElementHitSelection.Selection<AXUIElement>
        let requiresExactElementHit: Bool
        var coveredUIKitActivation = false
        var recoveredWheelAlternative = false
        var hasOriginalParentPath = false

        func unavailablePointError() -> Error {
            if selection.basis == .rejected, selection.observation.evidence.relation == .otherControl {
                return NativeClickPointUnavailable.competingControl
            }
            return DriverError("no sampled pointer point belongs to this native target or its available window route",
                               code: .inputUnavailable)
        }
        var hit: AXUIElement? { selection.observation.hit }
        var basis: NativeElementHitSelection.Basis {
            requiresExactElementHit && selection.basis != .exactHit ? .rejected : selection.basis
        }
        var accepted: Bool { basis != .rejected }
        var preparation: NativeElementHitSelection.Preparation {
            if requiresExactElementHit && !accepted { return .unavailable }
            return NativeElementHitSelection.preparation(selection)
        }
    }

    private func allowsDispatch(_ sampled: Sample) -> Bool {
        if scrollAnchorRequired { return sampled.basis == .exactHit }
        return Self.allowsDispatchBasis(
            sampled.basis, requirement: pointerRequirement,
            exactOriginalHit: sampled.hit.map { CFEqual($0, element) } == true, hasMember: member != nil, kind: kind,
            hitRequirement: sampled.requiresExactElementHit ? .exactElement : hitRequirement)
    }

    func viewport() throws -> NativeElementViewport {
        try NativeMetrics.measureDiagnostic(.clickViewportSampling) {
            try validatePhysicalWindow()
            let requiresExactHit = kind == .click && AXAccess.enabled(element) == false
            if requiresExactHit {
                let role = AXAccess.read(element, kAXRoleAttribute).value as? String
                guard member == nil, try NativeDisplayField.sample(element, role: role, enabled: false) else {
                    throw DriverError("the selected pointer element is disabled", code: .inputUnavailable)
                }
            }
            if let comboList { return try comboList.viewport(self) }
            let mapping = try NativeWindowUnit(application: application, window: window).mapping()
            return try NativeElementViewport.sample(
                element: element, window: window, mapping: mapping, requiresExactElementHit: requiresExactHit)
        }
    }

    func usableWheelPoint(in bounds: CGRect, frozen: Geometry?, containingContentFrame: () -> CGRect?) throws -> Geometry? {
        guard let point = frozen ?? retainedWheelPoint else { return nil }
        guard point.candidate.source == .exposedStrip else { return point }
        if let content = containingContentFrame(), content.minX > bounds.minX || content.maxX < bounds.maxX,
            bounds.intersection(content).contains(point.point)
        {
            return point
        }
        // Losing the opening before a point is frozen leaves the original receiver available for a fresh hit.
        guard frozen == nil else {
            throw DriverError("the frozen wheel point lost its containing viewport", code: .inputUnavailable)
        }
        return nil
    }

    func wheelCandidates(in bounds: CGRect, frozen: Geometry?, retained: Geometry?, preferredLeafFrame: CGRect?)
        throws -> [NativeElementHitSelection.Candidate]
    {
        if let frozen {
            guard bounds.contains(frozen.point) else {
                throw DriverError("the wheel point is outside its original scrolling region", code: .inputUnavailable)
            }
            return [frozen.candidate]
        }
        if let retained {
            let alternatives = NativeAnchoredWheelHit.candidates(in: bounds).filter { candidate in
                candidate.source == .edge && candidate.point != retained.point
                    && preferredLeafFrame?.contains(candidate.point) == true
            }.sorted { lhs, rhs in
                hypot(lhs.point.x - retained.point.x, lhs.point.y - retained.point.y)
                    < hypot(rhs.point.x - retained.point.x, rhs.point.y - retained.point.y)
            }
            if bounds.contains(retained.point) { return [retained.candidate] + alternatives }
            return alternatives
        }
        return NativeAnchoredWheelHit.candidates(in: bounds, preferredLeafFrame: preferredLeafFrame)
    }

    private func validatePhysicalWindow() throws {
        if let qtComboChoice {
            guard CFEqual(qtComboChoice.popup, window), try qtComboChoice.confirms() else {
                throw DriverError("the original Qt choice no longer belongs to its popup", code: .staleTarget)
            }
            return
        }
        if let logicalWindow, !CFEqual(logicalWindow, window) {
            guard let current = WindowGeometry.owningWindow(element, pid: application.processIdentifier, in: window),
                CFEqual(current, window)
            else { throw DriverError("the original popup element changed its physical window", code: .staleTarget) }
        }
    }

    func hasCurrentParentPath(
        from target: AXUIElement? = nil, to ancestor: AXUIElement? = nil, until deadline: TimeInterval
    ) throws -> Bool {
        try NativeElementHitSelection.reachesWindow(
            target ?? member ?? element, window: ancestor ?? window, same: { CFEqual($0, $1) },
            parent: { AXAccess.element($0, kAXParentAttribute) },
            isSurface: { node in
                guard let role = AXAccess.read(node, kAXRoleAttribute).value as? String else { return true }
                return [kAXWindowRole, kAXSheetRole, "AXPopover"].contains(role)
            },
            canContinue: {
                try RequestDiagnostics.checkCancellation()
                return ProcessInfo.processInfo.systemUptime < deadline
            })
    }

    /// AX can vend a web-process node through its host application. The AX
    /// window binds an addressed action even when the backing process differs.
    func ownsPresentedElement(_ object: AXUIElement, in mapping: WindowGeometry.WindowMapping) -> Bool {
        var presented: pid_t = 0
        return AXUIElementGetPid(object, &presented) == .success && presented == mapping.pid
            && AXAccess.element(object, kAXWindowAttribute).map { CFEqual($0, window) } == true
    }

    func inOriginalWindow(_ object: AXUIElement, pid: pid_t) -> Bool {
        var owner: pid_t = 0
        return AXUIElementGetPid(object, &owner) == .success && owner == pid
            && BackgroundEvents.accessibilityProcessID(object).map { $0 == pid } != false
            && AXAccess.element(object, kAXWindowAttribute).map { CFEqual($0, window) } == true
    }

    /// Member points use the member's own reported bounds. Window title and
    /// catalogue queries cannot improve that geometry.
    func controlFrame(_ object: AXUIElement) -> CGRect? {
        AXAccess.frame(object)
    }

    /// A local control can answer hit testing for its individually focusable regions.
    /// Resolve the region when the hit is its actual parent and no sibling covers the point.
    private func localChildRegion(
        in parent: AXUIElement, at point: CGPoint, frame: CGRect, mapping: WindowGeometry.WindowMapping,
        until deadline: TimeInterval
    ) throws -> Bool {
        func canQuery() throws -> Bool {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }
        guard try canQuery(), !CFEqual(parent, window),
            AXAccess.element(element, kAXParentAttribute).map({ CFEqual($0, parent) }) == true,
            BackgroundEvents.accessibilityProcessID(element) == mapping.pid,
            BackgroundEvents.accessibilityProcessID(parent) == mapping.pid,
            BackgroundEvents.nativeWindowID(element) == mapping.id,
            AXAccess.writable(element, kAXFocusedAttribute).value == true,
            let parentFrame = controlFrame(parent), parentFrame.contains(frame),
            let children = AXAccess.elements(parent, kAXChildrenAttribute, limit: 32),
            children.filter({ CFEqual($0, element) }).count == 1
        else { return false }
        var actions: CFArray?
        guard try canQuery(), AXUIElementCopyActionNames(element, &actions) == .success,
            (actions as? [String])?.contains(kAXPressAction) == true else { return false }
        var siblingFrames = [CGRect]()
        for sibling in children where !CFEqual(sibling, element) {
            guard try canQuery(), let siblingFrame = controlFrame(sibling) else { return false }
            siblingFrames.append(siblingFrame)
        }
        return try canQuery() && NativeElementHitSelection.uniqueChildRegion(at: point, selected: frame, siblings: siblingFrames)
    }

    private func directChildDragLayout(
        _ point: CGPoint, mapping: WindowGeometry.WindowMapping, until deadline: TimeInterval
    ) throws -> (frame: CGRect, siblings: [CGRect])? {
        func canRead() throws -> Bool {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }
        guard kind == .drag, member == nil, logicalWindow == nil,
            qtComboChoice == nil, frozenGeometry == nil,
            mapping.pid == application.processIdentifier, mapping.frame.contains(point),
            try canRead(), inOriginalWindow(element, pid: mapping.pid),
            AXAccess.read(window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            let children = AXAccess.elements(window, kAXChildrenAttribute, limit: 16),
            children.filter({ CFEqual($0, element) }).count == 1
        else { return nil }
        var selectedFrame: CGRect?
        var siblings = [CGRect]()
        for child in children {
            var childPID: pid_t = 0
            guard try canRead(), AXUIElementGetPid(child, &childPID) == .success, childPID == mapping.pid,
                BackgroundEvents.accessibilityProcessID(child).map({ $0 == mapping.pid }) != false,
                AXAccess.element(child, kAXParentAttribute).map({ CFEqual($0, window) }) == true,
                let role = AXAccess.read(child, kAXRoleAttribute).value as? String,
                role == kAXStaticTextRole || role == kAXButtonRole,
                let frame = controlFrame(child)
            else { return nil }
            if CFEqual(child, element) {
                guard role == kAXStaticTextRole else { return nil }
                selectedFrame = frame
            } else {
                siblings.append(frame)
            }
        }
        // Check the inventory again before relying on the geometry. A changing
        // child list is ordinary, but cannot prove this point unique.
        guard let selectedFrame, try canRead(),
            let current = AXAccess.elements(window, kAXChildrenAttribute, limit: 16),
            current.count == children.count, zip(current, children).allSatisfy({ CFEqual($0.0, $0.1) }),
            try canRead()
        else { return nil }
        return (selectedFrame, siblings)
    }

    private func relatedControlHit(
        _ hit: AXUIElement, mapping: WindowGeometry.WindowMapping, frame: CGRect, until deadline: TimeInterval,
        checkingCellMember: Bool = false
    ) throws -> Bool {
        guard member == nil || checkingCellMember, logicalWindow == nil, qtComboChoice == nil, frozenGeometry == nil else { return false }
        func check() throws -> Bool {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }
        return try NativeOwnedElementHit.matches(
            element, hit: hit, frame: frame,
            click: kind == .click ? (singleLeftClick ? .plain : .other) : .none, same: CFEqual,
            role: { try check() ? AXAccess.read($0, kAXRoleAttribute).value as? String : nil },
            parent: { try check() ? AXAccess.element($0, kAXParentAttribute) : nil },
            inWindow: { try check() && inOriginalWindow($0, pid: mapping.pid) },
            passive: { object, part in
                var names: CFArray?
                guard try check(), AXUIElementCopyActionNames(object, &names) == .success,
                    let actions = names as? [String] else { return false }
                // A cell may expose row focus or a writable value without owning the press.
                if part == .directRowCell { return !NativeRowClickReceiver.ownsPress(actions) }
                guard actions.allSatisfy({ [kAXShowMenuAction, "AXScrollToVisible"].contains($0) }) else { return false }
                // The editable presentation may expose writable focus/value on behalf of its proven owner.
                if part == .editorContent { return true }
                return try [kAXFocusedAttribute, kAXValueAttribute, kAXSelectedTextAttribute].allSatisfy { key in
                    guard try check() else { return false }
                    switch AXAccess.writable(object, key) {
                    case .value(false), .unsupported, .unavailable(.noValue): return true
                    default: return false
                    }
                }
            }, hitFrame: { try check() ? controlFrame($0) : nil }, webControlLabel: { control in
                guard ProcessInfo.processInfo.systemUptime < deadline,
                    let label = AXAccess.element(control, kAXTitleUIElementAttribute),
                    let renderer = BackgroundEvents.accessibilityProcessID(control),
                    BackgroundEvents.accessibilityProcessID(label) == renderer,
                    AXAccess.element(label, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
                    BackgroundEvents.hostedWebArea(control, in: mapping, actual: renderer) != nil,
                    ProcessInfo.processInfo.systemUptime < deadline else { return nil }
                return label
            }, editableOwner: { content in
                guard ProcessInfo.processInfo.systemUptime < deadline,
                    let owner = AXAccess.element(content, "AXEditableAncestor"), CFEqual(owner, element),
                    let provider = BackgroundEvents.accessibilityProcessID(element),
                    BackgroundEvents.accessibilityProcessID(content) == provider,
                    AXAccess.element(content, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
                    AXAccess.element(owner, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
                    ProcessInfo.processInfo.systemUptime < deadline else { return nil }
                return owner
            }, requiresToggleLabel: hitRequirement == .revealedToggle)
    }

    private func recreatedChildHit(
        _ hit: AXUIElement, at point: CGPoint, mapping: WindowGeometry.WindowMapping, until deadline: TimeInterval
    ) throws -> Bool {
        guard member == nil, logicalWindow == nil, qtComboChoice == nil, frozenGeometry == nil,
              hitRequirement == .ordinary, BackgroundEvents.accessibilityProcessID(hit) == mapping.pid
        else { return false }
        let limit = min(deadline, RequestDiagnostics.deadline ?? .infinity)
        func frame(_ node: AXUIElement) throws -> CGRect? {
            guard let position = try AXMessaging.read(node, until: limit, { AXAccess.read(node, kAXPositionAttribute).value }),
                  let bounds = try AXMessaging.read(node, until: limit, {
                      AXAccess.rect(position: position, dimensions: AXAccess.read(node, kAXSizeAttribute).value)
                  }), !bounds.isEmpty
            else { return nil }
            return bounds
        }
        return try NativeRecreatedChildHit.matches(
            element, hit: hit, at: point, same: CFEqual,
            control: { node in
                guard let facts = try AXMessaging.read(node, until: limit, {
                    AXIdentity.read(node, keys: [kAXRoleAttribute, kAXTitleAttribute]).value
                }), let role = facts.values[kAXRoleAttribute], let title = facts.values[kAXTitleAttribute],
                      let bounds = try frame(node)
                else { return nil }
                return .init(role: role, title: title, frame: bounds)
            },
            parent: { node in try AXMessaging.read(node, until: limit) { AXAccess.element(node, kAXParentAttribute) } },
            children: { node in
                try AXMessaging.read(node, until: limit) { AXAccess.elements(node, kAXChildrenAttribute, limit: 64) }
            },
            childAtIndex: { node, index in
                try AXMessaging.read(node, until: limit) {
                    var raw: CFArray?
                    guard AXUIElementCopyAttributeValues(node, kAXChildrenAttribute as CFString, index, 1, &raw) == .success,
                          let values = raw as? [AXUIElement], values.count == 1
                    else { return nil }
                    return values.first
                }
            }, frame: frame)
    }

    private func hasUIKitActivationBlocker(
        _ hit: AXUIElement, viewport: NativeElementViewport, until deadline: TimeInterval
    ) throws -> Bool {
        guard let targetPath = viewport.parentPath else { return false }
        func probe<Value>(_ object: AXUIElement, _ query: () -> Value?) throws -> Value? {
            try RequestDiagnostics.checkCancellation()
            let remaining = min(deadline, RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
            guard remaining > 0, AXUIElementSetMessagingTimeout(object, Float(min(0.025, remaining))) == .success
            else { return nil }
            defer { AXMessaging.configure(object) }
            return query()
        }
        let contentRoot = try viewport.contentGroups.reversed().first { group in
            try probe(group) { AXAccess.read(group, kAXSubroleAttribute).value as? String } == "iOSContentGroup"
        }
        guard let contentRoot else { return false }
        let pid = viewport.mapping.pid
        var hitPID: pid_t = 0
        guard AXUIElementGetPid(hit, &hitPID) == .success, hitPID == pid,
            BackgroundEvents.accessibilityProcessID(hit).map({ $0 == pid }) != false,
            try probe(hit, { AXAccess.enabled(hit) }) == true
        else { return false }
        var names: CFArray?
        guard try probe(hit, { AXUIElementCopyActionNames(hit, &names) }) == .success,
            (names as? [String])?.contains(kAXPressAction) == true
        else { return false }
        return try NativeElementHitSelection.sharesIndependentContentBranch(
            hit, targetPath: targetPath, same: CFEqual, parent: { node in
                guard let role = try probe(node, { AXAccess.read(node, kAXRoleAttribute).value as? String }),
                    ![kAXWindowRole, kAXSheetRole, "AXPopover"].contains(role)
                else { return nil }
                return try probe(node) { AXAccess.element(node, kAXParentAttribute) }
            }, isContentRoot: { CFEqual($0, contentRoot) })
    }

    private func sampleAnchoredWheel(_ viewport: NativeElementViewport, frozen: Geometry?) throws -> Sample {
        let mapping = viewport.mapping
        let wheel = viewport.wheel
        guard kind == .scroll, AXAccess.read(element, kAXRoleAttribute).value as? String == kAXGroupRole,
            AXAccess.read(element, kAXSubroleAttribute).value as? String == "AXLandmarkRegion",
            let provider = BackgroundEvents.accessibilityProcessID(element),
            let owner = WindowGeometry.owningWindow(element, pid: mapping.pid, in: window),
            CFEqual(owner, window) || BackgroundEvents.nativeWindowID(owner) == mapping.id
        else { throw DriverError("the original scrolling region is not confirmed", code: .inputUnavailable) }
        let bounds = wheel.hitBounds
        func containingContentFrame() -> CGRect? {
            guard let content = AXAccess.element(element, kAXParentAttribute),
                AXAccess.read(content, kAXRoleAttribute).value as? String == kAXGroupRole,
                let outer = AXAccess.element(content, kAXParentAttribute),
                AXAccess.read(outer, kAXSubroleAttribute).value as? String == "AXLandmarkRegion"
            else { return nil }
            return WindowGeometry.hint(content)?.frame
        }
        let retained = try usableWheelPoint(in: bounds, frozen: frozen, containingContentFrame: containingContentFrame)
        let samplingElement = retained == nil ? scrollOrigin : member
        let candidates = try wheelCandidates(
            in: bounds, frozen: frozen, retained: retained,
            preferredLeafFrame: frozen == nil ? samplingElement.flatMap { WindowGeometry.hint($0)?.frame } : nil)
        let root = AXUIElementCreateApplication(mapping.pid)
        let timeout: Float = 0.025
        AXUIElementSetMessagingTimeout(root, timeout)
        let deadline = ProcessInfo.processInfo.systemUptime + 0.15
        var checked = [(element: AXUIElement, inside: Bool)]()
        var observations = [[String: Any]]()
        func canContinue() throws -> Bool {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }
        let expected = member ?? element
        let provisional = retained == nil && CFEqual(expected, element)
        var refreshedPoint: CGPoint?
        var recoveredAlternative: CGPoint?
        var refresh = NativeAnchoredWheelHit.RefreshAllowance<AXUIElement>.initial
        var obstructedCenter: AXUIElement?
        func read(_ point: CGPoint) throws -> (AXError, AXUIElement?) {
            var hit: AXUIElement?
            let status = AXUIElementCopyElementAtPosition(root, Float(point.x), Float(point.y), &hit)
            try RequestDiagnostics.checkCancellation()
            return (status, status == .success ? hit : nil)
        }
        func inside(_ hit: AXUIElement) throws -> Bool {
            if let previous = checked.first(where: { CFEqual($0.element, hit) }) { return previous.inside }
            let result = try NativeAnchoredWheelHit.contains(
                hit, anchor: element, provider: provider, timeout: timeout, canContinue: canContinue)
            checked.append((hit, result))
            return result
        }
        func documentPath(_ node: AXUIElement) throws -> [AXUIElement]? {
            guard BackgroundEvents.accessibilityProcessID(node) == provider else { return nil }
            var current = node
            var path: [AXUIElement] = []
            for _ in 0..<24 {
                guard try canContinue() else { return nil }
                AXUIElementSetMessagingTimeout(current, timeout)
                guard let role = AXAccess.read(current, kAXRoleAttribute).value as? String else { return nil }
                path.append(current)
                if role == "AXWebArea" { return path }
                guard ![kAXWindowRole, kAXSheetRole, kAXApplicationRole].contains(role),
                    let parent = AXAccess.element(current, kAXParentAttribute), !CFEqual(current, parent)
                else { return nil }
                current = parent
            }
            return nil
        }
        func document(_ node: AXUIElement) throws -> AXUIElement? { try documentPath(node)?.last }
        func waitForChange(from previous: AXUIElement, at point: CGPoint) throws -> AXUIElement? {
            let limit = min(deadline, ProcessInfo.processInfo.systemUptime + 0.045)
            return try NativeAnchoredWheelHit.changedHit(from: previous, same: { CFEqual($0, $1) }, canContinue: {
                try canContinue() && ProcessInfo.processInfo.systemUptime < limit
            }, read: { try read(point).1 }, pause: {
                Thread.sleep(forTimeInterval: 0.004)
            })
        }
        func refreshedFrozenHit(at point: CGPoint, document expectedDocument: AXUIElement) throws -> AXUIElement? {
            // Mark a different point with a same-document hit whose bounds span
            // the frozen point. Require that marker to appear at the frozen point
            // before accepting the next distinct renderer reply there.
            let dx = bounds.width / 20, dy = bounds.height / 20
            let markers = [
                CGPoint(x: point.x, y: bounds.minY - dy), CGPoint(x: bounds.minX - dx, y: point.y),
                CGPoint(x: point.x, y: bounds.maxY + dy), CGPoint(x: bounds.maxX + dx, y: point.y),
            ]
            for markerPoint in markers where mapping.frame.contains(markerPoint) {
                guard try canContinue() else { break }
                guard var marker = try read(markerPoint).1 else { continue }
                let frame = WindowGeometry.hint(marker)?.frame
                if CFEqual(marker, expected) || frame?.contains(point) != true || frame?.contains(markerPoint) != true {
                    if let updated = try waitForChange(from: marker, at: markerPoint) { marker = updated }
                }
                guard !CFEqual(marker, expected), let markerFrame = WindowGeometry.hint(marker)?.frame,
                    markerFrame.contains(markerPoint), markerFrame.contains(point),
                    try document(marker).map({ CFEqual($0, expectedDocument) }) == true,
                    let first = try read(point).1, CFEqual(first, marker)
                else { continue }
                return try waitForChange(from: marker, at: point)
            }
            return nil
        }
        var selected = try NativeAnchoredWheelHit.select(
            candidates, expected: expected, allowProvisional: provisional,
            same: { CFEqual($0, $1) }, canContinue: { _ in try canContinue() }, query: { candidate in
                let (status, initialHit) = try read(candidate.point)
                if provisional, candidate.source == .center, let initialHit, try !inside(initialHit) {
                    obstructedCenter = initialHit
                }
                if WindowGeometry.inputDiagnosticsEnabled {
                    observations.append(["source": candidate.source.rawValue,
                                         "point": [candidate.point.x, candidate.point.y], "axStatus": status.rawValue])
                }
                // Chromium may initially return a cached wrapper at the requested text leaf's center.
                // Let the renderer resolve this point before binding a provisional wheel member.
                let preferredLeaf = provisional && candidate.source == .memberCenter ? scrollOrigin : nil
                let hit = try initialHit.map { result in
                    try NativeAnchoredWheelHit.preferredLeafHit(
                        result, leaf: preferredLeaf, same: CFEqual, isAncestor: { ancestor, leaf in
                            guard try inside(ancestor), !CFEqual(ancestor, element),
                                AXAccess.read(ancestor, kAXRoleAttribute).value as? String == kAXGroupRole,
                                NativeProviderTextValueEvidence.nodeID(
                                    AXAccess.read(ancestor, "ChromeAXNodeId").value as? String) != nil
                            else { return false }
                            return try NativeAnchoredWheelHit.contains(
                                leaf, anchor: ancestor, provider: provider, timeout: timeout, canContinue: canContinue)
                        }, refresh: { try waitForChange(from: $0, at: candidate.point) })
                }
                let needsConfirmation = retained?.refreshedWheelHit == true
                guard let hit, needsConfirmation || refresh.permits(hit, same: { CFEqual($0, $1) }),
                    try (needsConfirmation || !inside(hit)),
                    NativeProviderTextValueEvidence.nodeID(
                        AXAccess.read(element, "ChromeAXNodeId").value as? String) != nil,
                    let anchorDocument = try document(element),
                    try document(hit).map({ CFEqual($0, anchorDocument) }) == true
                else { return (status, needsConfirmation ? nil : hit) }
                let retry: Bool
                if case .repeatedHit = refresh { retry = true } else { retry = false }
                refresh.begin()
                let corrected: AXUIElement?
                if retained != nil {
                    corrected = try refreshedFrozenHit(at: candidate.point, document: anchorDocument)
                } else {
                    corrected = try waitForChange(from: hit, at: candidate.point)
                }
                guard let corrected, try inside(corrected), try canContinue() else { return (status, nil) }
                if provisional, !CFEqual(corrected, expected) {
                    refresh.recordReplacement(
                        of: hit, provisionalRole: AXAccess.read(corrected, kAXRoleAttribute).value as? String)
                }
                refreshedPoint = candidate.point
                if retry { recoveredAlternative = candidate.point }
                return (status, corrected)
            }, belongs: inside, provisionalRole: { AXAccess.read($0, kAXRoleAttribute).value as? String })
        if provisional, selected?.observation.hit == nil, let obstructedCenter,
            let anchorPath = try documentPath(element),
            let anchorDocument = anchorPath.last,
            let blockPath = try documentPath(obstructedCenter),
            let blockDocument = blockPath.last, CFEqual(anchorDocument, blockDocument),
            let shared = blockPath.firstIndex(where: { node in anchorPath.contains { CFEqual(node, $0) } }), shared > 0,
            try canContinue(),
            let contentFrame = containingContentFrame(),
            let blockerFrame = WindowGeometry.hint(blockPath[shared - 1])?.frame,
            blockerFrame.contains(CGPoint(x: bounds.midX, y: bounds.midY)),
            let candidate = NativeAnchoredWheelHit.clippedOpening(in: bounds, content: contentFrame, blocker: blockerFrame),
            let currentHit = try refreshedFrozenHit(at: candidate.point, document: anchorDocument),
            CFEqual(currentHit, expected), try inside(currentHit), try canContinue()
        {
            selected = .init(candidate: candidate, observation: .init(
                evidence: .result(.success, relation: .target), hit: currentHit, foreground: true), basis: .exactHit)
            refreshedPoint = candidate.point
        }
        guard let selected else {
            throw DriverError("the original scrolling region has no usable wheel point", code: .inputUnavailable)
        }
        let hostBounds = scrollPageHost.flatMap { WindowGeometry.hint($0)?.frame?.intersection(mapping.frame) }
        let pageSize = hostBounds.flatMap { $0.isEmpty ? nil : $0.size } ?? wheel.pageSize
        if WindowGeometry.inputDiagnosticsEnabled {
            diagnose([
                "kind": "element_pointer_hit", "window": mapping.id, "frozen": frozen != nil, "scrollAnchor": true,
                "basis": selected.basis.rawValue, "exportedHit": selected.observation.hit != nil,
                "refreshedWheelHit": refreshedPoint == selected.candidate.point,
                "selectedPoint": [selected.candidate.point.x, selected.candidate.point.y], "candidates": observations,
                "wheelPageSize": [pageSize.width, pageSize.height],
                "wheelPageBasis": hostBounds?.isEmpty == false ? "containingViewport" : "measuredAnchor",
            ])
        }
        return Sample(
            geometry: Geometry(mapping: mapping, frame: viewport.frame, visible: bounds, candidate: selected.candidate,
                               wheelPageSize: pageSize, refreshedWheelHit: refreshedPoint == selected.candidate.point),
            selection: selected, requiresExactElementHit: false,
            recoveredWheelAlternative: recoveredAlternative == selected.candidate.point)
    }

    private func sample(
        frozen: Geometry? = nil, in sampledViewport: NativeElementViewport? = nil, releasedCenterHit: AXUIElement? = nil,
        confirmCoveredActivation: Bool = false
    ) throws -> Sample {
        try RequestDiagnostics.checkCancellation()
        let viewport = try sampledViewport ?? self.viewport()
        if let proof = textGroupPoint {
            guard frozen.map({ $0.point == proof.point }) != false, try proof.confirms(self, viewport) else {
                throw DriverError("the original text group no longer owns the click at its retained caption point", code: .inputUnavailable)
            }
            let candidate = NativeElementHitSelection.Candidate(point: proof.point, source: .memberCenter)
            let selected = NativeElementHitSelection.Selection(candidate: candidate, observation: .init(
                evidence: .result(.success, relation: .ownedControlPart), hit: proof.leaf,
                foreground: pointerUnit(mapping: viewport.mapping).foregroundWindow(at: proof.point)),
                basis: .ownedControlPart)
            return Sample(geometry: Geometry(mapping: viewport.mapping, frame: viewport.frame, visible: viewport.clipped,
                                              candidate: candidate), selection: selected, requiresExactElementHit: false)
        }
        if scrollAnchorRequired {
            let retained = frozen ?? retainedWheelPoint
            if let retained, retained.mapping.id != viewport.mapping.id || retained.mapping.pid != viewport.mapping.pid {
                throw DriverError("the original scrolling region changed windows", code: .staleTarget)
            }
            return try sampleAnchoredWheel(viewport, frozen: frozen)
        }
        let mapping = viewport.mapping
        let frame = viewport.frame
        let deadline = ProcessInfo.processInfo.systemUptime + 0.15
        // Wheel hit selection and the page distance use separate geometry.
        let expand = kind == .click
        let wheel = kind == .scroll ? viewport.wheel : nil
        let visible = wheel?.hitBounds ?? viewport.clipped
        guard !visible.isNull, visible.width > 0, visible.height > 0 else {
            throw DriverError(
                "the selected element is outside its window or known scrolling bounds", code: .inputUnavailable)
        }
        let lockedPoint = frozen?.candidate ?? exposedButtonCandidate
        let activation = lockedPoint == nil && expand ? AXAccess.activationPoint(member ?? element) : nil
        let candidates: [NativeElementHitSelection.Candidate]
        if let lockedPoint {
            guard visible.contains(lockedPoint.point) else {
                if let frozen, !visible.isInfinite, confirmsOriginalPointScope(
                    frozen, mapping: mapping, hasParentPath: viewport.parentPath != nil)
                {
                    throw NativeClickPointUnavailable.frozenPointChanged
                }
                throw DriverError("element pointer geometry changed during the sequence", code: .inputUnavailable)
            }
            candidates = [lockedPoint]
        } else {
            let ordinary = NativeElementHitSelection.candidates(
                bounds: visible, activationPoint: activation,
                memberBounds: expand ? member.flatMap(controlFrame) : nil, expand: expand)
            if let interiorCandidate, expand, visible.contains(interiorCandidate.point) {
                candidates = [interiorCandidate] + ordinary
            } else { candidates = ordinary }
        }
        let pointer = pointerUnit(mapping: mapping)
        let root = AXUIElementCreateApplication(application.processIdentifier)
        let chromiumButtonRoot: AXUIElement?
        if expand, exposedButtonCandidate == nil, releasedCenterHit == nil, member == nil, logicalWindow == nil, frozenGeometry == nil,
            qtComboChoice == nil,
            AXAccess.read(element, kAXRoleAttribute).value as? String == kAXButtonRole,
            NativeProviderTextValueEvidence.nodeID(AXAccess.read(element, "ChromeAXNodeId").value as? String) != nil,
            inOriginalWindow(element, pid: mapping.pid)
        {
            let bounded = AXUIElementCreateApplication(mapping.pid)
            AXUIElementSetMessagingTimeout(bounded, 0.012)
            chromiumButtonRoot = bounded
        } else { chromiumButtonRoot = nil }
        var boundedRoot: AXUIElement?
        var observations = [[String: Any]]()
        // Repeated misses on the same competing control are common with
        // clipping. Only reuse a negative result within this geometry sample.
        var lastCompetingControl: AXUIElement?
        var serviceHit: (point: CGPoint, basis: NativeElementHitSelection.Basis, recipient: NativePointerRecipient)?
        var directDragLayout: (frame: CGRect, siblings: [CGRect])?
        var activationHit: AXUIElement?
        var activationConfirmed: Bool?
        func confirmActivationBlocker() throws -> Bool {
            if let activationConfirmed { return activationConfirmed }
            guard let activationHit else { return false }
            let confirmed = try hasUIKitActivationBlocker(activationHit, viewport: viewport, until: deadline)
            activationConfirmed = confirmed
            return confirmed
        }
        let searchSiblingExposure = expand && lockedPoint == nil && frozenGeometry == nil
            && member == nil && logicalWindow == nil && qtComboChoice == nil
        // Only look up native IDs actually returned by AX point queries. Cache
        // misses too, so repeated hits do not add WindowServer work.
        var siblingWindows = [(owner: AXUIElement, result: NativeInputWindowHit.PublicWindow?)]()
        func siblingCover(_ owner: AXUIElement, at point: CGPoint) throws -> NativeInputWindowHit.PublicWindow? {
            try RequestDiagnostics.checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < deadline else { return nil }
            if let cached = siblingWindows.first(where: { CFEqual($0.owner, owner) }) {
                return cached.result.flatMap { $0.frame.contains(point) ? $0 : nil }
            }
            guard siblingWindows.count < NativeElementHitSelection.maximumSiblingCovers else { return nil }
            let result = NativeInputWindowQuery.sibling(owner, mapping: mapping)
            siblingWindows.append((owner, result))
            try RequestDiagnostics.checkCancellation()
            return result.flatMap { $0.frame.contains(point) ? $0 : nil }
        }
        func canQueryPoint(_ candidate: NativeElementHitSelection.Candidate) throws -> Bool {
            try RequestDiagnostics.checkCancellation()
            return frozen != nil || candidate.source == .center || ProcessInfo.processInfo.systemUptime < deadline
        }
        let pointObservation: (NativeElementHitSelection.Candidate) throws -> NativeElementHitSelection.Observation<AXUIElement> =
            { candidate in
                let queryRoot: AXUIElement
                if let timeout = candidate.queryTimeout {
                    if let boundedRoot {
                        queryRoot = boundedRoot
                    } else {
                        let additional = AXUIElementCreateApplication(application.processIdentifier)
                        AXUIElementSetMessagingTimeout(additional, timeout)
                        boundedRoot = additional
                        queryRoot = additional
                    }
                } else {
                    queryRoot = root
                }
                // Apple scopes messaging timeout to this exact AX object, not
                // equal objects. A separate root preserves the original center
                // route without relying on successful timeout restoration.
                var hit: AXUIElement?
                let status: AXError
                var disputed = false
                if let releasedCenterHit, let frozen, frozen.mapping.id == mapping.id, frozen.mapping.pid == mapping.pid,
                    frozen.mapping.frame == mapping.frame, frozen.point == candidate.point
                {
                    // Use the hit witnessed at this exact point for this second down.
                    // Its owner, current viewport and original window are still validated below.
                    hit = releasedCenterHit
                    status = .success
                } else {
                    status = AXUIElementCopyElementAtPosition(
                        queryRoot, Float(candidate.point.x), Float(candidate.point.y), &hit)
                    if status == .success, let initial = hit, let chromiumButtonRoot {
                        hit = try NativeChromiumHitRefresh<AXUIElement>.firstPressHit(
                            initial: initial, retryDisputed: frozen != nil, until: deadline,
                            same: CFEqual, now: { ProcessInfo.processInfo.systemUptime },
                            read: {
                                try RequestDiagnostics.checkCancellation()
                                var current: AXUIElement?
                                let status = AXUIElementCopyElementAtPosition(
                                    chromiumButtonRoot, Float(candidate.point.x), Float(candidate.point.y), &current)
                                return status == .success ? current : nil
                            })
                        disputed = hit == nil
                        if disputed, frozen != nil { throw NativeChromiumPointDisputed() }
                    }
                }
                try RequestDiagnostics.checkCancellation()
                var relation: NativeElementHitEvidence.Relation?
                var coveringSibling: NativeInputWindowHit.PublicWindow?
                let repeatsCompetitor = status == .success && candidate.source != .center && searchSiblingExposure
                    && hit.map { current in lastCompetingControl.map { CFEqual(current, $0) } == true } == true
                if status == .success, let hit {
                    if CFEqual(hit, member ?? element) {
                        relation = .target
                    } else if CFEqual(hit, window) {
                        relation = .windowRoot
                    } else if repeatsCompetitor {
                        relation = .otherControl
                    } else if let owner = WindowGeometry.owningWindow(
                        hit, pid: application.processIdentifier, in: window)
                    {
                        relation = CFEqual(owner, window) ? .otherControl : .otherWindow
                        if relation == .otherWindow, let comboList,
                            try comboList.coversOnlyChoice(
                                candidate.point, frame: frame, sibling: owner, mapping: mapping, until: deadline)
                        {
                            relation = .localChildRegion
                        } else if relation == .otherWindow, searchSiblingExposure {
                            coveringSibling = try siblingCover(owner, at: candidate.point)
                        }
                    } else {
                        relation = .unknownOwner
                    }
                } else {
                    relation = disputed ? .unknownOwner : nil
                }
                if expand, !repeatsCompetitor, relation == .otherControl, let hit {
                    if try relatedControlHit(hit, mapping: mapping, frame: frame, until: deadline) {
                        relation = .ownedControlPart
                    } else if candidate.source == .center,
                        try recreatedChildHit(hit, at: candidate.point, mapping: mapping, until: deadline)
                    {
                        relation = .recreatedOriginal
                    }
                }
                if expand, singleLeftClick, member == nil, candidate.source == .center,
                    relation == .otherControl, let hit,
                    try NativeChromiumTabGroupHit.sample(target: element, hit: hit, path: viewport.parentPath,
                                                         originalFrame: frame, at: candidate.point, until: deadline)
                {
                    relation = .tabDragContextOverHeader
                }
                var systemStatus: AXError?, systemWindow = false, coarseForeground = false, differentSystemHit = false
                var systemRelation: String?, systemHitPID: pid_t?
                var competingLocalHit = false
                // A provider can stop at the original window or a direct
                // layout parent. A sibling never qualifies for this query.
                let coarseLocalClick = singleLeftClick && member == nil && logicalWindow == nil && qtComboChoice == nil
                    && candidate.source == .center && (relation == .windowRoot || relation == .otherControl)
                    && hit.map { current in viewport.parentPath?.dropFirst().contains { CFEqual($0, current) } == true } == true
                    && BackgroundEvents.accessibilityProcessID(element).map { $0 == mapping.pid } != false
                if expand, status == .success, let current = hit,
                    try canQuerySystemHit(
                        current, relation: relation, candidate: candidate, pointer: pointer,
                        coarseLocalClick: coarseLocalClick, until: deadline)
                {
                    let system = AXUIElementCreateSystemWide()
                    // Setting timeout on a system-wide object changes this
                    // process's GLOBAL AX timeout. Keep the existing policy;
                    // the original request deadline is checked around the read.
                    try RequestDiagnostics.checkCancellation()
                    var systemHit: AXUIElement?
                    let queried = AXUIElementCopyElementAtPosition(
                        system, Float(candidate.point.x), Float(candidate.point.y), &systemHit)
                    systemStatus = queried
                    systemRelation = NativeElementHitEvidence.result(queried, relation: nil).relation.rawValue
                    try RequestDiagnostics.checkCancellation()
                    if queried == .success, let systemHit {
                        if CFEqual(systemHit, member ?? element) {
                            systemRelation = "target"
                            hit = systemHit
                            relation = .target
                        } else if coarseLocalClick, !CFEqual(systemHit, current),
                            inOriginalWindow(systemHit, pid: mapping.pid),
                            try relatedControlHit(systemHit, mapping: mapping, frame: frame, until: deadline)
                        {
                            systemRelation = "ownedControlPart"
                            hit = systemHit
                            relation = .ownedControlPart
                        } else if member == nil, CFEqual(systemHit, current) {
                            systemWindow = CFEqual(systemHit, window)
                            systemRelation = systemWindow ? "originalWindow" : "originalButtonParent"
                            // Even two matching ancestor hits cannot distinguish an
                            // unpublished mouse receiver in the same local window.
                            // Keep probing for the leaf or its owned part.
                            if !coarseLocalClick {
                                coarseForeground = pointer.foregroundWindow(at: candidate.point)
                                relation = .coarseAncestorWindow
                            }
                        } else {
                            differentSystemHit = true
                            if coarseLocalClick, BackgroundEvents.accessibilityProcessID(systemHit) == mapping.pid {
                                competingLocalHit = BackgroundEvents.nativeWindowID(systemHit) == mapping.id
                                    || inOriginalWindow(systemHit, pid: mapping.pid)
                            }
                            systemRelation = "differentElement"
                            if WindowGeometry.inputDiagnosticsEnabled {
                                var pid: pid_t = 0
                                if AXUIElementGetPid(systemHit, &pid) == .success {
                                    systemHitPID = pid
                                    if pid != application.processIdentifier { systemRelation = "otherApplication" }
                                }
                            }
                        }
                    }
                    // Other results do not refine the original app-scoped hit.
                    // A distinct returned element remains a conflict for the
                    // retained service route below.
                }
                if expand, coarseLocalClick, !viewport.requiresExactElementHit, !competingLocalHit,
                    relation == .otherControl, let hit,
                    try localChildRegion(in: hit, at: candidate.point, frame: frame, mapping: mapping, until: deadline)
                {
                    relation = .localChildRegion
                }
                if expand, candidate.permitsGeometryFallback, let ancestor = hit,
                    NativeElementHitEvidence.permitsServiceAncestorProbe(
                        relation, systemStatus: systemStatus, differentSystemHit: differentSystemHit),
                    let process = BackgroundEvents.accessibilityProcessID(member ?? element), process != mapping.pid,
                    // The system read at the original root already required
                    // this strict parent path. A slow optional read must not
                    // exhaust a second path check. The endpoint proof below
                    // still rechecks live ownership and the exact host.
                    try (systemStatus != nil && CFEqual(ancestor, window) || hasCurrentParentPath(to: ancestor, until: deadline)),
                    let service = try NativePointerRecipient.coarseServiceHit(
                        ancestor, target: member ?? element, nativeWindow: window, host: mapping, point: candidate.point,
                        foreground: coarseForeground || pointer.foregroundWindow(at: candidate.point),
                        singleLeftClick: singleLeftClick, until: deadline)
                {
                    switch service {
                    case .foregroundGeometry(let recipient):
                        relation = .serviceAncestor
                        serviceHit = (candidate.point, .serviceAncestorGeometry, recipient)
                    case .exact(let recipient):
                        hit = member ?? element
                        relation = .target
                        serviceHit = (candidate.point, .exactHit, recipient)
                    case .passiveCell(let recipient, let cell) where hitRequirement.permitsServiceCellPart:
                        hit = cell
                        relation = .ownedControlPart
                        serviceHit = (candidate.point, .ownedControlPart, recipient)
                    case .passiveCell: break
                    case .otherControl(let control):
                        hit = control
                        relation = .otherControl
                    }
                }
                let evidence = NativeElementHitEvidence.result(status, relation: relation)
                var directDragChild = false
                if directChildDragDestination != nil, evidence.relation == .windowRoot,
                    candidate.source == .center || candidate.source == .exposedStrip
                {
                    directDragLayout = try directChildDragLayout(candidate.point, mapping: mapping, until: deadline)
                    if let layout = directDragLayout {
                        directDragChild = NativeElementHitSelection.uniqueChildRegion(
                            at: candidate.point, selected: layout.frame, siblings: layout.siblings)
                    }
                }
                let originalWindowGeometry = try expand && candidate.permitsGeometryFallback
                    && evidence.relation == .unsupported
                    && pointer.foregroundWindow(at: candidate.point)
                    && hasCurrentParentPath(until: deadline)
                if WindowGeometry.inputDiagnosticsEnabled {
                    var observation: [String: Any] = [
                        "source": candidate.source.rawValue, "point": [candidate.point.x, candidate.point.y],
                        "axStatus": status.rawValue, "relation": evidence.relation.rawValue,
                        "originalWindowGeometry": originalWindowGeometry,
                        "elementFrame": [frame.minX, frame.minY, frame.width, frame.height],
                        "windowFrame": [mapping.frame.minX, mapping.frame.minY, mapping.frame.width, mapping.frame.height]
                    ]
                    if let systemStatus {
                        observation["systemWideStatus"] = systemStatus.rawValue
                        observation["systemWideOriginalWindow"] = systemWindow
                        observation["systemWideRelation"] = systemRelation
                        if let systemHitPID { observation["systemWideHitPID"] = systemHitPID }
                    }
                    if let coveringSibling { observation["coveringSiblingWindow"] = coveringSibling.id }
                    observations.append(observation)
                }
                // The coarse ancestor case above and existing background
                // geometry fallback use physical-window evidence. Exact hits
                // and ordinary rejected points add no such query here; every
                // delivery route still checks its final window later.
                let foreground =
                    evidence.relation == .coarseAncestorWindow
                    ? coarseForeground
                    : candidate.permitsGeometryFallback && evidence.permitsBackgroundGeometry
                        ? pointer.foregroundWindow(at: candidate.point) : true
                if confirmCoveredActivation, candidate.point == activation, evidence.relation == .otherControl {
                    activationHit = hit
                }
                if searchSiblingExposure, evidence.relation == .otherControl { lastCompetingControl = hit }
                return .init(
                    evidence: evidence, hit: status == .success ? hit : nil, foreground: foreground,
                    originalWindowGeometry: originalWindowGeometry, uniqueDirectDragChild: directDragChild,
                    confirmedSiblingFrame: coveringSibling?.frame)
            }
        var selected = try NativeElementHitSelection.select(
            candidates, canContinue: canQueryPoint,
            siblingSearchBounds: searchSiblingExposure ? visible : nil,
            interiorSearchBounds: searchSiblingExposure ? visible : nil,
            competingFrame: { hit in
                try RequestDiagnostics.checkCancellation()
                let remaining = min(deadline, RequestDiagnostics.deadline ?? .infinity)
                    - ProcessInfo.processInfo.systemUptime
                guard remaining > 0,
                    AXUIElementSetMessagingTimeout(hit, Float(min(remaining / 2, 0.025))) == .success
                else { return nil }
                return controlFrame(hit)
            },
            searchPastOwnedPart: confirmActivationBlocker, query: pointObservation)
        if kind == .scroll, lockedPoint == nil, let member, let initial = selected, initial.basis == .rejected,
           let path = viewport.parentPath,
           AXAccess.read(element, kAXRoleAttribute).value as? String == kAXScrollAreaRole,
           let provider = BackgroundEvents.accessibilityProcessID(element) {
            // A host view covering the viewport does not identify the wheel receiver.
            // A new point must hit that viewport or an independently qualified member.
            selected = try NativeAnchoredWheelHit.refineViewport(
                initial, in: visible, member: member, viewport: element, same: CFEqual,
                coversViewport: { hit in path.contains { CFEqual($0, hit) } },
                canContinue: canQueryPoint, query: { candidate in
                    let observation = try pointObservation(candidate)
                    let originalWindowHit = [.target, .otherControl].contains(observation.evidence.relation)
                    return (observation.evidence.status, originalWindowHit ? observation.hit : nil)
                }, belongs: { hit in
                    try NativeAnchoredWheelHit.contains(hit, anchor: element, provider: provider, timeout: 0.025) {
                        try RequestDiagnostics.checkCancellation()
                        return ProcessInfo.processInfo.systemUptime < deadline
                    }
                }, role: { AXAccess.read($0, kAXRoleAttribute).value as? String })
        }
        if frozen == nil, lockedPoint == nil, let destination = directChildDragDestination,
            let rejected = selected, rejected.basis == .rejected,
            rejected.candidate.source == .center, let layout = directDragLayout,
            let candidate = NativeElementHitSelection.exposedDirectDragChild(
                avoiding: layout.siblings, in: visible.intersection(layout.frame),
                coveredCenter: rejected.candidate.point, toward: destination),
            let alternate = try NativeElementHitSelection.select(
                [candidate], canContinue: canQueryPoint, query: pointObservation),
            alternate.basis == .directDragChildGeometry || alternate.basis == .exactHit
        {
            selected = alternate
        }
        if kind == .drag, member == nil, logicalWindow == nil, let initial = selected, initial.basis == .rejected {
            // Keep the ordinary root's messaging timeout intact for the final
            // point observation and any other delivery check.
            let probe = AXUIElementCreateApplication(mapping.pid)
            let until = min(deadline, RequestDiagnostics.deadline ?? .infinity)
            selected = try NativeChromiumHitRefresh<AXUIElement>.refreshRejectedDrag(
                initial, target: element, until: until,
                same: CFEqual, now: { ProcessInfo.processInfo.systemUptime },
                qualifies: {
                    let id = try AXMessaging.read(element, until: until) {
                        AXAccess.read(element, "ChromeAXNodeId").value as? String
                    }
                    return NativeProviderTextValueEvidence.nodeID(id) != nil && inOriginalWindow(element, pid: mapping.pid)
                }, read: { point in
                    try AXMessaging.read(probe, until: min(until, ProcessInfo.processInfo.systemUptime + 0.012)) {
                        var hit: AXUIElement?
                        let status = AXUIElementCopyElementAtPosition(probe, Float(point.x), Float(point.y), &hit)
                        return status == .success ? hit : nil
                    }
                }, confirm: pointObservation)
        }
        guard let selected else {
            throw DriverError("the selected element has no usable pointer point", code: .inputUnavailable)
        }
        if requiresPassiveCellMember {
            // Apply the same ownership proof while inspecting and when rechecking
            // the frozen point. A formerly passive member can become an editor.
            guard singleLeftClick, selected.basis == .exactHit, let member, let hit = selected.observation.hit,
                CFEqual(member, hit), AXAccess.read(element, kAXRoleAttribute).value as? String == kAXCellRole,
                try relatedControlHit(hit, mapping: mapping, frame: frame, until: deadline, checkingCellMember: true)
            else { throw DriverError("the live hit is not passive content of the original cell", code: .inputUnavailable) }
        }
        let coveredUIKitActivation = try selected.basis == .exactHit && selected.candidate.point != activation
            && confirmActivationBlocker()
        if WindowGeometry.inputDiagnosticsEnabled {
            diagnose([
                "kind": "element_pointer_hit", "window": mapping.id, "frozen": frozen != nil,
                "basis": selected.basis.rawValue,
                "selectedPoint": [selected.candidate.point.x, selected.candidate.point.y], "candidates": observations,
                "coveredUIKitActivation": coveredUIKitActivation
            ])
        }
        try RequestDiagnostics.checkCancellation()
        return Sample(
            geometry: Geometry(
                mapping: mapping, frame: frame, visible: visible, candidate: selected.candidate,
                serviceRecipient: serviceHit.flatMap {
                    $0.point == selected.candidate.point && $0.basis == selected.basis ? $0.recipient : nil
                },
                wheelPageSize: wheel?.pageSize, usedDirectChildDragGeometry: selected.basis == .directDragChildGeometry),
            selection: selected, requiresExactElementHit: viewport.requiresExactElementHit,
            coveredUIKitActivation: coveredUIKitActivation, hasOriginalParentPath: viewport.parentPath != nil)
    }

    private func canQuerySystemHit(
        _ hit: AXUIElement, relation: NativeElementHitEvidence.Relation?, candidate: NativeElementHitSelection.Candidate,
        pointer: NativePointerUnit, coarseLocalClick: Bool, until deadline: TimeInterval
    ) throws -> Bool {
        if coarseLocalClick { return true } // A system query may independently identify the retained leaf.
        if let member {
            guard candidate.source == .memberCenter,
                relation == .windowRoot || relation == .otherControl,
                inOriginalWindow(member, pid: pointer.window.pid)
            else { return false }
            if CFEqual(hit, window) { return try hasCurrentParentPath(until: deadline) }
            return try inOriginalWindow(hit, pid: pointer.window.pid)
                && hasCurrentParentPath(to: hit, until: deadline)
                && (CFEqual(hit, element) || hasCurrentParentPath(from: hit, to: element, until: deadline))
        }
        guard candidate.source == .center else { return false }
        if relation != .windowRoot {
            guard relation == .otherControl,
                AXAccess.read(element, kAXRoleAttribute).value as? String == kAXButtonRole,
                AXAccess.read(hit, kAXRoleAttribute).value as? String == kAXGroupRole,
                AXAccess.element(element, kAXParentAttribute).map({ CFEqual($0, hit) }) == true,
                inOriginalWindow(element, pid: pointer.window.pid), inOriginalWindow(hit, pid: pointer.window.pid)
            else { return false }
        }
        return try hasCurrentParentPath(until: deadline) && pointer.foregroundWindow(at: candidate.point)
    }

    func geometry(prepared: Geometry? = nil) throws -> Geometry {
        if let prepared { return prepared }
        return try geometryWithHit().geometry
    }

    func geometryWithHit(in viewport: NativeElementViewport? = nil) throws -> (geometry: Geometry, hit: AXUIElement?) {
        let sampled = try sample(frozen: frozenGeometry, in: viewport)
        // A distinct member is selected by the Python semantic resolver and
        // guarded by its native fact dependencies. Extra points inside a
        // viewport still need to hit the selected receiver.
        guard allowsDispatch(sampled) else {
            throw sampled.unavailablePointError()
        }
        return (sampled.geometry, sampled.hit)
    }

    /// Fresh exact-point evidence for the qualified popup boundary. This uses
    /// the same element hit and independent physical-window readers as delivery.
    func popupPhysicalSample(_ frozen: Geometry) throws -> NativePopupPointerSample<AXUIElement> {
        let sampled = try sample(frozen: frozen)
        let pointer = pointerUnit(mapping: sampled.geometry.mapping)
        let physical = pointer.physicalClickSample(at: frozen.point)
        return .init(
            geometry: sampled.geometry, hit: sampled.selection.basis == .exactHit ? sampled.hit : nil,
            physicalHit: physical.hit ?? .init(windowServer: .unavailable, accessibility: nil),
            foreground: physical.foreground && physical.ready)
    }

    /// Query projection keeps a mismatching native hit visible so the public
    /// resolver can prove an existing control-part relationship. It grants no
    /// permission to dispatch to that hit or to the owner's rectangle.
    /// Reuse a viewport only within the same synchronous query on this unit.
    func observedGeometry(in viewport: NativeElementViewport? = nil, confirmCoveredActivation: Bool = false)
        throws -> Observation
    {
        let value = try sample(in: viewport, confirmCoveredActivation: confirmCoveredActivation)
        return Observation(
            geometry: value.geometry, hit: value.hit, basis: value.basis, preparation: value.preparation,
            coveredUIKitActivation: value.coveredUIKitActivation,
            recreatedOriginalHit: value.selection.observation.evidence.relation == .recreatedOriginal)
    }

    /// The original window may first need to be uncovered. This query never
    /// accepts another control in that window, and dispatch still uses geometry().
    func preparationGeometry(in viewport: NativeElementViewport) throws -> Geometry {
        let sampled = try sample(in: viewport)
        guard sampled.preparation != .unavailable, hitRequirement.accepts(sampled.basis) else {
            throw sampled.unavailablePointError()
        }
        return sampled.geometry
    }

    func backgroundPreparationAvailable() throws -> Bool {
        let sampled = try sample()
        guard sampled.preparation != .foreground else { return false }
        let pointer = pointerUnit(mapping: sampled.geometry.mapping)
        return pointer.backgroundPreparationAvailable(kind: kind)
    }

    func conditions() throws -> (
        readiness: NativeReadiness, foreground: Bool, geometry: Bool, route: Bool, hit: AXUIElement?,
        recoveredWheelPoint: Geometry?
    ) {
        let sampled: Sample
        do { sampled = try sample() } catch let error as DriverError
            where error.code == .inputUnavailable || error.code == .unsupportedOperation
        { return (NativeReadiness([("geometry", "unknown")]), false, false, false, nil, nil) }
        let pointer = pointerUnit(mapping: sampled.geometry.mapping)
        if !allowsDispatch(sampled) {
            let preparable = sampled.preparation == .foreground
            let readiness = NativeReadiness(
                [(preparable ? "foreground" : "receiver", "no")])
            return (readiness, pointer.foregroundWindow(at: sampled.geometry.point), true, false, sampled.hit,
                    sampled.recoveredWheelAlternative ? sampled.geometry : nil)
        }
        let delivery = pointer.resolvedDelivery(nil)
        let foreground = pointer.foregroundWindow(at: sampled.geometry.point),
            route = pointer.ready(at: sampled.geometry.point, kind: kind, delivery: delivery)
        let required = [("receiver", route ? "yes" : "no")]
        var preparation = [NativePreparationMode]()
        if !route && BackgroundEvents.capabilities.windowDirectedTransport {
            if pointer.backgroundPreparationAvailable(kind: kind) { preparation.append(.background) }
        }
        let retainedPoint = scrollAnchorRequired && sampled.geometry.candidate.source == .exposedStrip
            ? sampled.geometry : nil
        return (NativeReadiness(required, preparationOptions: preparation), foreground, true, route, sampled.hit,
                retainedPoint)
    }

    func permitsFrozenDispatch(
        _ current: Geometry, from selected: Geometry, basis: NativeElementHitSelection.Basis,
        hit: AXUIElement?, allowWindowTranslation: Bool = false
    ) -> Bool {
        // A scroll anchor identifies the receiver. Only an explicitly frozen
        // geometry locks the frame after a fresh exact hit at the original point.
        let exactOriginalHit = (kind == .scroll || selected.usedDirectChildDragGeometry || allowWindowTranslation)
            && hit.map { CFEqual($0, member ?? element) } == true
        // A size-only change preserves the local encoding for this screen point.
        // Confirm the same process that owns the directed window route.
        let allowLocalWheelWindowResize = kind == .scroll && current.mapping.frame != selected.mapping.frame
            && current.mapping.frame.origin == selected.mapping.frame.origin
            && basis == .exactHit && exactOriginalHit && frozenGeometry == nil
            && selected.serviceRecipient == nil && current.serviceRecipient == nil
            && hit.flatMap(BackgroundEvents.accessibilityProcessID) == selected.mapping.pid
        return current.permitsFrozenDispatch(
            from: selected, basis: basis, preservesFrame: frozenGeometry != nil, kind: kind,
            exactOriginalHit: exactOriginalHit, allowWindowTranslation: allowWindowTranslation,
            allowLocalWheelWindowResize: allowLocalWheelWindowResize)
    }

    // A self-addressed viewport has no distinct leaf, anchor, or renderer
    // qualification to preserve at the old screen point.
    private var directWheel: Bool {
        kind == .scroll && !readsSystemCursor && !scrollAnchorRequired && retainedWheelPoint == nil
            && member.map { CFEqual($0, element) } == true
    }

    func confirmsOriginalPointScope(
        _ frozen: Geometry, mapping: WindowGeometry.WindowMapping, hasParentPath: Bool
    ) -> Bool {
        (kind == .click && member == nil || directWheel) && logicalWindow == nil && qtComboChoice == nil && frozenGeometry == nil
            && frozen.serviceRecipient == nil && hasParentPath
            && mapping.id == frozen.mapping.id && mapping.pid == frozen.mapping.pid
            && !mapping.frame.isEmpty && !mapping.frame.isInfinite
    }

    private func exactLocalHit(_ current: Sample, in mapping: WindowGeometry.WindowMapping) -> Bool {
        guard current.hasOriginalParentPath, current.preparation == .geometryReady, allowsDispatch(current),
              current.basis == .exactHit, let hit = current.hit, CFEqual(hit, element) else { return false }
        return BackgroundEvents.accessibilityProcessID(hit) == mapping.pid
    }

    private func validate(
        _ selected: Geometry, allowWindowTranslation: Bool = false, releasedCenterHit: AXUIElement? = nil,
        requireExactArea: Bool = false,
        check: () throws -> Void
    ) throws -> Geometry {
        try check()
        // Once a gesture has selected a point, validate that same point. Never
        // move a second down to a newly discovered candidate after input began.
        let sampled = try sample(frozen: selected, releasedCenterHit: releasedCenterHit)
        guard requireExactArea ? exactLocalHit(sampled, in: selected.mapping) : allowsDispatch(sampled),
              permitsFrozenDispatch(
            sampled.geometry, from: selected, basis: sampled.selection.basis, hit: sampled.hit,
            allowWindowTranslation: allowWindowTranslation)
        else {
            let current = sampled.geometry
            let hit = sampled.selection.observation.evidence
            if current.serviceRecipient == nil,
                confirmsOriginalPointScope(selected, mapping: current.mapping,
                    hasParentPath: sampled.hasOriginalParentPath),
                !current.same(as: selected) || (hit.status == .success && hit.relation == .otherControl)
            {
                throw NativeClickPointUnavailable.frozenPointChanged
            }
            throw DriverError("element pointer geometry changed during the sequence", code: .inputUnavailable)
        }
        if let service = selected.serviceRecipient, sampled.selection.basis != .exactHit,
            sampled.geometry.serviceRecipient.map({ service.matchesService($0) }) != true
        {
            throw DriverError("the original service no longer confirms the frozen pointer point", code: .inputUnavailable)
        }
        return sampled.geometry
    }

    func dragDestinationViewport() throws -> NativeElementViewport {
        try validatePhysicalWindow()
        let mapping = try NativeWindowUnit(application: application, window: window).mapping()
        return try NativeElementViewport.sample(element: element, window: window, mapping: mapping)
    }

    func dragDestinationPoint(
        in viewport: NativeElementViewport, retaining point: CGPoint? = nil, requiresConfirmation: Bool = false
    ) throws -> CGPoint? {
        let deadline = min(ProcessInfo.processInfo.systemUptime + 0.15, RequestDiagnostics.deadline ?? .infinity)
        let root = AXUIElementCreateApplication(viewport.mapping.pid)
        func probe<Value>(_ node: AXUIElement, _ read: () -> Value?) throws -> Value? {
            try AXMessaging.read(node, until: min(deadline, ProcessInfo.processInfo.systemUptime + 0.05), read)
        }
        return try NativeElementHitSelection.dragDestination(
            in: viewport.clipped, retaining: point, requiresConfirmation: requiresConfirmation,
            hit: { point, identifyConflict in
                if !requiresConfirmation && (member != nil || logicalWindow != nil || viewport.parentPath == nil) {
                    return .unknown
                }
                let object = try probe(root) { () -> AXUIElement? in
                    var result: AXUIElement?
                    let status = AXUIElementCopyElementAtPosition(root, Float(point.x), Float(point.y), &result)
                    return status == .success ? result : nil
                }
                guard let object else { return .unknown }
                if CFEqual(object, element) { return .target }
                if CFEqual(object, window) { return .window }
                guard identifyConflict, member == nil, logicalWindow == nil, let path = viewport.parentPath,
                    !path.contains(where: { CFEqual($0, object) }) else { return .unknown }
                var pid: pid_t = 0
                guard AXUIElementGetPid(object, &pid) == .success, pid == viewport.mapping.pid,
                    let frame = try probe(object, { controlFrame(object) }), frame.contains(point),
                    try NativeElementHitSelection.sharesIndependentContentBranch(
                        object, targetPath: path, same: CFEqual, parent: { node in
                            guard let role = try probe(node, { AXAccess.read(node, kAXRoleAttribute).value as? String }),
                                ![kAXWindowRole, kAXSheetRole, "AXPopover"].contains(role)
                            else { return nil }
                            return try probe(node) { AXAccess.element(node, kAXParentAttribute) }
                        }, isContentRoot: { CFEqual($0, window) })
                else { return .unknown }
                return .competing(frame)
            }, windowLayout: { point in
                // Only the coarse window-hit refinement needs a complete direct-child inventory.
                guard viewport.parentPath?.count == 2, member == nil, logicalWindow == nil,
                    try probe(element, { AXAccess.read(element, kAXRoleAttribute).value as? String }) == kAXStaticTextRole
                else { return nil }
                return try directChildDragLayout(point, mapping: viewport.mapping, until: deadline)
            })
    }

    func checkDragPoint(_ selected: Geometry) throws {
        _ = try validate(selected, check: RequestDiagnostics.checkCancellation)
    }

    func prepare(
        check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws {
        try check()
        let sampled = try sample()
        let selected = sampled.geometry
        if WindowGeometry.inputDiagnosticsEnabled {
            diagnose([
                "kind": "element_pointer_preparation_geometry", "phase": "beforePreparation",
                "window": selected.mapping.id,
                "windowFrame": [
                    selected.mapping.frame.minX, selected.mapping.frame.minY, selected.mapping.frame.width,
                    selected.mapping.frame.height
                ],
                "elementFrame": [selected.frame.minX, selected.frame.minY, selected.frame.width, selected.frame.height],
                "point": [selected.point.x, selected.point.y]
            ])
        }
        if !sampled.accepted {
            guard sampled.preparation != .unavailable else {
                throw sampled.unavailablePointError()
            }
            throw NativePreparationUnavailable(description: "the original element has no background pointer hit")
        }
        // Occlusion and ordinary preparation use the same exact-window
        // contract, including explicit key preparation for standard documents.
        let pointer = pointerUnit(mapping: selected.mapping)
        let delivery = pointer.resolvedDelivery(nil)
        do {
            let outcome = try await pointer.prepareWindowContext(
                atNative: selected.point, kind: kind, delivery: delivery, check: check,
                onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown)
            // Preparation may move the same original window or element. No
            // requested mouse event has been sent, so refresh before admitting
            // a point; only actual delivery freezes its gesture coordinates.
            try check()
            let current = try geometry()
            guard current.mapping.id == selected.mapping.id, current.mapping.pid == selected.mapping.pid else {
                throw DriverError(
                    "the original element's pointer window changed during preparation", code: .staleTarget)
            }
            if WindowGeometry.inputDiagnosticsEnabled {
                diagnose([
                    "kind": "element_pointer_preparation_geometry", "phase": "afterRefresh",
                    "window": current.mapping.id,
                    "windowFrame": [
                        current.mapping.frame.minX, current.mapping.frame.minY, current.mapping.frame.width,
                        current.mapping.frame.height
                    ],
                    "elementFrame": [current.frame.minX, current.frame.minY, current.frame.width, current.frame.height],
                    "point": [current.point.x, current.point.y]
                ])
            }
            if outcome == .contextPrepared || !current.same(as: selected) {
                // The public AX fallback also binds its retained frame, so a
                // new point must use the refreshed mapping of this exact window.
                let refreshed = pointerUnit(mapping: current.mapping)
                try refreshed.requirePointReadiness(atNative: current.point, kind: kind, delivery: delivery)
            }
        } catch {
            if WindowGeometry.inputDiagnosticsEnabled {
                // A diagnostic after the failed decision, never a new input
                // admission or retry. Do not relabel this later geometry as
                // the evidence used by NativePointerUnit's earlier decision.
                let current = WindowGeometry.hint(element)?.frame
                let row = WindowServerInfo.window(selected.mapping.id)
                diagnose([
                    "kind": "element_pointer_preparation_geometry", "phase": "postFailure",
                    "window": selected.mapping.id,
                    "elementFrame": current.map { [$0.minX, $0.minY, $0.width, $0.height] } as Any? ?? NSNull(),
                    "windowBounds": row?[kCGWindowBounds as String] as Any? ?? NSNull()
                ])
            }
            throw error
        }
    }

    private func chromiumHitQuery(
        _ selected: Geometry, guardOperation: @escaping @MainActor () throws -> Void
    ) -> NativeChromiumHitRefresh<AXUIElement> {
        let app = AXUIElementCreateApplication(selected.mapping.pid)
        AXUIElementSetMessagingTimeout(app, Float(NativeChromiumHitRefresh<AXUIElement>.pointQueryTimeout))
        return NativeChromiumHitRefresh<AXUIElement>(
            point: selected.point, frame: selected.frame, window: selected.mapping.frame, same: CFEqual,
            hit: { point in
                try guardOperation()
                var node: AXUIElement?
                return AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &node) == .success ? node : nil
            }, bounds: controlFrame)
    }

    private func rejectedChromiumHit(_ observation: Observation) -> Bool {
        guard observation.basis == .rejected, observation.preparation == .unavailable, member == nil,
            qtComboChoice == nil, observation.geometry.serviceRecipient == nil, let other = observation.hit
        else { return false }
        return [element, other].allSatisfy { object in
            inOriginalWindow(object, pid: observation.geometry.mapping.pid)
                && NativeProviderTextValueEvidence.nodeID(AXAccess.read(object, "ChromeAXNodeId").value as? String) != nil
        }
    }

    func refreshRejectedClick(_ initial: Observation, guardOperation: @escaping @MainActor () throws -> Void)
        async throws -> Observation {
        guard rejectedChromiumHit(initial) else { return initial }
        let selected = initial.geometry
        let query = chromiumHitQuery(selected, guardOperation: guardOperation)
        let live = try await query.confirmInitialHit()
        try guardOperation()
        guard let live, try CFEqual(live, element) || relatedControlHit(
            live, mapping: selected.mapping, frame: selected.frame, until: ProcessInfo.processInfo.systemUptime + 0.025)
        else { return initial }
        // Re-read geometry after suspension. A hit only permits a new sample;
        // all normal target, viewport and execution checks still apply.
        return try observedGeometry()
    }

    func discoverClippedButtonPoint(
        _ initial: Observation, sharing: WindowSharing, check: @escaping @MainActor () throws -> Void
    ) async throws -> Observation {
        let geometry = initial.geometry
        guard logicalWindow == nil, rejectedChromiumHit(initial),
            AXAccess.read(element, kAXRoleAttribute).value as? String == kAXButtonRole
        else { return initial }
        let points = try await NativeButtonImagePoints.read(unit: self, geometry: geometry, sharing: sharing, check: check)
        let until = ProcessInfo.processInfo.systemUptime + 0.45
        for (index, point) in points.enumerated() {
            try check()
            let now = ProcessInfo.processInfo.systemUptime
            guard now < until else { break }
            let pointDeadline = now + (until - now) / Double(points.count - index)
            let hint = Geometry(mapping: geometry.mapping, frame: geometry.frame, visible: geometry.visible,
                                candidate: .init(point: point, source: .imageInterior))
            let query = chromiumHitQuery(hint, guardOperation: check)
            guard let hit = try await query.confirmInitialHit(until: pointDeadline),
                try CFEqual(hit, element) || relatedControlHit(hit, mapping: geometry.mapping, frame: geometry.frame,
                    until: until) else { continue }
            let current = try viewport()
            guard current.mapping.id == geometry.mapping.id, current.mapping.pid == geometry.mapping.pid,
                current.mapping.frame == geometry.mapping.frame, current.frame == geometry.frame,
                current.clipped.contains(point) else { return try observedGeometry(in: current) }
            let value: Sample
            do { value = try sample(frozen: hint, in: current) }
            catch is NativeChromiumPointDisputed { continue }
            if value.basis == .exactHit || value.basis == .ownedControlPart {
                return Observation(geometry: value.geometry, hit: value.hit, basis: value.basis, preparation: value.preparation)
            }
        }
        return initial
    }

    private func chromiumDoubleClickRefresh(
        _ selected: Geometry, guardOperation: @escaping @MainActor () throws -> Void,
        resolvedHit: @escaping (AXUIElement) -> Void
    ) async throws -> (NativePointerEvents.ReleasedHitCheck, NativeChromiumBufferedPress?) {
        let query = chromiumHitQuery(selected, guardOperation: guardOperation)
        let preferred = try await query.calibrate()
        let target = member ?? element
        // A cached original reply cannot distinguish two independent buttons
        // at the same point. Sample their retained geometry before first-down
        // so this optional discovery cannot consume the second-press interval.
        var requiresRendererReply = false
        if AXAccess.read(target, kAXRoleAttribute).value as? String == kAXButtonRole {
            if preferred != nil {
                requiresRendererReply = true
            } else if let parent = AXAccess.element(target, kAXParentAttribute),
                let siblings = AXAccess.elements(parent, kAXChildrenAttribute, limit: 32)
            {
                let cutoff = ProcessInfo.processInfo.systemUptime + 0.04
                for sibling in siblings where !CFEqual(sibling, target) {
                    try guardOperation()
                    guard ProcessInfo.processInfo.systemUptime < cutoff else { break }
                    if AXAccess.read(sibling, kAXRoleAttribute).value as? String == kAXButtonRole,
                        controlFrame(sibling)?.contains(selected.point) == true
                    {
                        requiresRendererReply = true
                        break
                    }
                }
            }
        }
        let needsFreshButtonHit = requiresRendererReply
        let buffered: NativeChromiumBufferedPress?
        if needsFreshButtonHit, let preferred {
            buffered = NativeChromiumBufferedPress { deadline in
                let hit = try await query.bufferedCenterHit(preferred: preferred, deadline: deadline)
                let original = try hit.map {
                    try CFEqual($0, target) || relatedControlHit($0, mapping: selected.mapping, frame: selected.frame,
                                                                until: deadline)
                } ?? false
                if WindowGeometry.inputDiagnosticsEnabled {
                    diagnose(["kind": "chromium_buffered_second_press", "window": selected.mapping.id,
                              "witnessedCenter": hit != nil, "confirmedOriginal": original])
                }
                guard original, let hit else { return false }
                resolvedHit(hit)
                return true
            }
        } else { buffered = nil }
        return ({ deadline, firstPressCheckDuration in
            let began = ProcessInfo.processInfo.systemUptime
            var retainedCenterHitSource: NativeChromiumHitRefresh<AXUIElement>.CenterReplySource?
            let outcome = try await query.refresh(isCompetingButton: { hit, limit in
                guard !CFEqual(hit, target) else { return false }
                try guardOperation()
                var pid: pid_t = 0
                let remaining = limit - ProcessInfo.processInfo.systemUptime
                guard remaining > 0, AXUIElementGetPid(hit, &pid) == .success, pid == selected.mapping.pid,
                    AXUIElementSetMessagingTimeout(hit, Float(min(0.006, remaining / 6))) == .success
                else { return false }
                defer { AXMessaging.configure(hit) }
                guard AXAccess.read(hit, kAXRoleAttribute).value as? String == kAXButtonRole,
                    ProcessInfo.processInfo.systemUptime < limit,
                    let owner = AXAccess.element(hit, kAXWindowAttribute), CFEqual(owner, window),
                    ProcessInfo.processInfo.systemUptime < limit,
                    controlFrame(hit) == selected.frame
                else { return false }
                let ownerBudget = limit - ProcessInfo.processInfo.systemUptime
                guard ownerBudget > 0,
                    AXUIElementSetMessagingTimeout(owner, Float(min(0.006, ownerBudget))) == .success
                else { return false }
                defer { AXMessaging.configure(owner) }
                return BackgroundEvents.nativeWindowID(owner) == selected.mapping.id
            }, preferred: preferred, deadline: deadline,
                firstPressCheckDuration: firstPressCheckDuration) { hit, source in
                retainedCenterHitSource = source
                resolvedHit(hit)
            }
            if WindowGeometry.inputDiagnosticsEnabled {
                diagnose(["kind": "chromium_released_hit", "window": selected.mapping.id, "phase": outcome.rawValue,
                          "durationMs": (ProcessInfo.processInfo.systemUptime - began) * 1000,
                          "firstPressCheckMs": firstPressCheckDuration.map { $0 * 1000 } as Any? ?? NSNull(),
                          "calibratedHit": preferred != nil,
                          "canBufferSecondPress": buffered != nil,
                          "retainedCenterHit": retainedCenterHitSource != nil,
                          "retainedCenterHitSource": retainedCenterHitSource?.rawValue as Any? ?? NSNull()])
            }
            if buffered != nil && outcome != .rendererHitChanged { throw NativeChromiumBufferedPress.MissingReply() }
            try outcome.checkSecondPress(requiresRendererReply: needsFreshButtonHit)
        }, buffered)
    }

    func deliver(
        _ request: NativePointerIntent, check: @escaping @MainActor () throws -> Void,
        guardOperation: @escaping @MainActor () throws -> Void, onDispatch: () throws -> Void,
        onPosted: () -> Void, onCleanupUnknown: @escaping @MainActor () -> Void, delivery: NativeClickDelivery? = nil,
        onPreparation: @escaping @MainActor (String) -> Void = { _ in },
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void = { _ in },
        clickPreparation: NativeClickWindowPreparation? = nil,
        willPostPointerPreparation: ((String) throws -> Void)? = nil,
        clickRead: NativeChromiumWindowRead.ClickScope? = nil,
        onPairedGestureDelivered: (() -> Void)? = nil
    ) async throws {
        guard request.kind == kind, request.start == nil, request.end == nil else {
            throw DriverError("element pointer contract requires its original addressed intent", code: .invalidRequest)
        }
        // A prepared single click only copies its selected point here.
        // NativePointerUnit checks cancellation on entry and revalidates
        // the full scope and hit after readiness, before any event or focus.
        if request.kind != .click || request.count != 1 || clickPreparation?.elementGeometry == nil { try check() }
        let selected = try geometry(prepared: clickPreparation?.elementGeometry)
        let pointer = pointerUnit(mapping: selected.mapping)
        let cellContinuation: NativeCellPointerContinuation?
        if request.kind == .click, request.button == "left", request.count == 2, member == nil,
            qtComboChoice == nil, selected.serviceRecipient == nil
        {
            cellContinuation = try NativeCellPointerContinuation(cell: element, window: window, geometry: selected)
        } else { cellContinuation = nil }
        let continueSecondClick: ((CGPoint) throws -> WindowGeometry.WindowMapping?)? = cellContinuation.map { cell in
            { point in
                try check()
                return try cell.resolve(at: point)
            }
        }
        var releasedCenterHit: AXUIElement?
        let refreshReleasedHit: NativePointerEvents.ReleasedHitCheck?
        let bufferedSecondPress: NativeChromiumBufferedPress?
        if request.kind == .click, request.count == 2, cellContinuation == nil, selected.serviceRecipient == nil,
            BackgroundEvents.accessibilityProcessID(member ?? element) == selected.mapping.pid,
            NativeProviderTextValueEvidence.nodeID(AXAccess.read(member ?? element, "ChromeAXNodeId").value as? String) != nil
        {
            (refreshReleasedHit, bufferedSecondPress) = try await chromiumDoubleClickRefresh(selected, guardOperation: guardOperation) {
                releasedCenterHit = $0
            }
        } else { (refreshReleasedHit, bufferedSecondPress) = (nil, nil) }
        let initialViewport = selected.wheelPageSize ?? selected.visible.size
        var wheelViewport = initialViewport
        let checkPositionedPoint: (() throws -> Geometry)?
        let retainPoint = pointer.pointerRequirement == .contentReceiver && hitRequirement == .ordinary
        let refreshExact = pointer.pointerRequirement == .addressedWindow && hitRequirement == .exactElement
            && request.button == "left" && !readsSystemCursor && exposedButtonCandidate == nil
            && clickPreparation?.hasFixedPressPoint != true
        let localClick = kind == .click && request.count == 1 && (retainPoint || refreshExact) && member == nil
        if localClick || directWheel, frozenGeometry == nil, qtComboChoice == nil,
            logicalWindow.map({ CFEqual($0, window) }) != false
        {
            checkPositionedPoint = {
                let confirmed = try selected.positionedPoint(canRefresh: refreshExact || directWheel, verify: {
                    try validate($0, allowWindowTranslation: localClick,
                                 requireExactArea: directWheel && !$0.same(as: selected), check: check)
                }, resample: {
                    let current = try sample()
                    return exactLocalHit(current, in: selected.mapping) ? current.geometry : nil
                })
                if directWheel { wheelViewport = confirmed.wheelPageSize ?? confirmed.visible.size }
                return confirmed
            }
        } else { checkPositionedPoint = nil }
        let refreshWheel: (() -> NativePointerEvents.WheelGeometry)?
        if let direction = request.direction, let pages = request.pages {
            refreshWheel = { (direction, pages, wheelViewport) }
        } else { refreshWheel = nil }
        try await pointer.deliver(
            request, from: selected.point, to: nil, viewport: initialViewport,
            check: {
                let hit = releasedCenterHit
                releasedCenterHit = nil
                let current = try validate(selected, releasedCenterHit: hit, check: check)
                if request.kind == .scroll { wheelViewport = current.wheelPageSize ?? current.visible.size }
            }, guardOperation: guardOperation,
            onDispatch: onDispatch, onPosted: onPosted,
            onCleanupUnknown: onCleanupUnknown, delivery: delivery,
            onPreparation: onPreparation, onNativePreparation: onNativePreparation,
            confirmedService: selected.serviceRecipient, continueSecondClick: continueSecondClick,
            refreshReleasedHit: refreshReleasedHit, bufferedSecondPress: bufferedSecondPress,
            clickPreparation: clickPreparation, willPostPointerPreparation: willPostPointerPreparation,
            liveWheelGeometry: refreshWheel, elementPoint: .init(refresh: checkPositionedPoint),
            clickRead: clickRead, onPairedGestureDelivered: onPairedGestureDelivered)
    }
}
