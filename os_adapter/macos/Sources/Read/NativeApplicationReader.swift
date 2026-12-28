// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Native window catalogue, validated handles and immutable text pages.
/// Semantic composition, tree expansion policy and rendering belong to Python.
@MainActor final class NativeApplicationReader {
    private typealias Identity = ApplicationElements.Identity
    private let registry: ApplicationElements
    private let inspection: NativeElementInspection
    private let query: NativeWindowQueryAPI
    private(set) var leafHints = NativeWindowLeafHints()
    init(registry: ApplicationElements, inspection: NativeElementInspection, query: NativeWindowQueryAPI? = nil) {
        self.registry = registry
        self.inspection = inspection
        self.query = query ?? NativeWindowQueryAPI(
                attribute: inspection.attribute, batch: AXAttributeReader.API().batch, peerQuery: AXPeerRead.read)
    }

    struct ReadRoot {
        let element: AXUIElement
        let application: NSRunningApplication
        let scope: String
        let ancestors: [AXUIElement]
        let observedInteractionSurface: AXUIElement?
        let validate: () throws -> Void
        var cellEditorState: NativeCellEditorState? = nil
        var popupOwner: NativePopupOwnerStamp<AXUIElement, NativeProcessIdentity>? = nil
        var observedChildWindow: String? = nil
    }

    func readRoot(_ ref: String) throws -> ReadRoot {
        guard let target = registry.target(ref) else {
            throw DriverError("element reference expired; read its window again", code: .staleTarget)
        }
        // Inspection is allowed for disabled controls and blocked backgrounds.
        // Keep identity checks separate from input preparation and permission to act.
        let validate = {
            try BackgroundTarget(target.application).validate()
            try self.inspection.validateTargetIdentity(target)
        }
        try validate()
        return ReadRoot(
            element: target.element, application: target.application, scope: target.scope, ancestors: target.ancestors,
            observedInteractionSurface: target.observedInteractionSurface, validate: validate,
            cellEditorState: target.cellEditorState, popupOwner: target.popupOwner,
            observedChildWindow: target.observedChildWindow)
    }

    func readText(_ ref: String, offset: Int, length: Int) throws -> [String: Any] {
        guard let snapshot = registry.text(ref) else {
            throw DriverError("text snapshot expired", code: .snapshotExpired)
        }
        guard let value = snapshot.value else {
            throw DriverError(
                "the observed element has no readable string Value",
                next: "read the app or use its screenshot; an unavailable value is not empty text")
        }
        let text = value as NSString
        guard offset <= text.length else {
            throw DriverError("text offset exceeds observed Value length \(text.length)", code: .invalidRequest)
        }
        func insidePair(_ index: Int) -> Bool {
            index > 0 && index < text.length && (0xD800...0xDBFF).contains(text.character(at: index - 1))
                && (0xDC00...0xDFFF).contains(text.character(at: index))
        }
        guard !insidePair(offset) else {
            throw DriverError(
                "text offset splits a Unicode surrogate pair; use the previous page's next offset",
                code: .invalidRequest)
        }
        var end = offset + min(length, text.length - offset)
        if insidePair(end) { end -= 1 }
        return [
            "text": text.substring(with: NSRange(location: offset, length: end - offset)), "offset": offset,
            "total": text.length, "next": end < text.length ? end as Any : NSNull()
        ]
    }

    struct Window {
        var ref: String
        let title: String
        let element: AXUIElement
        var kind: String = "window"
        var parent: String? = nil
        var parentUnknown: Bool = false
        // A fresh AX path reached this process's application, not merely an
        // absent parent/native parent zero. Used by visual directory rows.
        var applicationParent: Bool = false
        // Retain whether this exact object came from AXWindows for capture.
        var applicationDeclared: Bool = false
        var nativeID: CGWindowID? = nil
        var modal: Bool? = nil
        var document: String? = nil
        var contentKind: String = "unknown"
        var contentHost: String? = nil
        var contentEvidence: String = "unclassified"
        var contentElement: AXUIElement? = nil
    }

    static func sharedWindowHost(_ peers: [Window], declaredWindows: Set<AXUIElement>) -> Window? {
        let declared = peers.filter { declaredWindows.contains($0.element) }
        let byRef = Dictionary(peers.map { ($0.ref, $0) }, uniquingKeysWith: { first, _ in first })
        guard byRef.count == peers.count else { return nil }
        let roots = declared.filter { $0.parent.flatMap { byRef[$0] } == nil }
        guard roots.count == 1, let root = roots.first else { return nil }
        if declared.count > 1 {
            for peer in peers {
                var current = peer, seen = Set<String>()
                while current.ref != root.ref {
                    guard !current.parentUnknown, seen.insert(current.ref).inserted,
                        let next = current.parent.flatMap({ byRef[$0] }) else { return nil }
                    current = next
                }
            }
        }
        return root
    }

    /// Coverage belongs to the failing discovery step, not to diagnostic text.
    /// Descendant traversal cannot hide another independent application root.
    struct WindowIssue {
        enum Scope { case roots, descendants }
        let scope: Scope
        let detail: String
    }

    /// Only establishes the lifetime of a known primary root, never input
    /// readiness. An omitted or changed proxy must take the normal collector.
    func confirmsDeclaredRoot(_ window: AXUIElement, native: NativeWindows.Window, ref: String) throws -> Bool {
        try RequestDiagnostics.checkCancellation()
        let pid = native.process.pid
        guard query.trusted(), query.nativeID(window) == native.mapping.id,
            registry.knownReference(
                for: .init(
                    pid: pid, launched: native.application.launchDate, element: window,
                    incarnation: native.process.incarnation)) == ref
        else { return false }
        let (status, provider) = query.pid(window)
        guard status == .success, provider == pid,
            query.attribute(window, kAXRoleAttribute) as? String == kAXWindowRole,
            let roots = AXAccess.completeElements(query.read(query.application(pid), kAXWindowsAttribute).value)
        else { return false }
        try RequestDiagnostics.checkCancellation()
        return roots.contains { CFEqual($0, window) }
    }

    func focusedWindow(_ app: NSRunningApplication, windows: [Window]) -> String? {
        guard query.trusted() else { return nil }
        let root = query.application(app.processIdentifier)
        guard let focused = query.element(root, kAXFocusedWindowAttribute) else { return nil }
        let matches = windows.filter { CFEqual($0.element, focused) }
        return matches.count == 1 ? matches[0].ref : nil
    }

    func windows(
        _ app: NSRunningApplication, nativeWindows: [NativeWindows.Window] = [], contentRoot: AXUIElement? = nil,
        purpose: NativeWindowQueryPurpose = .observation, profile: NativeInspectQuery.SurfaceProfile = .accessibility,
        modalHints: [ModalHint] = [], response: NativeResponseEvidence.Request? = nil,
        reportIssue: ((WindowIssue) -> Void)? = nil
    ) throws -> [Window] {
        guard
            case .catalogue(let windows) = try collectWindows(
                app, nativeWindows: nativeWindows, contentRoot: contentRoot, purpose: purpose,
                projection: profile == .visual ? .visualCatalogue : .catalogue,
                reportIssue: reportIssue, modalHints: modalHints, foreground: profile == .foreground, response: response)
        else { preconditionFailure("catalogue adapter received a boundary projection") }
        return windows
    }

    /// Physical window input needs current surface boundaries, not a rendered
    /// directory or all controls below a file browser. Rows retain uncertainty;
    /// this projection alone never grants permission to post an event.
    struct InputBoundary {
        let windows: [Window]
        let issue: String?
        let expandedRequiredSurface: Bool
        var unresolvedModalHints = Set<String>()
        var parentEvidence: NativeWindowParents.Result? = nil
    }

    struct ModalIdentity {
        struct Native {
            let id: CGWindowID
            let process: NativeProcessIdentity
        }
        let window: String
        let element: AXUIElement?
        let native: Native?
        var isSheet = false
    }
    enum ModalPresence { case live, ended, unknown }
    struct ModalHint {
        let identity: ModalIdentity
        let nativePresence: ModalPresence?
        var nativeOnScreen: Bool? = nil
        var nativeParentID: CGWindowID? = nil
    }

    func inputBoundary(
        _ app: NSRunningApplication, nativeWindows: [NativeWindows.Window], contentRoot: AXUIElement?,
        required: [AXUIElement], modalHints: [ModalHint], expandMissingRequired: Bool = true
    ) throws -> InputBoundary {
        guard case .inputBoundary(let result) = try collectWindows(
            app, nativeWindows: nativeWindows, contentRoot: contentRoot, purpose: .inputValidation,
            projection: .inputBoundary, required: required, modalHints: modalHints,
            expandMissingRequired: expandMissingRequired)
        else { preconditionFailure("input boundary adapter received another projection") }
        return result
    }

    private enum Projection: Equatable { case catalogue, visualCatalogue, inputBoundary }
    private enum Collection {
        case catalogue([Window])
        case inputBoundary(InputBoundary)
    }

    private func containsElement<Elements: Sequence>(_ target: AXUIElement, in elements: Elements) -> Bool
    where Elements.Element == AXUIElement {
        for element in elements where CFEqual(element, target) { return true }
        return false
    }

    private func collectWindows(
        _ app: NSRunningApplication, nativeWindows: [NativeWindows.Window] = [], contentRoot: AXUIElement? = nil,
        purpose: NativeWindowQueryPurpose, projection: Projection, reportIssue: ((WindowIssue) -> Void)? = nil,
        parentQuery: String? = nil, required: [AXUIElement] = [], modalHints: [ModalHint] = [],
        discoverRequired: Bool = false, expandMissingRequired: Bool = true, foreground: Bool = false,
        response: NativeResponseEvidence.Request? = nil
    ) throws -> Collection {
        // A fixed input binding never selects by display text. Identity
        // fallback may still require a title and geometry later. Keep the
        // full graph, including sheets, popovers and shared content.
        let boundInput = projection == .catalogue && purpose == .inputValidation
        let timing = NativeWindowQueryTiming.start(metadata: {
            ["pid": app.processIdentifier, "purpose": purpose == .observation ? "observation" : "inputValidation",
             "projection": String(describing: projection), "boundInput": boundInput,
             "parentQuery": parentQuery as Any? ?? NSNull(), "hasContentRoot": contentRoot != nil]
        })
        if let contentRoot { timing?.root(contentRoot, selected: true) }
        var outcome = "threw"
        defer { timing?.finish(outcome: outcome) }
        @MainActor func timed<Value>(
            _ phase: String, property: String? = nil, root: AXUIElement? = nil, _ body: @MainActor () throws -> Value
        ) rethrows -> Value {
            try NativeWindowQueryTiming.measure(timing, phase, property: property, root: root, body: body)
        }
        func attribute(
            _ node: AXUIElement, _ key: String, stage: String = "getter.catalogue", root: AXUIElement? = nil
        ) -> CFTypeRef? {
            timed(stage, property: key, root: root ?? node) { query.attribute(node, key) }
        }
        // The visual probe has a separate deadline. A captured pointer
        // boundary accepts only typed fields sampled inside this collection.
        let pointerBoundary = projection == .inputBoundary && expandMissingRequired
        let batch = projection == .catalogue || pointerBoundary ? query.batch : nil
        let leafKeys = [kAXRoleAttribute, kAXChildrenAttribute]
        func windowValues(
            _ node: AXUIElement, _ keys: [String], leafProbe: Bool = false,
            partialSheets: ([AXUIElement]) -> Void = { _ in }
        ) throws -> [String: AXRead<CFTypeRef>] {
            // Keyboard projections keep their original focus/window getters.
            // Their deep modal search can use the same live leaf packet.
            guard let batch = leafProbe ? query.batch : batch else { return [:] }
            try RequestDiagnostics.checkCancellation()
            let phase = pointerBoundary ? "getter.boundary.batch" : "getter.catalogue.batch"
            let (status, raw) = timed(phase, property: keys.joined(separator: "+"), root: node) {
                AXMessaging.optionalObservation(node, unavailable: (AXError.cannotComplete, CFArray?.none),
                                                configureTimeout: query.configureMessaging) { batch(node, keys) }
            }
            try RequestDiagnostics.checkCancellation()
            return NativeWindowQueryAPI.windowValues(keys, status: status, raw: raw, partialSheets: partialSheets)
        }
        let roles = NativeWindowRoleSamples()
        func readRole(
            _ node: AXUIElement, stage: String = "getter.catalogue", root: AXUIElement? = nil, supplied: String? = nil
        ) -> String? {
            roles.read(node) { supplied ?? attribute(node, kAXRoleAttribute, stage: stage, root: root) as? String }
        }
        func linkedElement(_ node: AXUIElement, _ key: String) -> AXUIElement? {
            timed("getter.link", property: key) { query.element(node, key) }
        }
        func queryRead(_ node: AXUIElement, _ key: String) -> AXRead<CFTypeRef> {
            timed("getter.read", property: key, root: node) { query.read(node, key) }
        }
        var boundaryIssue: String?
        let issue: @MainActor (String, WindowIssue.Scope) -> Void = { detail, scope in
            if boundaryIssue == nil { boundaryIssue = detail }
            reportIssue?(.init(scope: scope, detail: detail))
        }
        try RequestDiagnostics.checkCancellation()
        guard query.trusted() else {
            outcome = "returned"
            if projection == .inputBoundary {
                return .inputBoundary(.init(windows: [], issue: "AX trust unavailable", expandedRequiredSurface: false,
                    unresolvedModalHints: Set(modalHints.filter { $0.nativePresence != .ended }.map { $0.identity.window })))
            }
            return .catalogue([])
        }
        let process =
            nativeWindows.first { $0.process.pid == app.processIdentifier }?.process
            ?? NativeProcessIdentity.read(app.processIdentifier)
        let incarnation = process?.incarnation
        let root = query.application(app.processIdentifier)
        let visualDeadline = projection == .visualCatalogue && nativeWindows.contains(where: \.onScreen)
            ? NativeWindowQueryAPI.visualRootDeadline() : nil
        func rootRead<Value>(_ read: () -> Value?) throws -> Value? {
            guard let visualDeadline else { return read() }
            return try AXMessaging.read(root, until: visualDeadline, configureTimeout: query.configureMessaging, read)
        }
        // Only this synchronous input collector can consume the helper's last
        // actual declaration attempt. Observation and final receiver samples
        // retain their independent reads; no earlier array is fed to helpers.
        let capture: NativeWindowDeclarationCapture? =
            purpose != .observation ? process.map { NativeWindowDeclarationCapture(root: root, process: $0) } : nil
        defer { capture?.close() }
        var pairFreshDeclaration = foreground && purpose == .observation
        var currentFocus: AXUIElement?
        let sources: NativeWindowCandidateQuery.Sources<AXUIElement> = try NativeWindowCandidateQuery.collect(
            purpose: purpose,
            declared: {
                // Only a fresh getter after the input helper immediately precedes
                // focus. If AXWindows needs a retry, discard any earlier focus.
                if pairFreshDeclaration {
                    let packet = try windowValues(root, [kAXWindowsAttribute, kAXFocusedUIElementAttribute])
                    if let windows = AXAccess.completeElements(packet[kAXWindowsAttribute]?.value) {
                        if let raw = packet[kAXFocusedUIElementAttribute]?.value {
                            currentFocus = unsafeDowncast(raw, to: AXUIElement.self)
                            timing?.count("pairedDeclarationFocus")
                        }
                        return windows
                    }
                }
                let read = try rootRead { queryRead(root, kAXWindowsAttribute) } ?? .unavailable(.cannotComplete)
                let decoded = AXAccess.typedElements(read.value)
                if !decoded.complete {
                    issue("AXWindows catalogue unavailable or malformed", .roots)
                    if projection != .catalogue { return [] }
                }
                return decoded.elements
            },
            hints: {
                var hints = [AXUIElement]()
                let keys = [kAXFocusedWindowAttribute, kAXMainWindowAttribute]
                let values = try windowValues(root, keys)
                pairFreshDeclaration = (boundInput || pointerBoundary) && values.count == keys.count
                for key in keys {
                    if let raw = try values[key]?.value ?? rootRead({ attribute(root, key) }),
                        CFGetTypeID(raw) == AXUIElementGetTypeID()
                    {
                        hints.append(unsafeDowncast(raw, to: AXUIElement.self))
                    }
                }
                return hints
            },
            inputWindow: {
                // A visual catalogue has no control recipient to resolve. The
                // helper may walk AXFocusedUIElement and its content ancestry.
                if projection == .visualCatalogue { return nil }
                // The foreground collector follows this exact focus to the app
                // below, including intermediate sheets and popovers. A failed
                // packet still needs the independent window helper.
                if foreground && purpose == .observation && currentFocus != nil { return nil }
                let observer: NativeWindowsReadObserver?
                if let capture {
                    observer = { pid, root, read in capture.record(pid: pid, root: root, read: read) }
                } else {
                    observer = nil
                }
                return timed("helper.inputWindow") {
                    query.inputWindow(app.processIdentifier, observer, timing, roles)
                }
            },
            latestDeclared: {
                // This additional non-AX identity query only decides reuse. Unknown
                // or changed process identity takes the original fresh getter path.
                guard let capture else { return nil }
                let captured = capture.take(currentProcess: NativeProcessIdentity.read(app.processIdentifier))
                timing?.count(captured == nil ? "declarationCaptureMiss" : "declarationCaptureHit")
                return captured
            })
        let declaredRoots = Set(sources.declared)
        var candidates = sources.candidates
        var result = [Window]()
        var owners = [(child: AXUIElement, parent: AXUIElement)]()
        var partialSheets = [(child: AXUIElement, parent: AXUIElement)]()
        let surfaceRoles = [kAXWindowRole, kAXSheetRole, "AXPopover"]
        let keyboardBoundary = projection == .inputBoundary && !expandMissingRequired
        var focus = projection == .visualCatalogue ? nil
            : currentFocus ?? linkedElement(root, kAXFocusedUIElementAttribute)
        var focusPath = [AXUIElement]()
        var focusedSurface: AXUIElement?
        let focusDeadline = ProcessInfo.processInfo.systemUptime + 0.1
        // The exact AX application already terminates its own surface path.
        // Its parent can neither identify nor own a window within this app.
        while let node = focus, !CFEqual(node, root), focusPath.count < (foreground ? 96 : 32),
            ProcessInfo.processInfo.systemUptime < focusDeadline, !focusPath.contains(where: { CFEqual($0, node) })
        {
            try RequestDiagnostics.checkCancellation()
            focusPath.append(node)
            if surfaceRoles.contains(readRole(node) ?? "") {
                candidates.append(node)
                if let child = focusedSurface { owners.append((child, node)) }
                focusedSurface = node
            }
            focus = linkedElement(node, kAXParentAttribute)
        }
        if let focus {
            if CFEqual(focus, root) { timing?.count("focusedApplicationRoot") }
            else { issue("focused surface ancestry incomplete", .roots) }
        }
        if keyboardBoundary, let contentRoot, !focusPath.contains(where: { CFEqual($0, contentRoot) }) {
            issue("focused ancestry no longer confirms the original keyboard window", .roots)
        }
        // AppKit attaches popovers to their anchor control, not necessarily to
        // AXWindows or a window's immediate children. Discover surface roots
        // through actual child edges; never infer ownership from screen overlap.
        let surfaceDeadline = min(ProcessInfo.processInfo.systemUptime + 0.4,
                                  RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity)
        // Keep discovery order in candidates and child arrays. Graph lookups
        // need only membership and each object's latest sampled fact.
        var scanned = Set<AXUIElement>()
        var contentEdges = [AXUIElement: [AXUIElement]]()
        var contentRoles = [AXUIElement: String]()
        // Hints only select a request shape. A leaf must supply *both*
        // fields in this collection before it can save a child-count query.
        let probeLeaves = (projection == .catalogue || keyboardBoundary) && query.batch != nil && process != nil
        let leafRequests = probeLeaves && leafHints.process == process ? leafHints.roles : [:]
        var next = NativeWindowLeafHints(process: process)
        var empty = Set<AXUIElement>()
        var probeEnabled = !leafRequests.isEmpty
        defer { if probeLeaves, outcome == "returned", !scanned.isEmpty { leafHints = next } }
        let relationAPI = timing?.relationAPI(query.relations) ?? query.relations
        // Catalogue relations have no tree collector's per-getter budget.
        // Bound only these calls; retain existing tree/branch message ceilings.
        let surfaceRelations = AXRelationReader(api: .init(
            count: { element, property in
                AXMessaging.optionalObservation(element, unavailable: (AXError.cannotComplete, 0)) {
                    relationAPI.count(element, property)
                }
            }, range: { element, property, length in
                AXMessaging.optionalObservation(element, unavailable: (AXError.cannotComplete, CFArray?.none)) {
                    relationAPI.range(element, property, length)
                }
            }, single: { element, property in
                AXMessaging.optionalObservation(element, unavailable: (AXError.cannotComplete, CFTypeRef?.none)) {
                    relationAPI.single(element, property)
                }
            }))
        var surfaceIssues = Set<String>()
        let surfaceIssue: @MainActor (String) -> Void = { detail in
            if surfaceIssues.insert(detail).inserted { issue(detail, .descendants) }
        }
        enum SurfaceScan { case recursive, direct, peer }
        let nestedSurfaces: @MainActor (AXUIElement, SurfaceScan) throws -> [AXUIElement] = { parent, scan in
            let recursive = scan == .recursive
            let began = timing?.beginSpan()
            timing?.surfaceRoot = parent
            let initialScanned: Int? = timing == nil ? nil : scanned.count
            var returnedRoles: [String: Int]? = timing == nil ? nil : [:]
            var stops: [String: Int]? = timing == nil ? nil : [:]
            var returned = false
            func stop(_ reason: String) { if stops != nil { stops![reason, default: 0] += 1 } }
            var pending = [parent], found = [AXUIElement](), index = 0
            defer {
                if let timing, let initialScanned {
                    timing.surface(
                        parent, recursive: recursive, visited: scanned.count - initialScanned,
                        queued: pending.count, found: found.count, pending: pending.count - index,
                        roles: returnedRoles ?? [:], stops: stops ?? [:], outcome: returned ? "returned" : "threw")
                    timing.surfaceRoot = nil
                    if let began { timing.endSpan(began, "phase.surfaceDiscovery", root: parent, threw: !returned) }
                }
            }
            while index < pending.count, scanned.count < 512, ProcessInfo.processInfo.systemUptime < surfaceDeadline {
                let node = pending[index]
                index += 1
                try RequestDiagnostics.checkCancellation()
                guard scanned.insert(node).inserted else { continue }
                if empty.remove(node) != nil {
                    contentEdges[node] = []
                    next.roles[node] = contentRoles[node]
                    timing?.count("surfaceEmptyChildren")
                    continue
                }
                let available = max(0, 512 - scanned.count - (pending.count - index))
                let relation = try surfaceRelations.read(
                    node, source: "surface-discovery", property: kAXChildrenAttribute, limit: available,
                    preferPeerLength: scan == .peer,
                    withinBudget: {
                        try RequestDiagnostics.checkCancellation()
                        return ProcessInfo.processInfo.systemUptime < surfaceDeadline
                    })
                guard case .page(let page) = relation else {
                    if case .failure(let failure) = relation {
                        let state = failure["state"] as? String ?? ""
                        let notImplemented = failure["nativeCode"] as? Int32 == AXError.notImplemented.rawValue
                        if available == 0 || !["unsupported", "absent"].contains(state) || notImplemented {
                            stop("children_unavailable")
                            surfaceIssue(
                                "attached surface children unavailable: "
                                    + (failure["detail"] as? String ?? "unknown AX query failure"))
                        }
                    }
                    continue
                }
                let hasIssue = page.issue != nil
                if page.prefix.count < page.total || hasIssue {
                    stop("relation_incomplete")
                    surfaceIssue("attached surface discovery incomplete: child/node budget or changing relation")
                } else {
                    contentEdges[node] = Array(page.targets)
                    if probeLeaves, page.total == 0, let role = contentRoles[node],
                        NativeWindowLeafHints.controls.contains(role)
                    {
                        next.roles[node] = role
                    }
                }
                var peers = AXPeerRead.Page()
                let targets = page.targets
                for position in targets.indices {
                    let child = targets[position]
                    if ProcessInfo.processInfo.systemUptime >= surfaceDeadline {
                        stop("time_budget")
                        surfaceIssue("attached surface discovery incomplete: time budget")
                        break
                    }
                    var supplied: String?
                    if recursive, !roles.hasRole(child), let expected = leafRequests[child] {
                        var packet: CFArray?
                        if let read = self.query.peerQuery {
                            packet = try peers.take(
                                position, from: targets, until: surfaceDeadline, demand: .surface,
                                eligible: { probeEnabled && leafRequests[$0] != nil && !roles.hasRole($0) }, query: read
                            )?.surface
                        }
                        let sample: [String: AXRead<CFTypeRef>]
                        if let packet {
                            timing?.count("surfacePeerPacket")
                            sample = NativeWindowQueryAPI.windowValues(leafKeys, status: .success, raw: packet)
                        } else if probeEnabled {
                            sample = try windowValues(child, leafKeys, leafProbe: true)
                            if sample.isEmpty { probeEnabled = false }
                        } else {
                            sample = [:]
                        }
                        supplied = sample[kAXRoleAttribute]?.value as? String
                        if supplied == expected, let children = sample[kAXChildrenAttribute]?.value as? [AnyObject],
                            children.isEmpty
                        {
                            empty.insert(child)
                        }
                    }
                    let role = readRole(child, stage: "getter.surface.role", root: parent, supplied: supplied) ?? ""
                    if keyboardBoundary && role.isEmpty { surfaceIssue("keyboard surface role unavailable") }
                    contentRoles[child] = role
                    if returnedRoles != nil { returnedRoles![role, default: 0] += 1 }
                    if surfaceRoles.contains(role) {
                        found.append(child)
                    } else if recursive {
                        if role == kAXCellRole, try AXPassiveRowCells.isOffscreen(
                            child, role: role, withinBudget: {
                                try RequestDiagnostics.checkCancellation()
                                return ProcessInfo.processInfo.systemUptime < surfaceDeadline
                            })
                        {
                            stop("offscreen_cell")
                            continue
                        }
                        pending.append(child)
                    }
                }
            }
            if index < pending.count {
                stop("pending_time_or_node_budget")
                surfaceIssue("attached surface discovery incomplete: time/node budget")
            }
            returned = true
            return found
        }
        var inputFrontiers = [(element: AXUIElement, topLevel: Bool)](), frontierCursor = 0
        var inputParents = [(child: AXUIElement, parent: AXUIElement?, known: Bool)]()
        var inputSheets = [AXUIElement]()
        var failedSheetDeclarations = Set<AXUIElement>()
        // Give Swift 6.3 an explicit actor owner for the mutable IDs used by nested lookups.
        @MainActor final class ReportedWindowIDs {
            var entries = [(element: AXUIElement, id: CGWindowID?)]()
        }
        let inputNativeIDs = ReportedWindowIDs()
        var modalHintCursor = 0, absentModalHints = Set<String>(), inactiveModalRelations = Set<String>()
        @MainActor func reportedID(_ element: AXUIElement) -> CGWindowID? {
            inputNativeIDs.entries.first(where: { CFEqual($0.element, element) })?.id
        }
        @MainActor func modalRow(_ hint: ModalHint, _ windows: [Window]) -> Window? {
            if let native = hint.identity.native {
                guard hint.nativePresence == .live else { return nil }
                let matches = windows.filter { reportedID($0.element) == native.id }
                if matches.count > 1 { return nil }
                if let match = matches.first {
                    if let original = hint.identity.element, CFEqual(match.element, original) { return match }
                    // A new proxy can supply facts for the same CG surface,
                    // not for an inner sheet sharing an unknown backing window.
                    guard [kAXWindowRole, "window", "dialog", "panel", "sheet", "popover"].contains(match.kind),
                        let ancestry = inputParents.first(where: { CFEqual($0.child, match.element) }),
                        ancestry.known else { return nil }
                    if let parent = ancestry.parent {
                        guard let id = reportedID(parent), id != native.id else { return nil }
                    }
                    return match
                }
                // The original live AX object may temporarily lack its bridge;
                // an explicit different ID is a conflict, never a replacement.
                guard let original = hint.identity.element else { return nil }
                for window in windows where CFEqual(window.element, original) {
                    if reportedID(window.element) == nil { return window }
                }
                return nil
            }
            guard let original = hint.identity.element else { return nil }
            for window in windows where CFEqual(window.element, original) { return window }
            return nil
        }
        @MainActor func detachedHiddenModal(_ hint: ModalHint, _ windows: [Window]) -> Bool {
            guard hint.nativePresence == .live, hint.nativeOnScreen == false, hint.nativeParentID == 0,
                let native = hint.identity.native, let original = hint.identity.element
            else { return false }
            for window in windows {
                if CFEqual(window.element, original) { return false }
                if reportedID(window.element) == native.id { return false }
            }
            return true
        }
        @MainActor func unresolvedModalHints(_ windows: [Window]) -> Set<String> {
            var unresolved = Set<String>()
            for hint in modalHints {
                let window = hint.identity.window
                if absentModalHints.contains(window) { continue }
                if inactiveModalRelations.contains(window), detachedHiddenModal(hint, windows) { continue }
                if modalRow(hint, windows)?.modal == nil { unresolved.insert(window) }
            }
            return unresolved
        }
        let markInactive: @MainActor (ModalHint, String) -> Void = { hint, proof in
            // This boundary has proved the presentation relation inactive,
            // not the native object's lifetime ended. Retain the query hint;
            // later presentation/attachment must be sampled again.
            let window = hint.identity.window, nativeWindow = hint.identity.native?.id
            inactiveModalRelations.insert(window)
            NativePointerTiming.record("inactiveModalRelation", metadata: {
                ["window": window, "nativeWindow": nativeWindow as Any? ?? NSNull(), "proof": proof]
            })
        }
        func inputParent(_ child: AXUIElement, first: AXUIElement?) throws -> (parent: AXUIElement?, known: Bool) {
            try RequestDiagnostics.checkCancellation()
            var current = first ?? linkedElement(child, kAXParentAttribute), seen = [child]
            for _ in 0..<32 {
                try RequestDiagnostics.checkCancellation()
                guard let node = current, !seen.contains(where: { CFEqual($0, node) }) else { return (nil, false) }
                if CFEqual(node, root) { return (nil, true) }
                seen.append(node)
                let (status, pid) = query.pid(node)
                guard status == .success, pid == app.processIdentifier else { return (nil, false) }
                guard let role = readRole(node) else { return (nil, false) }
                if surfaceRoles.contains(role) { return (node, true) }
                current = linkedElement(node, kAXParentAttribute)
            }
            return (nil, false)
        }
        // A declared AXWindow may itself be another window's accessory.
        // Read it normally. Only independent peers may size each other's first page.
        func independentPeer(_ window: AXUIElement, topLevel: Bool) -> Bool {
            topLevel && (boundInput || pointerBoundary) && contentRoot.map { !CFEqual($0, window) } == true
                && !required.contains(window) && declaredRoots.contains(window)
                && contentRoles[window] == kAXWindowRole && !inputSheets.contains(window)
        }
        // One bounded page per surface; never enqueue ordinary controls here.
        // All candidates' scalars/sheets/parents are sampled before this phase.
        // Every getter shares the original request deadline; there is no renewed
        // per-root tree-discovery clock or operation budget.
        func immediateSurfaces(_ parent: AXUIElement, topLevel: Bool) throws -> [AXUIElement] {
            try timed("phase.inputSurfaceFrontier", root: parent) {
                try RequestDiagnostics.checkCancellation()
                timing?.surfaceRoot = parent
                defer { timing?.surfaceRoot = nil }
                let relation = try surfaceRelations.read(
                    parent, source: "input-surface-frontier", property: kAXChildrenAttribute, limit: 512,
                    preferPeerLength: independentPeer(parent, topLevel: topLevel),
                    withinBudget: { try RequestDiagnostics.checkCancellation(); return true })
                guard case .page(let page) = relation else {
                    if case .failure(let failure) = relation,
                        !["unsupported", "absent"].contains(failure["state"] as? String ?? "")
                    { surfaceIssue("immediate surface relation unavailable") }
                    return []
                }
                if page.prefix.count < page.total || page.issue != nil { surfaceIssue("immediate surface relation incomplete") }
                var found = [AXUIElement]()
                for child in page.targets {
                    try RequestDiagnostics.checkCancellation()
                    let role = readRole(child, stage: "getter.frontier.role", root: parent)
                    if let role, surfaceRoles.contains(role) {
                        found.append(child)
                    }
                }
                return found
            }
        }
        enum Membership { case live, invalid, forwardAbsent, unknown }
        // Only a previously observed modal identity requests this bounded path
        // query. Neither old modality/parent data nor a retained Role proves
        // liveness. Check each current parent edge in its forward relation.
        @MainActor func modalMembership(_ hint: AXUIElement, isSheet: Bool) throws -> Membership {
            var reason = "unknown"
            defer { NativePointerTiming.record("modalMembership", metadata: {
                ["nativeWindow": reportedID(hint) as Any? ?? NSNull(), "reason": reason]
            }) }
            var child = hint, seen = [AXUIElement]()
            for _ in 0..<32 {
                try RequestDiagnostics.checkCancellation()
                guard !self.containsElement(child, in: seen) else { return .unknown }
                seen.append(child)
                let read = queryRead(child, kAXParentAttribute)
                if case .invalid = read, CFEqual(child, hint) { reason = "invalidProxy"; return .invalid }
                guard let raw = read.value, CFGetTypeID(raw) == AXUIElementGetTypeID() else { return .unknown }
                let parent = unsafeDowncast(raw, to: AXUIElement.self)
                let (status, pid) = self.query.pid(parent)
                guard status == .success, pid == app.processIdentifier else { return .unknown }
                let relation = try surfaceRelations.read(
                    parent, source: "observed-modal-membership", property: kAXChildrenAttribute, limit: 512,
                    withinBudget: { try RequestDiagnostics.checkCancellation(); return true })
                guard case .page(let page) = relation else { return .unknown }
                if !self.containsElement(child, in: page.targets) {
                    guard page.prefix.count == page.total, page.issue == nil else { return .unknown }
                    // Sheets need not appear in ordinary children. Only a
                    // previously observed sheet and a failed declaration on
                    // this exact parent need one live retry before dismissal.
                    var declared: Bool? = false
                    if isSheet, CFEqual(child, hint), failedSheetDeclarations.contains(parent) {
                        try RequestDiagnostics.checkCancellation()
                        switch queryRead(parent, "AXSheets") {
                        case .value(let raw):
                            let retry = AXAccess.typedElements(raw)
                            if self.containsElement(child, in: retry.elements) { declared = true }
                            else if !retry.complete { declared = nil }
                        case .unsupported, .unavailable(.noValue): break
                        default: declared = nil
                        }
                    }
                    // Absence from an old parent is not absence after a
                    // concurrent reparent. Keep that transition unknown.
                    try RequestDiagnostics.checkCancellation()
                    let current = queryRead(child, kAXParentAttribute)
                    if case .invalid = current, CFEqual(child, hint) { reason = "invalidProxy"; return .invalid }
                    guard let raw = current.value, CFGetTypeID(raw) == AXUIElementGetTypeID(),
                        CFEqual(raw, parent) else { return .unknown }
                    guard let declared else { return .unknown }
                    if !declared { reason = "forwardAbsent"; return .forwardAbsent }
                    inputSheets.append(child)
                    owners.append((child, parent))
                }
                if CFEqual(parent, root) { reason = "live"; return .live }
                for window in result where CFEqual(window.element, parent) { reason = "live"; return .live }
                child = parent
            }
            return .unknown
        }
        var cursor = 0
        func exploreScope(of element: AXUIElement, firstParent: AXUIElement? = nil) throws -> SurfaceScan {
            var topLevel = false
            let recursive = try timed("phase.recursiveAncestry", root: element) {
                try contentRoot.map { selected in
                    try NativeWindowBoundary.exploreContents(
                        of: element, root: selected, same: { CFEqual($0, $1) },
                        parent: { node in
                            try RequestDiagnostics.checkCancellation()
                            guard CFEqual(element, node) else { return linkedElement(node, kAXParentAttribute) }
                            let parent = firstParent ?? linkedElement(node, kAXParentAttribute)
                            if let parent { topLevel = CFEqual(parent, root) }
                            return parent
                        },
                        isApplication: { node in
                            let (status, pid) = query.pid(node)
                            return status == .success && pid == app.processIdentifier
                                && (CFEqual(node, root) || readRole(node) == kAXApplicationRole)
                        })
                } ?? true
            }
            if recursive { return .recursive }
            return independentPeer(element, topLevel: topLevel) ? .peer : .direct
        }
        // Keep the native window ID between the modal declaration and the
        // live surface links. Either side can retire a proxy or attach a sheet.
        let pointerRole = [kAXRoleAttribute, kAXModalAttribute]
        let pointerLinks = ["AXSheets", kAXParentAttribute]
        let rowFields = boundInput ? [kAXModalAttribute, "AXSheets"]
            : [kAXSubroleAttribute, kAXTitleAttribute, kAXModalAttribute, "AXSheets"]
        let otherRootFields = [kAXRoleAttribute, kAXModalAttribute, "AXSheets", kAXParentAttribute]
        var batchRows = batch != nil
        while cursor < candidates.count || frontierCursor < inputFrontiers.count || modalHintCursor < modalHints.count {
            if cursor == candidates.count, frontierCursor < inputFrontiers.count {
                let (parent, topLevel) = inputFrontiers[frontierCursor]
                frontierCursor += 1
                let children: [AXUIElement]
                if discoverRequired { children = try nestedSurfaces(parent, .recursive) }
                else if keyboardBoundary {
                    // Deep AX-only modals can block keyboard input even while
                    // the old field retains focus and CG has no new window.
                    children = try nestedSurfaces(parent, exploreScope(of: parent))
                } else { children = try immediateSurfaces(parent, topLevel: topLevel) }
                for child in children {
                    owners.append((child, parent))
                    candidates.append(child)
                }
                continue
            }
            if cursor == candidates.count {
                try RequestDiagnostics.checkCancellation()
                let hint = modalHints[modalHintCursor]
                modalHintCursor += 1
                if hint.nativePresence == .ended { absentModalHints.insert(hint.identity.window); continue }
                if hint.identity.native != nil && hint.nativePresence != .live { continue }
                if modalRow(hint, result) != nil { continue }
                let detachedHidden = detachedHiddenModal(hint, result)
                // Pixel discovery does not inspect an anchor control's child
                // relation to rediscover a deeply attached historical modal.
                // For an ordered-out and detached physical window, check the
                // exact retained proxy for invalidation. Some providers
                // retain a native window after replacing its modal dialog.
                if projection == .visualCatalogue && !detachedHidden { continue }
                guard let element = hint.identity.element else { continue }
                let read = queryRead(element, kAXModalAttribute)
                NativePointerTiming.record("retainedModalAXRead", metadata: {
                    let status: String
                    switch read {
                    case .value: status = "value"
                    case .invalid: status = "invalid"
                    case .unsupported: status = "unsupported"
                    case .unavailable(let error): status = "unavailable:\(error.rawValue)"
                    }
                    return ["window": hint.identity.window, "nativeWindow": hint.identity.native?.id as Any? ?? NSNull(),
                            "status": status, "modal": read.value as? Bool as Any? ?? NSNull()]
                })
                if case .invalid = read {
                    if hint.identity.native == nil { absentModalHints.insert(hint.identity.window) }
                    else if detachedHidden { markInactive(hint, "exactAXInvalid") }
                    continue
                }
                if projection == .visualCatalogue { continue }
                if hint.identity.native == nil && read.value as? Bool == false {
                    absentModalHints.insert(hint.identity.window); continue
                }
                if let native = hint.identity.native, let id = query.nativeID(element), id != native.id { continue }
                switch try modalMembership(element, isSheet: hint.identity.isSheet) {
                case .live: candidates.append(element)
                case .invalid:
                    if hint.identity.native == nil { absentModalHints.insert(hint.identity.window) }
                    else if detachedHidden { markInactive(hint, "exactAXInvalid") }
                case .forwardAbsent:
                    if hint.identity.native == nil { absentModalHints.insert(hint.identity.window) }
                    // Forward membership can prove a sheet detached from its
                    // owner. A standalone modal requires exact invalidation.
                    else if hint.identity.isSheet, detachedHidden { markInactive(hint, "forwardAbsent") }
                case .unknown: break
                }
                continue
            }
            try RequestDiagnostics.checkCancellation()
            let candidate = candidates[cursor]
            // Presenter reconciliation can compare ordinary window contents.
            // Visual discovery keeps the declared identity; uncertain native
            // correspondence remains an explicit native-only/AX-only row.
            let element = projection == .visualCatalogue ? candidate : timed("helper.presentedWindow", root: candidate) {
                query.presentedWindow(candidate, app.processIdentifier, timing, roles)
            }
            cursor += 1
            let collected = result.contains { CFEqual($0.element, element) }
            // Input boundary facts were collected when this same presented
            // object was admitted. Focus, sheet and parent candidates may all
            // supply it again during this one synchronous collection.
            if projection == .inputBoundary && collected { continue }
            let (pidStatus, pid) = query.pid(element)
            guard pidStatus == .success, pid == app.processIdentifier else {
                if keyboardBoundary { issue("keyboard surface candidate owner unavailable", .roots) }
                continue
            }
            // Only other declared roots can share their role this way.
            // A captured input keeps ownership separate until after the
            // native ID. Its selected window and later checks stay live.
            let other = batchRows && (boundInput || (pointerBoundary && !roles.hasRole(element)))
                && !collected && declaredRoots.contains(element)
                && contentRoot.map { !CFEqual($0, element) } == true
            var priorSheets = [AXUIElement]()
            var partialDeclaration = false
            func rowValues(_ fields: [String]) throws -> [String: AXRead<CFTypeRef>] {
                try windowValues(element, fields) { partial in
                    guard purpose != .observation else { return }
                    partialDeclaration = true
                    for child in partial where !priorSheets.contains(child) { priorSheets.append(child) }
                }
            }
            var row = other ? try rowValues(pointerBoundary ? pointerRole : otherRootFields) : nil
            // A role fallback can observe a newly attached sheet. Read the
            // original boundary fields after it, using singles on a failed batch.
            var priorModal: Bool?
            if let packet = row, packet[kAXRoleAttribute] == nil {
                // A failed retry does not clear a positive boundary on this
                // exact root. Never reuse an old parent or infer its absence.
                if packet[kAXModalAttribute]?.value as? Bool == true { priorModal = true }
                priorSheets = AXAccess.completeElements(packet["AXSheets"]?.value) ?? priorSheets
                row = packet.count > 1 ? nil : [:]
            }
            let reportedRole = readRole(element, supplied: row?[kAXRoleAttribute]?.value as? String)
            if keyboardBoundary && reportedRole == nil { issue("keyboard surface candidate role unavailable", .roots) }
            // Input candidates already come from native declarations/hints or
            // confirmed surface edges. A failed optional role must not erase a
            // positive AXModal or AXSheets fact on that exact candidate.
            let role = reportedRole ?? ""
            contentRoles[element] = role
            let admitted = projection != .catalogue
                || (reportedRole != nil && (surfaceRoles.contains(role) || declaredRoots.contains(element)))
            // A direct AXSheets edge from a live owner identifies this exact
            // child even when its role is missing. Never infer one from focus.
            let recoveredSheet = !admitted && purpose != .observation && (role.isEmpty || role == kAXUnknownRole)
                && (inputSheets.contains(element) || partialSheets.contains { CFEqual($0.child, element) })
            guard !collected && (admitted || recoveredSheet) else { continue }
            timing?.root(element, role: reportedRole, selected: contentRoot.map { CFEqual($0, element) })
            let values = try row ?? (batchRows && !pointerBoundary ? rowValues(rowFields) : [:])
            // Only an attempted batch can retire batching for this collection.
            if !pointerBoundary || row != nil { batchRows = values.count > 1 }
            let metadataFallback = purpose == .menuInputValidation
                && (values[kAXSubroleAttribute] == nil || values[kAXTitleAttribute] == nil)
            let inputFallback = projection == .catalogue && purpose != .observation
                && (metadataFallback || values[kAXModalAttribute] == nil)
            func property(_ key: String) -> CFTypeRef? {
                if let field = values[key] {
                    // A menu validation can issue a scalar title or subrole
                    // getter before consuming an earlier modal slot.
                    if metadataFallback, key == kAXModalAttribute, let live = attribute(element, key),
                        CFGetTypeID(live) == CFBooleanGetTypeID()
                    { return live }
                    return field.value
                }
                return attribute(element, key)
            }
            if projection == .inputBoundary {
                let read = values[kAXModalAttribute] ?? queryRead(element, kAXModalAttribute)
                // Invalid proxies can remain in a provider's declaration.
                // Drop that row, not the separate retained CG identity.
                if case .invalid = read {
                    if keyboardBoundary { issue("keyboard surface candidate invalidated", .roots) }
                    continue
                }
                if keyboardBoundary, case .unavailable(let error) = read, error != .noValue {
                    issue("keyboard surface modality unavailable", .roots)
                }
                let modal = read.value.flatMap { CFGetTypeID($0) == CFBooleanGetTypeID() ? $0 as? Bool : nil } ?? priorModal
                let ref = registry.reference(
                    for: Identity(pid: pid, launched: app.launchDate, element: element, incarnation: incarnation))
                result.append(
                    Window(
                        ref: ref, title: "", element: element,
                        kind: role == kAXSheetRole ? "sheet" : role == "AXPopover" ? "popover" : role.isEmpty ? "unknown" : role,
                        modal: modal))
            } else {
                // Some providers declare an inline editor/control as a window
                // root. Preserve its identity and boundary facts, without
                // asking that control for presentation/body metadata.
                let classify = projection != .visualCatalogue || surfaceRoles.contains(role)
                let presentation = classify && !boundInput
                let subrole = presentation ? property(kAXSubroleAttribute) as? String ?? "" : ""
                let title = presentation ? property(kAXTitleAttribute) as? String ?? "" : ""
                // An absent role does not imply modality. Require a Boolean
                // on this child, including a positive slot from this same row.
                let modal = property(kAXModalAttribute).flatMap { value -> Bool? in
                    // Swift bridges numeric zero and one to Bool. Scalar input
                    // checks require the same CFBoolean as the original batch.
                    if purpose != .observation && CFGetTypeID(value) != CFBooleanGetTypeID() { return nil }
                    return value as? Bool
                } ?? priorModal
                if recoveredSheet && modal == nil { continue }
                let kind =
                    !classify ? "unknown" : role == "AXPopover"
                    ? "popover"
                    : (role == kAXSheetRole || recoveredSheet)
                        ? "sheet"
                        : ["AXDialog", "AXSystemDialog"].contains(subrole)
                            ? "dialog"
                            : ["AXFloatingWindow", "AXSystemFloatingWindow"].contains(subrole) ? "panel" : "window"
                result.append(
                    Window(
                        ref: registry.reference(
                            for: Identity(
                                pid: pid, launched: app.launchDate, element: element, incarnation: incarnation)),
                        title: title, element: element,
                        kind: kind, modal: modal,
                        contentKind: role == kAXApplicationRole ? "application" : role == kAXMenuRole ? "menu"
                            : role == kAXSheetRole || subrole == kAXStandardWindowSubrole ? "window" : "unknown",
                        contentEvidence: role == kAXApplicationRole || role == kAXMenuRole || role == kAXSheetRole || subrole == kAXStandardWindowSubrole
                            ? "AXRole" : "unclassified"))
            }
            if let timing, let item = result.last { timing.root(item.element, ref: item.ref) }
            if projection == .inputBoundary || projection == .visualCatalogue {
                try RequestDiagnostics.checkCancellation()
                let nativeID = timed("getter.hint.nativeID", root: element) { query.nativeID(element) }
                inputNativeIDs.entries.append((element, nativeID))
                timing?.root(element, nativeID: nativeID)
            }
            // Sheets are often absent from AXWindows. Explicit native ownership
            // is retained; title, screen position and current focus prove no owner.
            let sheets: [AXUIElement]
            let links = pointerBoundary && batchRows ? try rowValues(pointerLinks) : [:]
            if pointerBoundary { batchRows = links.count == pointerLinks.count }
            var declared = values["AXSheets"]
            if inputFallback, declared != nil {
                // A missing list cannot clear a prior declaration. The
                // catalogue can recover individual links from a partial list.
                try RequestDiagnostics.checkCancellation()
                let live = queryRead(element, "AXSheets")
                if live.value != nil { declared = live }
            }
            if projection != .catalogue {
                let read = links["AXSheets"] ?? queryRead(element, "AXSheets")
                NativePointerTiming.record("windowSheetsDeclaration", metadata: {
                    let status: String
                    switch read {
                    case .value: status = "value"
                    case .invalid: status = "invalid"
                    case .unsupported: status = "unsupported"
                    case .unavailable(let error): status = "unavailable:\(error.rawValue)"
                    }
                    let values = read.value.flatMap { AXAccess.completeElements($0) }
                    return ["nativeWindow": reportedID(element) as Any? ?? NSNull(), "status": status,
                            "completeCount": values?.count as Any? ?? NSNull(), "projection": String(describing: projection)]
                })
                switch read {
                case .value(let raw):
                    let decoded = AXAccess.typedElements(raw)
                    partialDeclaration = !decoded.complete
                    if !decoded.complete {
                        if !modalHints.isEmpty { failedSheetDeclarations.insert(element) }
                        issue("AXSheets malformed", .roots)
                    }
                    // Input still validates the owner of each candidate. A bad
                    // sibling slot must not hide a positive sheet declaration.
                    if decoded.complete { sheets = decoded.elements }
                    else if projection == .inputBoundary {
                        sheets = decoded.elements + priorSheets.filter { !decoded.elements.contains($0) }
                    } else { sheets = priorSheets }
                case .unsupported, .unavailable(.noValue): sheets = priorSheets
                default:
                    if !modalHints.isEmpty { failedSheetDeclarations.insert(element) }
                    issue("AXSheets unavailable", .roots)
                    sheets = priorSheets
                }
            } else if let raw = declared?.value ?? property("AXSheets") {
                let decoded = AXAccess.typedElements(raw)
                partialDeclaration = purpose != .observation && !decoded.complete
                if decoded.complete {
                    sheets = decoded.elements
                } else {
                    issue("AXSheets malformed", .roots)
                    let previous = AXAccess.completeElements(values["AXSheets"]?.value) ?? priorSheets
                    sheets = decoded.elements + previous.filter { !decoded.elements.contains($0) }
                }
            } else { sheets = priorSheets }
            for child in sheets {
                if partialDeclaration {
                    partialSheets.append((child, element))
                } else {
                    if projection != .catalogue || purpose != .observation { inputSheets.append(child) }
                    owners.append((child, element))
                }
                candidates.append(child)
            }
            if projection == .inputBoundary || projection == .visualCatalogue {
                // A missing scalar can trigger a getter before the parent walk.
                // Keep the original fresh link after any such fallback.
                let first = links.count == pointerLinks.count
                    ? links[kAXParentAttribute]?.value.map { unsafeDowncast($0, to: AXUIElement.self) } : nil
                let parent = try inputParent(element, first: first)
                inputParents.append((element, parent.parent, parent.known))
                if let parent = parent.parent { candidates.append(parent) }
                if projection == .inputBoundary || surfaceRoles.contains(role)
                    || inputSheets.contains(where: { CFEqual($0, element) })
                { inputFrontiers.append((element, parent.known && parent.parent == nil)) }
                continue
            }
            // Foreground observation collects nested UI (including inline popovers) in
            // the viewport pass. Keep declared windows, focus ancestors, AXSheets,
            // direct attachments and native surfaces here without walking the body twice.
            // Input validation may
            // exclude only contents proven outside its interaction range;
            // AXWindows, focus ancestors, AXSheets and immediate surface
            // children are always live. In particular, this keeps global
            // modals and all ancestor sheets without walking their file lists
            // again before each character sent to a nested Go To sheet.
            // An intervening fallback getter can outlive this ownership
            // sample. Re-read it before excluding any descendant content.
            let first = row?.count == otherRootFields.count
                ? row?[kAXParentAttribute]?.value.map { unsafeDowncast($0, to: AXUIElement.self) } : nil
            let scan: SurfaceScan = try foreground ? .direct : exploreScope(of: element, firstParent: first)
            for child in try nestedSurfaces(element, scan) {
                owners.append((child, element))
                candidates.append(child)
            }
        }
        // The retained object is only a pruning hint. A popover may be
        // reachable solely through an anchor inside an excluded ancestor.
        // Rediscover it through live child edges before declaring it closed;
        // never authorize input from the retained object alone.
        if projection == .inputBoundary, expandMissingRequired, !discoverRequired,
            (required + (contentRoot.map { [$0] } ?? [])).contains(where: { expected in
                !result.contains(where: { CFEqual($0.element, expected) })
            })
        {
            // Only a missing required bound surface needs content discovery.
            // Retention or a successful role getter alone cannot prove its live
            // attachment. Expand the same collector once under the same request.
            timing?.count("requiredSurfaceDiscoveryFallback")
            guard case .inputBoundary(let expanded) = try collectWindows(
                app, nativeWindows: nativeWindows, purpose: purpose, projection: .inputBoundary,
                reportIssue: reportIssue, parentQuery: timing?.id,
                required: required + (contentRoot.map { [$0] } ?? []), modalHints: modalHints,
                discoverRequired: true)
            else { preconditionFailure("required-surface fallback lost its typed boundary") }
            outcome = "returned"
            return .inputBoundary(expanded)
        }
        if projection != .inputBoundary, let contentRoot, !result.contains(where: { CFEqual($0.element, contentRoot) }) {
            timing?.count("contentRootMissingFallback")
            let fallback = try timed("phase.fullDiscoveryFallback") {
                try collectWindows(
                    app, nativeWindows: nativeWindows, purpose: purpose, projection: projection,
                    reportIssue: reportIssue, parentQuery: timing?.id)
            }
            outcome = "returned"
            return fallback
        }
        for index in result.indices {
            try RequestDiagnostics.checkCancellation()
            let item = result[index]
            let forward = owners.filter { CFEqual($0.child, item.element) }.map(\.parent)
            var parent = forward.first
            // A partial AXSheets list can discover a sheet but cannot invent
            // modality or reparent a declared peer. Prefer a live reverse edge,
            // including an explicit application parent, over this fallback.
            var partialOwner: AXUIElement?
            if parent == nil, !partialSheets.isEmpty {
                let role = contentRoles[item.element] ?? ""
                let missingRole = role.isEmpty || role == kAXUnknownRole
                if item.kind == "sheet" || (item.modal == true && (missingRole || !declaredRoots.contains(item.element))) {
                    partialOwner = partialSheets.first { CFEqual($0.child, item.element) }?.parent
                }
            }
            if projection == .inputBoundary || projection == .visualCatalogue {
                if inputSheets.contains(where: { CFEqual($0, item.element) }) { result[index].kind = "sheet" }
                if let parent, forward.dropFirst().contains(where: { !CFEqual($0, parent) }) {
                    result[index].parentUnknown = true
                }
                let actual = inputParents.first { CFEqual($0.child, item.element) }
                if actual?.known != true, parent == nil { parent = partialOwner }
                if projection == .visualCatalogue, actual?.known == true, actual?.parent == nil, parent == nil {
                    result[index].applicationParent = true
                }
                if let forward = parent, let actual = actual?.parent, !CFEqual(forward, actual) {
                    result[index].parentUnknown = true
                } else if parent == nil {
                    parent = actual?.parent
                    result[index].parentUnknown = result[index].parentUnknown || actual?.known != true
                }
            }
            if projection != .inputBoundary && projection != .visualCatalogue, parent == nil, let raw = attribute(item.element, kAXParentAttribute),
                CFGetTypeID(raw) == AXUIElementGetTypeID()
            {
                parent = unsafeDowncast(raw, to: AXUIElement.self)
            }
            if projection == .catalogue, parent == nil { parent = partialOwner }
            if let parent,
                let owner = result.first(where: { !CFEqual($0.element, item.element) && CFEqual($0.element, parent) })
            {
                result[index].parent = owner.ref
                if let partialOwner, CFEqual(partialOwner, owner.element) { result[index].kind = "sheet" }
                // AXSheet is the native document-modal role; an explicit false
                // or unavailable owner is never changed into application-wide modality.
                if result[index].kind == "sheet" && item.modal == nil { result[index].modal = true }
            } else if (projection == .inputBoundary || projection == .visualCatalogue), parent != nil {
                result[index].parentUnknown = true
            }
        }
        if projection == .inputBoundary {
            // Native parent supplementation needs exact IDs, not titles,
            // document URIs or file/control contents. Keep one-to-one identity.
            let ids = result.map { reportedID($0.element) }
            var refs = [String: String]()
            for index in result.indices {
                guard let id = ids[index], ids.filter({ $0 == id }).count == 1,
                    let native = nativeWindows.first(where: { $0.mapping.id == id && $0.process.pid == app.processIdentifier })
                else { continue }
                refs[result[index].ref] = registry.windowReference(native, element: result[index].element)
                result[index].nativeID = id
            }
            for index in result.indices {
                result[index].ref = refs[result[index].ref] ?? result[index].ref
                result[index].parent = result[index].parent.map { refs[$0] ?? $0 }
            }
            let relations = windowParents(result, native: nativeWindows, pid: app.processIdentifier)
            for index in result.indices {
                let previous = result[index].parent
                result[index].parent = relations.parents[result[index].ref]
                // An exact native parent can resolve absent AX ancestry. A
                // conflicting live forward/native relationship stays unknown.
                result[index].parentUnknown = relations.unresolved.contains(result[index].ref)
                    || (result[index].parentUnknown && (previous != nil || result[index].parent == nil))
            }
            if let timing {
                for item in result { timing.root(item.element, ref: item.ref, nativeID: item.nativeID) }
            }
            outcome = "returned"
            return .inputBoundary(.init(windows: result, issue: boundaryIssue, expandedRequiredSurface: discoverRequired,
                                        unresolvedModalHints: unresolvedModalHints(result), parentEvidence: relations))
        }
        // One-to-one native matches may share identity. Multiple exact AX
        // sources keep their own objects and share only physical capture facts.
        // Same-title/overlapping windows and parent/sheet identities do not merge.
        var remapped = [String: String]()
        var exactNativeIDs = [String: CGWindowID]()
        var sharedNativeHosts = [String: String]()
        // Catalogue matching uses an exact ID without any position, size or
        // title. A missing ID still needs the full hint and its public-data
        // fallback. Capture and input geometry always use their own live reads.
        let hints: [WindowSelection.Hint?] = try result.map { item in
            try RequestDiagnostics.checkCancellation()
            if projection == .visualCatalogue {
                if let id = reportedID(item.element) { return .init(frame: nil, title: "", id: id) }
                if item.kind == "unknown" { return nil }
            } else if let id = timed("getter.hint.nativeID", root: item.element, { query.nativeID(item.element) }) {
                timing?.root(item.element, nativeID: id)
                return .init(frame: nil, title: "", id: id)
            }
            return timed("helper.nativeHint", root: item.element) {
                query.hint(item.element, timing)
            }
        }
        let matchesByWindow = hints.map { raw -> [NativeWindows.Window] in
            guard let hint = raw else { return [] }
            return nativeWindows.filter {
                $0.process.pid == app.processIdentifier
                    && WindowSelection.identifies(
                        .init(
                            id: $0.mapping.id, frame: $0.mapping.frame, title: $0.mapping.title ?? "",
                            visible: $0.onScreen), hint: hint)
            }
        }
        lazy var declaredWindows = declaredRoots.filter { element in
            let role = contentRoles[element]
            return role == kAXWindowRole || role == kAXSheetRole
        }
        for (index, item) in result.enumerated() {
            let matches = matchesByWindow[index]
            if matches.count == 1, let native = matches.first,
                matchesByWindow.filter({ $0.contains { $0.mapping.id == native.mapping.id } }).count == 1
            {
                remapped[item.ref] = registry.windowReference(native, element: item.element)
                if hints[index]?.id == native.mapping.id, let ref = remapped[item.ref] {
                    exactNativeIDs[ref] = native.mapping.id
                }
            } else if matches.count == 1, let native = matches.first, hints[index]?.id == native.mapping.id {
                // Distinct AX roots can expose different contents of the same
                // exact physical window. A declaration or observed containment
                // can identify its window root. Otherwise only the image is shared.
                let peers = result.indices.filter { hints[$0]?.id == native.mapping.id }.map { result[$0] }
                let source = Self.sharedWindowHost(peers, declaredWindows: declaredWindows)
                let host = registry.windowReference(native, element: source?.element)
                if let source, CFEqual(source.element, item.element) { remapped[item.ref] = host }
                else { sharedNativeHosts[item.ref] = host }
                exactNativeIDs[remapped[item.ref] ?? item.ref] = native.mapping.id
            } else if matches.isEmpty, let id = hints[index]?.id, let process,
                hints.filter({ $0?.id == id }).count == 1
            {
                // The onscreen projection was sampled before this AX root.
                // A reappearing popup can already report its exact physical
                // ID while that earlier projection still omits it. Rejoin its
                // already-proven identity rather than publish an AX-only ref
                // that would disappear when the next native list arrives.
                // This is not native presence/parent/input evidence: only a
                // current native match above enters exactNativeIDs.
                remapped[item.ref] = registry.knownWindowReference(
                    nativeID: id, process: process, owner: app, element: item.element)
            }
        }
        try RequestDiagnostics.checkCancellation()
        var mapped = result.map { item in
            Window(
                ref: remapped[item.ref] ?? item.ref, title: item.title, element: item.element, kind: item.kind,
                parent: item.parent.map { remapped[$0] ?? $0 },
                parentUnknown: item.parentUnknown, applicationParent: item.applicationParent,
                applicationDeclared: declaredRoots.contains(item.element),
                nativeID: exactNativeIDs[remapped[item.ref] ?? item.ref], modal: item.modal,
                contentKind: sharedNativeHosts[item.ref] == nil ? item.contentKind : "unknown",
                contentHost: sharedNativeHosts[item.ref],
                contentEvidence: sharedNativeHosts[item.ref] == nil ? item.contentEvidence : "nativeWindowID")
        }
        // A native child (including system sharing controls) may report the
        // application as AXParent. Keep it visible, but do not invent another
        // independent document. Only exact, same-process native IDs qualify.
        let relations = windowParents(mapped, native: nativeWindows, pid: app.processIdentifier)
        for index in mapped.indices {
            mapped[index].parent = relations.parents[mapped[index].ref]
            mapped[index].parentUnknown = relations.unresolved.contains(mapped[index].ref)
                || (projection == .visualCatalogue && mapped[index].parentUnknown)
        }
        if !relations.unresolved.isEmpty { issue("some native window parent relationships could not be confirmed", .roots) }
        // Reuse child edges already collected for discovery. A separate AX
        // dialog sharing the opener's exact list is content of that control,
        // even when its reverse parent is AXApplication or AXWindow is absent.
        // No additional tree traversal is added to visual/input projections.
        if projection == .catalogue {
            func sampledRole(_ node: AXUIElement) -> String? {
                contentRoles[node]
            }
            func sampledChildren(_ node: AXUIElement) -> [AXUIElement]? {
                contentEdges[node]
            }
            for index in mapped.indices {
                let item = mapped[index]
                if item.modal == true {
                    mapped[index].contentKind = "window"
                    if item.contentHost == nil { mapped[index].contentEvidence = "AXModal" }
                    continue
                }
                let content = NativeContentRelations.menuContent(
                    in: item.element, role: sampledRole, children: sampledChildren)
                if let content, let host = NativeContentRelations.host(
                    content: content, excluding: item.element, roots: mapped.map(\.element),
                    same: { CFEqual($0, $1) }, role: sampledRole, children: sampledChildren
                ), let owner = mapped.first(where: { CFEqual($0.element, host) }) {
                    mapped[index].contentKind = "menu"
                    mapped[index].contentHost = owner.ref
                    mapped[index].contentEvidence = "AXChildren"
                    mapped[index].contentElement = content
                } else if item.kind == "popover", let parent = item.parent {
                    mapped[index].contentKind = "popup"
                    mapped[index].contentHost = parent
                    mapped[index].contentEvidence = "attachedSurface"
                }
            }
        }
        if projection == .visualCatalogue, !unresolvedModalHints(result).isEmpty {
            issue("previously observed modal identity could not be revalidated; input still requires a fresh boundary check", .roots)
        }
        if !boundInput {
            // Identical titles are insufficient for choosing a newly opened file.
            // Preserve each exact window's own native URI, without inspecting its
            // contents, guessing from a parent or querying unrelated unique titles.
            let titleCounts = Dictionary(grouping: mapped, by: \.title).mapValues(\.count)
            let documentDeadline = ProcessInfo.processInfo.systemUptime + 0.2
            for index in mapped.indices where (titleCounts[mapped[index].title] ?? 0) > 1 {
                try RequestDiagnostics.checkCancellation()
                if projection == .visualCatalogue, mapped[index].kind == "unknown" { continue }
                guard ProcessInfo.processInfo.systemUptime < documentDeadline else { break }
                if let raw = attribute(mapped[index].element, kAXDocumentAttribute),
                    let value = (raw as? String) ?? (raw as? URL)?.absoluteString, !value.isEmpty
                {
                    mapped[index].document = value
                }
            }
        }
        if let timing {
            for item in mapped { timing.root(item.element, ref: item.ref, nativeID: item.nativeID) }
        }
        // An absent children attribute need not invalidate a window list. It
        // cannot attest to the absence of a later embedded dialog, though.
        if let response, !boundInput, projection == .catalogue, let process, boundaryIssue == nil,
            let window = mapped.first(where: { $0.ref == response.window }),
            !contentRoles.values.contains(where: { $0.isEmpty || $0 == kAXUnknownRole }),
            mapped.allSatisfy({ scanned.contains($0.element) }),
            let display = try NativeResponseEvidence.display(
                window.element, children: contentEdges,
                otherWindows: Set(mapped.map(\.element)).subtracting([window.element]), until: surfaceDeadline,
                query: query)
        {
            response.publish(
                .init(
                    process: process, roots: mapped.map(\.element), focus: focusPath, roles: contentRoles,
                    children: contentEdges, display: display))
        }
        outcome = "returned"
        return .catalogue(mapped)
    }

    func windowParents(_ windows: [Window], native: [NativeWindows.Window], pid: pid_t) -> NativeWindowParents.Result {
        var facts = windows.map {
            NativeWindowParents.Window(ref: $0.ref, pid: pid, id: $0.nativeID, parent: $0.parent)
        }
        let axRefs = Set(windows.map(\.ref))
        var parents = [CGWindowID: CGWindowID]()
        for window in native {
            let ref = registry.windowReference(window)
            if !axRefs.contains(ref) {
                facts.append(.init(ref: ref, pid: window.process.pid, id: window.mapping.id, parent: nil))
            }
            if let parent = window.parentID { parents[window.mapping.id] = parent }
        }
        return NativeWindowParents.supplement(facts, native: parents)
    }
}
