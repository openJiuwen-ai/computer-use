// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ApplicationServices

/// The AX query result and its relationship to the retained target are separate
/// facts. A messaging failure is neither an empty point nor window occlusion.
struct NativeElementHitEvidence {
    enum Relation: String {
        case target, ownedControlPart, recreatedOriginal, localChildRegion, tabDragContextOverHeader
        case windowRoot, coarseAncestorWindow, otherWindow
        case serviceAncestor, otherControl, unknownOwner
        case noElement, unsupported, queryFailed
    }
    let status: AXError
    let relation: Relation

    static func result(_ status: AXError, relation: Relation?) -> Self {
        guard status == .success else {
            let value: Relation =
                status == .noValue
                ? .noElement
                : (status == .notImplemented || status == .attributeUnsupported ? .unsupported : .queryFailed)
            return .init(status: status, relation: value)
        }
        return .init(status: status, relation: relation ?? .noElement)
    }

    var permitsBackgroundGeometry: Bool {
        switch relation {
        case .otherWindow, .noElement, .unsupported, .queryFailed: return true
        default: return false
        }
    }

    static func permitsServiceAncestorProbe(
        _ relation: Relation?, systemStatus: AXError?, differentSystemHit: Bool
    ) -> Bool {
        // A distinct returned object can contradict the original point. A
        // failed or empty refinement leaves the app-scoped hit unchanged.
        guard systemStatus != .success || !differentSystemHit else { return false }
        return relation == .windowRoot || relation == .coarseAncestorWindow || relation == .otherControl
    }
}

/// Bounded read-only candidates. The provider's activation point is a hint,
/// never evidence of a safe click by itself; only an exact AX hit admits it.
enum NativeElementHitSelection {
    static let maximumSiblingCovers = 3

    struct Candidate: Equatable {
        enum Source: String { case activationPoint, memberCenter, center, edge, exposedStrip, interior, imageInterior }
        let point: CGPoint
        let source: Source
        var isInterior: Bool { source == .interior || source == .imageInterior }
        var permitsGeometryFallback: Bool { source == .center }
        // The existing center route keeps the process's AX timeout, including
        // later frozen-point checks. Only additional candidate queries are short.
        var queryTimeout: Float? { source == .center ? nil : 0.05 }
    }
    enum Basis: String {
        case exactHit, ownedControlPart, localChildRegion, nativeTabGroupCenter, coarseAncestorGeometry, backgroundGeometry
        case serviceAncestorGeometry, unsupportedForegroundGeometry, directDragChildGeometry, rejected
    }
    enum Preparation { case geometryReady, foreground, unavailable }
    struct Observation<Hit> {
        let evidence: NativeElementHitEvidence
        let hit: Hit?
        let foreground: Bool
        // Independent, live parent-path and physical-window evidence. Only a
        // provider explicitly lacking hit testing can use this qualification;
        // a timeout, empty result or conflicting child never acquires it.
        var originalWindowGeometry = false
        var uniqueDirectDragChild = false
        // A proved covering sibling supplies search hints, never dispatch proof.
        var confirmedSiblingFrame: CGRect? = nil
    }
    struct Selection<Hit> {
        let candidate: Candidate
        let observation: Observation<Hit>
        let basis: Basis
    }

    static func uniqueChildRegion(
        at point: CGPoint, selected: CGRect, siblings: [CGRect]
    ) -> Bool {
        selected.contains(point) && siblings.allSatisfy { frame in
            // Treat a shared edge as ambiguous too.
            return point.x < frame.minX || point.x > frame.maxX || point.y < frame.minY || point.y > frame.maxY
        }
    }

    static func exposedDirectDragChild(
        avoiding siblings: [CGRect], in bounds: CGRect, coveredCenter: CGPoint, toward destination: CGPoint
    ) -> Candidate? {
        guard bounds.contains(coveredCenter),
            !uniqueChildRegion(at: coveredCenter, selected: bounds, siblings: siblings)
        else { return nil }
        return exposedCandidates(in: bounds, avoiding: siblings, toward: destination).first {
            uniqueChildRegion(at: $0.point, selected: bounds, siblings: siblings)
        }
    }

    static func refinedDragDestination(
        center: CGPoint, in bounds: CGRect, avoiding siblings: [CGRect], confirms: (CGPoint) throws -> Bool
    ) rethrows -> CGPoint? {
        guard bounds.contains(center), !uniqueChildRegion(at: center, selected: bounds, siblings: siblings)
        else { return nil }
        for candidate in exposedCandidates(in: bounds, avoiding: siblings, toward: center)
            where uniqueChildRegion(at: candidate.point, selected: bounds, siblings: siblings)
        {
            if try confirms(candidate.point) { return candidate.point }
        }
        return nil
    }

    enum DragDestinationHit { case target, window, competing(CGRect), unknown }

    /// A drop usually needs only geometry. Only a live hit in another branch of this
    /// window contradicts it. A fixed endpoint must retain the position sent to the drag.
    static func dragDestination(
        in bounds: CGRect, retaining fixed: CGPoint?, requiresConfirmation: Bool,
        hit: (CGPoint, _ identifyConflict: Bool) throws -> DragDestinationHit,
        windowLayout: (CGPoint) throws -> (frame: CGRect, siblings: [CGRect])?
    ) rethrows -> CGPoint? {
        let point = fixed ?? CGPoint(x: bounds.midX, y: bounds.midY)
        guard bounds.contains(point) else { return nil }
        switch try hit(point, true) {
        case .target: return point
        case .unknown: return requiresConfirmation ? nil : point
        case .window:
            if fixed != nil && !requiresConfirmation { return point }
            guard let layout = try windowLayout(point) else { return requiresConfirmation ? nil : point }
            if fixed != nil {
                return uniqueChildRegion(at: point, selected: layout.frame, siblings: layout.siblings) ? point : nil
            }
            return try refinedDragDestination(
                center: point, in: bounds.intersection(layout.frame), avoiding: layout.siblings
            ) { candidate in
                switch try hit(candidate, false) {
                case .target, .window: return true
                default: return false
                }
            } ?? point
        case .competing(let frame):
            guard fixed == nil else { return nil }
            if let safer = try refinedDragDestination(center: point, in: bounds, avoiding: [frame], confirms: { candidate in
                switch try hit(candidate, false) {
                case .target: return true
                case .window:
                    guard let layout = try windowLayout(candidate) else { return false }
                    return uniqueChildRegion(at: candidate, selected: layout.frame, siblings: layout.siblings)
                default: return false
                }
            }) { return safer }
            // AX bounding boxes can include transparent parts. A live original
            // hit can still qualify an edge inside the competing rectangle.
            for candidate in candidates(bounds: bounds, activationPoint: nil) where candidate.point != point {
                if case .target = try hit(candidate.point, false) { return candidate.point }
            }
            return nil
        }
    }

    /// A retained window root is incomplete hit evidence, not a sibling hit.
    /// It can admit window preparation without permitting a mouse event.
    static func preparation<Hit>(_ selection: Selection<Hit>) -> Preparation {
        if selection.basis != .rejected { return .geometryReady }
        if selection.candidate.isInterior { return .unavailable }
        switch selection.observation.evidence.relation {
        case .windowRoot, .otherWindow: return .foreground
        default: return .unavailable
        }
    }

    /// A fresh, strict parent path differs from an AXWindow link or cached
    /// context. Missing links, another surface, cycles and budget exhaustion
    /// never prove that the hit is the retained target's ancestor window.
    static func reachesWindow<Object>(
        _ target: Object, window: Object, same: (Object, Object) -> Bool, parent: (Object) throws -> Object?,
        isSurface: (Object) throws -> Bool, canContinue: () throws -> Bool
    ) rethrows -> Bool {
        var current = target, seen = [target]
        for _ in 0..<32 {
            guard try canContinue(), let next = try parent(current), !seen.contains(where: { same($0, next) }) else {
                return false
            }
            if same(next, window) { return true }
            if try isSurface(next) { return false }
            seen.append(next)
            current = next
        }
        return false
    }

    /// Trace a distinct branch to the caller's required root. A point inside
    /// the target's own subtree or on its ancestor is not a competing branch.
    static func sharesIndependentContentBranch<Object>(
        _ hit: Object, targetPath: [Object], same: (Object, Object) -> Bool, parent: (Object) throws -> Object?,
        isContentRoot: (Object) throws -> Bool
    ) rethrows -> Bool {
        guard let target = targetPath.first, !targetPath.contains(where: { same($0, hit) }) else { return false }
        var current = hit, seen = [hit]
        for _ in 0..<12 {
            guard let next = try parent(current), !same(next, target),
                !seen.contains(where: { same($0, next) }) else { return false }
            if let join = targetPath.firstIndex(where: { same($0, next) }) {
                return try targetPath[join...].contains(where: isContentRoot)
            }
            seen.append(next)
            current = next
        }
        return false
    }

    static func candidates(
        bounds: CGRect, activationPoint: CGPoint?, memberBounds: CGRect? = nil, expand: Bool = true
    ) -> [Candidate] {
        guard [bounds.minX, bounds.minY, bounds.width, bounds.height].allSatisfy(\.isFinite), !bounds.isNull,
            bounds.width > 0, bounds.height > 0
        else { return [] }
        var result = [Candidate]()
        func append(_ point: CGPoint, _ source: Candidate.Source) {
            guard point.x.isFinite, point.y.isFinite, bounds.contains(point),
                !result.contains(where: { $0.point == point })
            else { return }
            result.append(Candidate(point: point, source: source))
        }
        // Keep the center even when the provider returns that same point: its
        // geometry fallback is an existing, independent window-directed route.
        let center = CGPoint(x: bounds.midX, y: bounds.midY)
        // Wheel input samples one center in the region's usable bounds. Its
        // public resolver qualifies that exact hit.
        guard expand else { return [Candidate(point: center, source: .center)] }
        if let memberBounds {
            let visibleMember = memberBounds.intersection(bounds)
            if !visibleMember.isNull, !visibleMember.isEmpty {
                append(CGPoint(x: visibleMember.midX, y: visibleMember.midY), .memberCenter)
            }
        }
        if let activationPoint, activationPoint != center { append(activationPoint, .activationPoint) }
        append(center, .center)
        let dx = min(4, bounds.width / 4), dy = min(4, bounds.height / 4)
        let left = bounds.minX + dx, right = bounds.maxX - dx
        let top = bounds.minY + dy, bottom = bounds.maxY - dy
        for point in [
            CGPoint(x: left, y: center.y), CGPoint(x: right, y: center.y), CGPoint(x: center.x, y: top),
            CGPoint(x: center.x, y: bottom), CGPoint(x: left, y: top), CGPoint(x: right, y: top),
            CGPoint(x: left, y: bottom), CGPoint(x: right, y: bottom)
        ] { append(point, .edge) }
        return result
    }

    static func select<Hit>(
        _ candidates: [Candidate], canContinue: (Candidate) throws -> Bool,
        siblingSearchBounds: CGRect? = nil, interiorSearchBounds: CGRect? = nil,
        competingFrame: ((Hit) throws -> CGRect?)? = nil,
        searchPastOwnedPart: (() throws -> Bool)? = nil,
        query: (Candidate) throws -> Observation<Hit>
    ) rethrows -> Selection<Hit>? {
        var fallback: Selection<Hit>?, coarse: Selection<Hit>?, preparable: Selection<Hit>?, representative: Selection<Hit>?
        var ownedPart: Selection<Hit>?
        var covers = [CGRect]()
        func rememberSibling(_ observation: Observation<Hit>) {
            guard siblingSearchBounds != nil, covers.count < maximumSiblingCovers,
                observation.evidence.relation == .otherWindow,
                let frame = observation.confirmedSiblingFrame, !covers.contains(frame)
            else { return }
            covers.append(frame)
        }
        for candidate in candidates {
            guard try canContinue(candidate) else { continue }
            let observation = try query(candidate)
            let foregroundGeometry = observation.foreground && candidate.permitsGeometryFallback
            let basis: Basis
            switch observation.evidence.relation {
            case .target: basis = .exactHit
            case .windowRoot where observation.uniqueDirectDragChild
                && (candidate.source == .center || candidate.source == .exposedStrip):
                basis = .directDragChildGeometry
            case .ownedControlPart, .recreatedOriginal: basis = .ownedControlPart
            case .localChildRegion: basis = .localChildRegion
            case .tabDragContextOverHeader: basis = .nativeTabGroupCenter
            case .serviceAncestor where foregroundGeometry: basis = .serviceAncestorGeometry
            case .coarseAncestorWindow where foregroundGeometry: basis = .coarseAncestorGeometry
            case .unsupported where foregroundGeometry && observation.originalWindowGeometry:
                basis = .unsupportedForegroundGeometry
            default:
                basis = !observation.foreground && candidate.permitsGeometryFallback
                    && observation.evidence.permitsBackgroundGeometry ? .backgroundGeometry : .rejected
            }
            let result = Selection(candidate: candidate, observation: observation, basis: basis)
            if basis == .exactHit || basis == .localChildRegion || basis == .directDragChildGeometry { return result }
            if ownedPart != nil {
                if [.unsupported, .queryFailed].contains(observation.evidence.relation) { break }
                continue
            }
            if basis == .ownedControlPart {
                guard try searchPastOwnedPart?() == true else { return result }
                ownedPart = result
                continue
            }
            if candidate.isInterior {
                // An interior hint must independently hit the retained control. It
                // cannot offer geometric dispatch or foreground preparation.
                if candidates.count == 1 {
                    return Selection(candidate: candidate, observation: observation, basis: .rejected)
                }
                continue
            }
            if basis == .nativeTabGroupCenter { return result }
            rememberSibling(observation)
            if basis == .coarseAncestorGeometry || basis == .serviceAncestorGeometry { coarse = result }
            if basis == .unsupportedForegroundGeometry { coarse = result }
            if basis == .backgroundGeometry { fallback = result }
            if preparation(result) == .foreground, preparable == nil || candidate.source == .center {
                preparable = result
            }
            if representative == nil || candidate.source == .center { representative = result }
            // Query failures apply to the application, not just this point. Do
            // not multiply slow failed AX calls across eight extra candidates.
            if candidate.source == .center, [.unsupported, .queryFailed].contains(observation.evidence.relation) {
                break
            }
        }
        if let ownedPart { return ownedPart }
        if let bounds = siblingSearchBounds, !covers.isEmpty {
            var attempted = candidates.map(\.point)
            for _ in 0..<4 {
                guard let candidate = exposedCandidates(in: bounds, avoiding: covers).first(where: {
                    !attempted.contains($0.point)
                }), try canContinue(candidate) else { break }
                attempted.append(candidate.point)
                let observation = try query(candidate)
                switch observation.evidence.relation {
                case .target: return Selection(candidate: candidate, observation: observation, basis: .exactHit)
                case .ownedControlPart:
                    return Selection(candidate: candidate, observation: observation, basis: .ownedControlPart)
                case .unsupported, .queryFailed: return coarse ?? fallback ?? preparable ?? representative
                default: rememberSibling(observation)
                }
            }
        }
        // Clipping or coarse provider hits can leave only a narrow part that
        // identifies the original element. A window hit alone does not certify
        // which view receives a click at that point.
        if let bounds = interiorSearchBounds, coarse == nil, fallback == nil,
            let relation = representative?.observation.evidence.relation,
            relation == .otherControl || relation == .windowRoot,
            preparable == nil || preparable?.observation.evidence.relation == .windowRoot
        {
            var hints = interiorPoints(in: bounds)
            if relation == .otherControl, let hit = representative?.observation.hit,
                let cover = try competingFrame?(hit)
            {
                // A child can cover every ordinary sample while leaving a thin
                // region that still hits the original element. Geometry only
                // suggests where to query. The live hit authorizes the point.
                hints.insert(contentsOf: exposedCandidates(in: bounds, avoiding: [cover]).map(\.point), at: 0)
            }
            var attempted = candidates.map(\.point)
            for point in hints where !attempted.contains(point) {
                let candidate = Candidate(point: point, source: .interior)
                guard try canContinue(candidate) else { break }
                attempted.append(point)
                let observation = try query(candidate)
                switch observation.evidence.relation {
                case .target: return Selection(candidate: candidate, observation: observation, basis: .exactHit)
                case .ownedControlPart:
                    return Selection(candidate: candidate, observation: observation, basis: .ownedControlPart)
                case .unsupported, .queryFailed: return representative
                default: continue
                }
            }
        }
        return coarse ?? fallback ?? preparable ?? representative
    }

    private static func interiorPoints(in bounds: CGRect) -> [CGPoint] {
        var points = [CGPoint]()
        // Bisect gaps on both centerlines, coarse divisions first. This adds
        // at most twelve read-only probes within the caller's existing budget.
        for divisions in [4, 8] {
            for index in stride(from: 1, to: divisions, by: 2) {
                let fraction = CGFloat(index) / CGFloat(divisions)
                points.append(CGPoint(x: bounds.minX + bounds.width * fraction, y: bounds.midY))
                points.append(CGPoint(x: bounds.midX, y: bounds.minY + bounds.height * fraction))
            }
        }
        return points
    }

    private static func exposedCandidates(
        in bounds: CGRect, avoiding covers: [CGRect], toward destination: CGPoint? = nil
    ) -> [Candidate] {
        let available = covers.reduce([bounds]) { regions, cover in
            regions.flatMap { WindowGeometry.uncoveredParts(of: $0, excluding: cover) }
        }
        return available.sorted { first, second in
            let firstArea = first.width * first.height
            let secondArea = second.width * second.height
            if firstArea != secondArea { return firstArea > secondArea }
            // Equally exposed drag points can preserve the shorter gesture
            // toward the requested release. Clicks have no second endpoint.
            guard let destination else { return false }
            return hypot(first.midX - destination.x, first.midY - destination.y)
                < hypot(second.midX - destination.x, second.midY - destination.y)
        }.map {
            Candidate(point: CGPoint(x: $0.midX, y: $0.midY), source: .exposedStrip)
        }
    }
}

/// Classify one exact native hit without turning a child into a new actuator.
/// Some item views create a fresh AX reference whenever the same child is
/// read. Confirm the retained live control and the hit against one current
/// parent slot that demonstrably produces those alternate references.
enum NativeRecreatedChildHit {
    struct Control: Equatable {
        let role: String
        let title: String
        let frame: CGRect
    }

    static func matches<Object>(
        _ target: Object, hit: Object, at point: CGPoint, same: (Object, Object) -> Bool,
        control: (Object) throws -> Control?, parent: (Object) throws -> Object?,
        children: (Object) throws -> [Object]?, childAtIndex: (Object, Int) throws -> Object?,
        frame: (Object) throws -> CGRect?
    ) rethrows -> Bool {
        guard let original = try control(target), !original.title.isEmpty, original.frame.contains(point),
              try control(hit) == original, let owner = try parent(target), let hitOwner = try parent(hit),
              same(owner, hitOwner), let siblings = try children(owner)
        else { return false }
        var slot: Int?
        for (index, child) in siblings.enumerated() {
            guard let bounds = try frame(child) else { return false }
            if bounds.contains(point) {
                guard slot == nil, bounds == original.frame else { return false }
                slot = index
            }
        }
        guard let slot, let firstOwner = try parent(siblings[slot]), same(firstOwner, owner),
              try control(siblings[slot]) == original,
              let fresh = try childAtIndex(owner, slot), !same(fresh, siblings[slot]),
              let freshOwner = try parent(fresh), same(freshOwner, owner), try control(fresh) == original
        else { return false }
        return try control(target) == original
    }
}

enum NativeOwnedElementHit {
    enum Click { case none, plain, other }
    enum Part { case passiveContent, directRowCell, editorContent }

    static func matches<Object>(
        _ target: Object, hit: Object, frame: CGRect, click: Click = .none, same: (Object, Object) -> Bool,
        role: (Object) throws -> String?, parent: (Object) throws -> Object?,
        inWindow: (Object) throws -> Bool, passive: (Object, Part) throws -> Bool,
        hitFrame: (Object) throws -> CGRect?, webControlLabel: (Object) -> Object? = { _ in nil },
        editableOwner: (Object) -> Object? = { _ in nil }, requiresToggleLabel: Bool = false
    ) rethrows -> Bool {
        guard let targetRole = try role(target) else { return false }
        let toggle = targetRole == kAXCheckBoxRole || targetRole == kAXRadioButtonRole
        if requiresToggleLabel && !toggle { return false }
        if click == .plain, targetRole == kAXTextFieldRole || targetRole == kAXTextAreaRole {
            guard let partRole = try role(hit), [kAXGroupRole, kAXStaticTextRole].contains(partRole),
                let owner = editableOwner(hit), same(owner, target)
            else { return false }
            return try passive(hit, .editorContent)
        }
        if click == .plain, toggle {
            // A wrapping HTML label activates its associated control. An arbitrary
            // ancestor, or an interactive child hit inside the label, cannot.
            guard try role(hit) == kAXGroupRole, let owner = try parent(target), same(owner, hit),
                let label = webControlLabel(target), same(label, hit)
            else { return false }
            return try passive(hit, .passiveContent)
        }
        guard targetRole == kAXButtonRole || targetRole == kAXRowRole || (click != .none && targetRole == kAXCellRole),
            let hitRole = try role(hit), try inWindow(target), try inWindow(hit)
        else { return false }
        if targetRole == kAXCellRole {
            guard let row = try parent(target), try role(row) == kAXRowRole,
                let owner = try parent(row), let ownerRole = try role(owner),
                [kAXTableRole, kAXOutlineRole].contains(ownerRole)
            else { return false }
            // Only the live hit's passive ancestry can qualify the outer cell.
            var part = hit
            var visited = [Object]()
            while visited.count < 8, !visited.contains(where: { same($0, part) }) {
                switch try role(part) {
                case kAXCellRole:
                    guard try hitFrame(part) == frame else { return false }
                case kAXStaticTextRole, kAXImageRole, kAXGroupRole, kAXUnknownRole: break
                default: return false
                }
                guard try passive(part, .passiveContent), let next = try parent(part) else { return false }
                if same(next, target) { return true }
                guard try inWindow(next) else { return false }
                visited.append(part)
                part = next
            }
            return false
        }
        if targetRole == kAXButtonRole {
            guard [kAXStaticTextRole, kAXImageRole, kAXGroupRole].contains(hitRole) else { return false }
            var part = hit
            var visited = [Object]()
            while true {
                guard try passive(part, .passiveContent), let owner = try parent(part) else { return false }
                // Direct static text already identifies the button's caption without separate bounds.
                if visited.isEmpty && hitRole == kAXStaticTextRole && same(owner, target) { return true }
                guard let bounds = try hitFrame(part), !bounds.isEmpty, frame.contains(bounds) else { return false }
                if same(owner, target) { return true }
                visited.append(part)
                guard !visited.contains(where: { same($0, owner) }), try role(owner) == kAXGroupRole,
                    try inWindow(owner) else { return false }
                part = owner
            }
        }
        guard let owner = try parent(hit), same(owner, target) else { return false }
        switch hitRole {
        case kAXCellRole:
            guard let table = try parent(target), try role(table) == kAXTableRole, try inWindow(table)
            else { return false }
            return try passive(hit, .directRowCell)
        case kAXGroupRole:
            return try hitFrame(hit) == frame && passive(hit, .passiveContent)
        default: return false
        }
    }
}
