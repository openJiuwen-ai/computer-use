// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A foreground sample owns its AX proxies until all its workers have joined. Workers read
/// distinct objects. Only the main actor walks relations and publishes session identities.
enum VisibleWindow {
    private struct InvalidatedDescendant: Error {}

    // A live table can replace its rows between reading the parent and sampling a cell.
    // Re-enumerate from the same window, never retry the defunct proxy or publish its siblings
    // as a complete result. A second invalidation leaves the ordinary collector in charge.
    @MainActor static func collect<T>(until deadline: TimeInterval, _ attempt: () throws -> T?) throws -> T? {
        for pass in 0...1 {
            do {
                return try attempt()
            } catch is InvalidatedDescendant {
                try RequestDiagnostics.checkCancellation()
                guard pass == 0, ProcessInfo.processInfo.systemUptime < deadline else { return nil }
            }
        }
        return nil
    }

    struct Scope {
        let viewport: CGRect
        let displays: [CGRect]

        func intersects(_ frame: CGRect?) -> Bool {
            // Empty frames and layout-only parents do not prove that descendants are hidden.
            guard let frame, !frame.isEmpty else { return true }
            let part = frame.intersection(viewport)
            return !part.isEmpty && displays.contains { $0.intersects(part) }
        }

        func childScope(role: String, frame: CGRect?) -> Scope {
            guard role == "AXWindow" || role == "AXScrollArea", let frame, !frame.isEmpty else { return self }
            return .init(viewport: viewport.intersection(frame), displays: displays)
        }
    }

    static func focusIndex<T: Equatable>(_ group: [T], focused: T?) -> Int? {
        focused.flatMap { group.firstIndex(of: $0) }
    }

    // Only the automatic reply to an input can omit secondary list chrome.
    // Keep every ancestor of the focused outline, even in a nested list.
    static func outlinePath<T: Hashable>(
        root: T, focused: T?, role: (T) throws -> String?, parent: (T) throws -> T?
    ) rethrows -> Set<T> {
        guard let focused, try role(focused) == kAXOutlineRole else { return [] }
        var current = focused, path = Set<T>()
        while current != root {
            guard path.count < 12, path.insert(current).inserted,
                let next = try parent(current) else { return [] }
            current = next
        }
        return path
    }

    static func secondaryBranch<T: Hashable>(role: String, node: T, outlinePath: Set<T>) -> Bool {
        !outlinePath.isEmpty && !outlinePath.contains(node)
            && (role == kAXOutlineRole || role == kAXToolbarRole || role == kAXScrollBarRole)
    }

    static func foregroundCount(
        _ count: Int, unselectedOutlineRow: Bool = false, lookup: Bool = false, isGenericLeaf: (Int) throws -> Bool
    ) rethrows -> Int {
        // An exact name must be unique beyond the sampled annotation or cell prefix.
        if lookup { return count }
        // In a large outline keep the leading cell on every visible row.
        // Selected rows, short outlines and ordinary tables keep all columns.
        if unselectedOutlineRow && count >= 4 { return 1 }
        // Repeated annotations can vastly outnumber the rest of the window.
        // Only shorten a branch whose probes suggest generic leaves.
        // Keep a contiguous page with its real total and explicit truncation.
        guard count >= 96 else { return count }
        for index in [0, count / 2, count - 1] where try !isGenericLeaf(index) { return count }
        return 5
    }

    static func tableChildren<T: Hashable>(_ children: [T], visible: [T], rows: [T], columns: [T], header: T?) -> [T] {
        guard !visible.isEmpty, visible.count < rows.count else { return children }
        let all = Set(rows)
        guard visible.allSatisfy(all.contains) else { return children }
        let indexed = all.union(columns)
        var result = children.filter { !indexed.contains($0) }
        if let header, !result.contains(header) { result.append(header) }
        return result + visible
    }

    /// A failed AX read cannot certify a leaf. AppKit commonly returns an
    /// unsupported attribute or no value for an actual leaf.
    static func childArray(_ value: AnyObject) -> [AXUIElement]? {
        if CFGetTypeID(value) == CFArrayGetTypeID() { return AXAccess.completeElements(value) }
        guard CFGetTypeID(value) == AXValueGetTypeID() else { return nil }
        let raw = unsafeDowncast(value, to: AXValue.self)
        var error = AXError.success
        guard AXValueGetType(raw) == .axError, AXValueGetValue(raw, .axError, &error),
            error == .attributeUnsupported || error == .noValue || error == .notImplemented else { return nil }
        return []
    }

    final class Slot: @unchecked Sendable {
        let element: AXUIElement
        let parent: Int?
        let scope: Scope
        let inLargeOutline: Bool
        let inWeb: Bool
        let web: VisibleWebArea?
        var raw: CFArray?
        var status: AXError = .failure

        init(_ element: AXUIElement, parent: Int?, scope: Scope, inLargeOutline: Bool = false,
             web: VisibleWebArea? = nil, inWeb: Bool = false) {
            self.inWeb = inWeb
            self.inLargeOutline = inLargeOutline
            self.web = web?.packets[element] == nil ? nil : web
            self.element = element
            self.parent = parent
            self.scope = scope
        }

        // The viewport's empty AXValue can be a real text control backed by a
        // parameterized range. Query only that visible native proxy. Web nodes
        // may come from either the accelerated packet path or ordinary AXChildren.
        @MainActor func rangeText(
            role: String, value: AnyObject, subrole: AnyObject, api: AXTextContentReader.API = .init(),
            withinBudget: () throws -> Bool
        ) throws -> [[String: Any]] {
            guard !inWeb, value as? String == "",
                  [kAXIncrementorRole, kAXStaticTextRole, kAXMenuButtonRole, kAXPopUpButtonRole,
                   kAXComboBoxRole, kAXTextFieldRole].contains(role)
            else { return [] }
            var values: [String: Any] = [kAXValueAttribute: ""]
            values[kAXSubroleAttribute] = subrole as? String
            var failures = [String: Any]()
            failures[kAXSubroleAttribute] = AXFactEncoding.scalar(subrole).failure
            return try AXTextContentReader.read(element, values: values, failures: failures,
                                                api: api, withinBudget: withinBudget)
        }

        func sample(_ keys: CFArray, until deadline: TimeInterval) {
            guard web == nil else { return }
            let remaining = deadline - ProcessInfo.processInfo.systemUptime
            guard remaining > 0 else { return }
            AXMessaging.configure(element, timeout: min(AXMessaging.timeoutSeconds, Float(remaining)))
            defer { AXMessaging.configure(element) }
            status = AXUIElementCopyMultipleAttributeValues(element, keys, [], &raw)
        }

        @MainActor func packet(
            _ keys: [String], until deadline: TimeInterval, api: AXAttributeReader.API = .init()
        ) throws -> AXAttributeReader.Packet? {
            if let web { return web.packets[element] }
            if status == .invalidUIElement && parent != nil { throw InvalidatedDescendant() }
            // Some providers reject the entire packet (including AXChildren) for a
            // single unsupported value getter. Keep all other slots and field indices.
            if status == .attributeUnsupported {
                func query(_ names: [String]) throws -> (AXError, CFArray?)? {
                    try AXMessaging.read(element, until: deadline) { api.batch(element, names) }
                }
                var remaining = keys
                for field in ["AXValue", "AXValueDescription"] where keys.contains(field) {
                    guard let (result, _) = try query([field]) else { return nil }
                    if result == .attributeUnsupported { remaining.removeAll { $0 == field } }
                    else if result != .success { return nil }
                }
                guard remaining.count < keys.count, let (result, values) = try query(remaining),
                    result == .success, let values, CFArrayGetCount(values) == remaining.count
                else { return nil }
                return .init(fields: remaining, raw: values)
            }
            guard status == .success, let raw, CFArrayGetCount(raw) == keys.count else { return nil }
            return .init(fields: keys, raw: raw)
        }

        func children(role: String, slots: [AnyObject], offset: Int) -> [AXUIElement]? {
            guard let all = childArray(slots[offset]) else { return nil }
            guard all.isEmpty || ["AXRow", "AXTable", "AXOutline"].contains(role) else { return all }
            let visible = childArray(slots[offset + 1]) ?? []
            if role == "AXTable" || role == "AXOutline" {
                var raw: CFArray?
                let keys = ["AXVisibleRows", "AXRows", "AXColumns", "AXHeader"]
                if AXUIElementCopyMultipleAttributeValues(element, keys as CFArray, [], &raw) == .success,
                    let values = raw as? [AnyObject], values.count == keys.count,
                    let shown = AXAccess.completeElements(values[0]), let rows = AXAccess.completeElements(values[1]),
                    let columns = AXAccess.completeElements(values[2]) {
                    let header = CFGetTypeID(values[3]) == AXUIElementGetTypeID()
                        ? unsafeDowncast(values[3], to: AXUIElement.self) : nil
                    return tableChildren(all, visible: shown, rows: rows, columns: columns, header: header)
                }
            }
            if visible.isEmpty { return all }
            if all.isEmpty || role == "AXRow" { return visible }
            // Some providers expose a partial AXVisibleChildren (e.g. omitting a toolbar).
            return all
        }
    }

    static func sample(
        _ slots: [Slot], keys: [String], focusKeys: [String]? = nil,
        focusIndex: Int? = nil, until deadline: TimeInterval
    ) throws {
        let width = min(2, slots.count)
        guard width > 0 else { return }
        try RequestDiagnostics.checkCancellation()
        if slots.allSatisfy({ $0.web != nil }) { return }
        DispatchQueue.concurrentPerform(iterations: width) { worker in
            let fields = keys as CFArray
            for index in stride(from: worker, to: slots.count, by: width) {
                if index == focusIndex, let focusKeys {
                    slots[index].sample(focusKeys as CFArray, until: deadline)
                } else {
                    slots[index].sample(fields, until: deadline)
                }
            }
        }
    }
}

extension NativeFactCollector {
    /// Keep the ordinary registry and publication contract. Never publish an incomplete
    /// optimized read as a complete window when an AX provider needs the general collector.
    func visibleWindow(
        _ ref: String, session: String, fields: [String], maxNodes: Int, maxDepth: Int, prepared: ReadStart,
        observedInputWindows: [AXUIElement: ApplicationElements.InputWindowWitness], viewport: NativeInspectQuery.Viewport
    ) throws -> NativeCollectedObservation? {
        let root = prepared.target
        // Put droppable value fields last so identity and geometry offsets never change.
        let values = ["AXValue", "AXValueDescription", "AXFocused", "AXModal", "AXDisclosing"]
        let fields = fields.filter { !values.contains($0) } + fields.filter { values.contains($0) }
        guard let roleIndex = fields.firstIndex(of: "AXRole"), let subrole = fields.firstIndex(of: "AXSubrole"),
            let position = fields.firstIndex(of: "AXPosition"), let size = fields.firstIndex(of: "AXSize")
        else { return nil }
        let deadline = prepared.budget.collectionDeadline
        let extra = ["AXChildren", "AXVisibleChildren", "AXTitleUIElement"]
            + (observedInputWindows.isEmpty ? [] : [kAXWindowAttribute])
        let complete = fields + extra
        let ordinary = fields.filter { $0 != kAXFocusedAttribute } + extra
        // A focused getter may force a UI-wide traversal in each proxy.
        // Query only the focused object when known. Unknown focus keeps every getter.
        let app = AXUIElementCreateApplication(root.application.processIdentifier)
        let focused = try AXMessaging.read(app, until: deadline) {
            AXAccess.element(app, kAXFocusedUIElementAttribute)
        }
        let outline = try viewport == .feedback ? VisibleWindow.outlinePath(
            root: root.element, focused: focused,
            role: { node in
                try AXMessaging.read(node, until: deadline) { AXAccess.read(node, kAXRoleAttribute).value as? String }
            },
            parent: { node in
                try AXMessaging.read(node, until: deadline) { AXAccess.element(node, kAXParentAttribute) }
            }) : []
        let identityIndices = ElementIdentity.keys.compactMap { fields.firstIndex(of: $0) }
        guard identityIndices.count == ElementIdentity.keys.count, fields.contains("AXTitle"),
            fields.contains("AXDescription") else { return nil }
        let displays = NSScreen.screens.compactMap { screen -> CGRect? in
            guard let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { return nil }
            return CGDisplayBounds(id.uint32Value)
        }
        guard !displays.isEmpty else { return nil }
        let scope = VisibleWindow.Scope(viewport: .infinite, displays: displays)
        var level = [VisibleWindow.Slot(root.element, parent: nil, scope: scope)]
        var seen: Set<AXUIElement> = [root.element]
        var nodes = [NativeCollectedObservation.Node]()
        var targets = [Target]()
        var children = [[String]]()
        var truncated = [Int: Int]()
        let encoder = AXNativeValueEncoding()
        let actions: [String: Any] = [
            "state": "not_read", "items": [[String: Any]](), "detail": "foregroundVisibleV1"
        ]
        var references = [AXUIElement: String]()
        var labelTargets = [(String, AXUIElement)]()
        var labels = [[String: Any]]()
        let depthLimit = min(maxDepth, 2000)
        var bytes = 0
        var depth = 0
        while !level.isEmpty {
            guard depth <= depthLimit else { return nil }
            var next = [VisibleWindow.Slot]()
            for start in stride(from: 0, to: level.count, by: 128) {
                let group = Array(level[start..<min(start + 128, level.count)])
                let defaultKeys = focused == nil ? complete : ordinary
                let focusIndex = VisibleWindow.focusIndex(group.map(\.element), focused: focused)
                try VisibleWindow.sample(group, keys: defaultKeys, focusKeys: complete,
                                         focusIndex: focusIndex, until: deadline)
                for (offset, slot) in group.enumerated() {
                    let keys = offset == focusIndex ? complete : defaultKeys
                    guard let packet = try slot.packet(keys, until: deadline) else { return nil }
                    let fields = packet.fields.dropLast(extra.count + (slot.web == nil ? 0 : 1))
                    let values = packet.raw as [AnyObject]
                    guard let role = values[roleIndex] as? String, !role.isEmpty else { return nil }
                    let frame = AXAccess.rect(position: values[position], dimensions: values[size])
                    guard var descendants = slot.children(role: role, slots: values, offset: fields.count) else { return nil }
                    if slot.parent != nil && !slot.scope.intersects(frame),
                       descendants.isEmpty || role == "AXScrollArea" || role == "AXRow" { continue }
                    guard nodes.count < maxNodes else { return nil }
                    let id: String
                    let target: Target
                    if let parent = slot.parent {
                        let identity = AXIdentity.decode(
                            .success, identityIndices.map { values[$0] } as CFArray, keys: ElementIdentity.keys)
                        var witness: ApplicationElements.InputWindowWitness?
                        if !observedInputWindows.isEmpty {
                            let window = values[fields.count + extra.count - 1]
                            if CFGetTypeID(window) == AXUIElementGetTypeID() {
                                witness = observedInputWindows[unsafeDowncast(window, to: AXUIElement.self)]
                            }
                        }
                        (id, target) = try register(
                            slot.element, app: root.application, scope: root.scope, parent: targets[parent],
                            observationDeadline: deadline, identityEvidence: identity,
                            inputWindowWitness: witness)
                        children[parent].append(id)
                    } else {
                        (id, target) = (ref, root)
                    }
                    let index = nodes.count
                    targets.append(target)
                    children.append([])
                    var emptyValue: AnyObject?
                    var captured = [String: NativeObservationEncoding.CapturedValue]()
                    var reads = [String: NativeCollectedObservation.AttributeRead]()
                    var requested = [String]()
                    var missing = [String: [String: Any]]()
                    let secure = values[subrole] as? String == "AXSecureTextField"
                    for (i, name) in fields.enumerated() {
                        if secure && (name == "AXValue" || name == "AXValueDescription") { continue }
                        let value = values[i]
                        if CFGetTypeID(value) == AXValueGetTypeID(),
                            AXValueGetType(unsafeDowncast(value, to: AXValue.self)) == .axError {
                            // This profile always samples the three name fields and the
                            // label relation. Only genuinely absent or unsupported results
                            // are implicit. Preserve every error as explicit evidence.
                            var error = AXError.success
                            let raw = unsafeDowncast(value, to: AXValue.self)
                            guard AXValueGetValue(raw, .axError, &error) else { return nil }
                            if error != .attributeUnsupported && error != .noValue && error != .notImplemented {
                                missing[name] = AXFactEncoding.scalar(value).failure
                                requested.append(name)
                                reads[name] = .batch(i)
                            }
                            continue
                        }
                        if CFGetTypeID(value) == CFStringGetTypeID(), let text = value as? String {
                            if text.isEmpty && name == kAXValueAttribute { emptyValue = value }
                            bytes += text.utf8.count
                            if text.utf16.count > 16384 || bytes > 8 * 1024 * 1024 { return nil }
                        }
                        captured[name] = try encoder.encodeCollected(value) { object in
                            try self.registerRoot(object, app: root.application, scope: root.scope)
                        }
                        reads[name] = .batch(i)
                        requested.append(name)
                    }
                    references[slot.element] = id
                    let label = values[fields.count + 2]
                    if CFGetTypeID(label) == AXUIElementGetTypeID() {
                        labelTargets.append((id, unsafeDowncast(label, to: AXUIElement.self)))
                    } else {
                        guard let issue = AXFactEncoding.scalar(label).failure, let state = issue["state"] as? String
                        else { return nil }
                        if state != "unsupported" && state != "absent" {
                            labels.append(issue.merging([
                                "source": id, "property": "AXTitleUIElement", "targets": [String](),
                                "total": 0, "offset": 0, "certainty": "confirmed", "nativeType": "AXUIElement",
                                "nativeAPI": "AXUIElementCopyMultipleAttributeValues",
                            ]) { old, _ in old })
                        }
                    }
                    var text = [[String: Any]]()
                    if let emptyValue, viewport != .lookup, let frame, !frame.isEmpty, slot.scope.intersects(frame) {
                        var configured = false
                        defer { if configured { AXMessaging.configure(slot.element) } }
                        text = try slot.rangeText(role: role, value: emptyValue, subrole: values[subrole]) {
                            try RequestDiagnostics.checkCancellation()
                            let left = deadline - ProcessInfo.processInfo.systemUptime
                            guard left >= 0.001,
                                  AXMessaging.configure(slot.element, timeout: Float(min(0.045, left))) == .success
                            else { return false }
                            configured = true
                            return true
                        }
                        // An implicit subrole omission is not proof that text is
                        // unprotected. Preserve the actual provider response.
                        if !text.isEmpty, reads[kAXSubroleAttribute] == nil,
                           let failure = AXFactEncoding.scalar(values[subrole]).failure {
                            requested.append(kAXSubroleAttribute)
                            missing[kAXSubroleAttribute] = failure
                            reads[kAXSubroleAttribute] = .batch(subrole)
                        }
                    }
                    nodes.append(.init(
                        id: id, requested: requested, values: [:], statuses: missing, actions: actions,
                        extra: text.map { .raw($0) },
                        read: .batch(fields: packet.fields, status: 0, queried: true), nativeReads: reads, nativeValues: captured))
                    let inherited = slot.scope.childScope(role: role, frame: frame)
                    var web = slot.web
                    let remaining = maxNodes - nodes.count
                    if web == nil, VisibleWebArea.applies(role: role, viewport: viewport),
                       !descendants.isEmpty, remaining > 0, depth < depthLimit,
                       let hits = try VisibleBranchIndex.visible(slot.element, limit: remaining + 1, until: deadline) {
                        web = try VisibleWebArea.collect(
                            root: slot.element, children: descendants, hits: hits, excluding: seen,
                            remaining: remaining, ordinary: defaultKeys, complete: complete, focused: focused,
                            scope: inherited, until: deadline)
                    }
                    // A large flat branch can have fixed-position controls absent from
                    // the document search. Preserve its existing supplemental hit tests.
                    if let frame, ["AXWebArea", "AXGroup", "AXScrollArea"].contains(role),
                        let branch = try visibleIndex.candidates(
                            descendants, parent: slot.element, window: ref, frame: frame,
                            scope: inherited, until: deadline)
                    {
                        descendants = branch
                    } else if let web {
                        descendants = web.members(descendants)
                    }
                    let unselectedRow = slot.inLargeOutline && role == kAXRowRole
                        && fields.firstIndex(of: kAXSelectedAttribute).flatMap { values[$0] as? Bool } == false
                    let secondary = VisibleWindow.secondaryBranch(role: role, node: slot.element, outlinePath: outline)
                    let count = try secondary ? 0 : VisibleWindow.foregroundCount(
                        descendants.count, unselectedOutlineRow: unselectedRow, lookup: viewport == .lookup
                    ) { offset in
                        let child = descendants[offset]
                        return try AXMessaging.read(child, until: deadline) {
                            let (status, raw) = AXAttributeReader.API().batch(child, ["AXRole", "AXChildren"])
                            guard status == .success, let raw, CFArrayGetCount(raw) == 2 else { return false }
                            let packet = raw as [AnyObject]
                            return packet[0] as? String == "AXGenericElement"
                                && VisibleWindow.childArray(packet[1])?.isEmpty == true
                        } == true
                    }
                    if count < descendants.count { truncated[index] = descendants.count }
                    for child in descendants.prefix(count) where seen.insert(child).inserted {
                        guard seen.count <= 25000 else { return nil }
                        next.append(.init(child, parent: index, scope: inherited,
                                          inLargeOutline: role == kAXOutlineRole && count >= 8, web: web,
                                          inWeb: slot.inWeb || role == "AXWebArea"))
                    }
                }
            }
            level = next
            depth += 1
        }
        // A row label is often another visible child. Reuse the exact identity
        // already observed in this frame, registering only labels outside it.
        for (source, element) in labelTargets {
            let token = try references[element] ?? registerRoot(element, app: root.application, scope: root.scope)
            labels.append([
                "source": source, "property": "AXTitleUIElement", "targets": [token],
                "total": 1, "offset": 0, "certainty": "confirmed", "state": "complete",
                "nativeType": "AXUIElement", "nativeAPI": "AXUIElementCopyMultipleAttributeValues",
            ])
        }
        // requestedRelations applies to *every* node in the wire format.
        // A shortened branch stays explicitly pageable, including its original total.
        let links: [[String: Any]] = children.enumerated().map { index, refs in
            ["source": nodes[index].id, "property": "AXChildren", "targets": refs, "total": truncated[index] ?? refs.count,
             "offset": 0, "certainty": "confirmed", "state": truncated[index] == nil ? "complete" : "partial",
             "nativeType": "CFArray",
             "nativeAPI": "AXUIElementCopyMultipleAttributeValues"]
        }
        return .init(
            session: session, surface: root.scope,
            stamp: .init(id: UUID().uuidString, startedAt: prepared.began, completedAt: Int64(CaptureClock.now())),
            roots: [ref], nodes: nodes, relations: links + labels, requestedRelations: ["AXChildren"],
            stopReasons: truncated.isEmpty ? [] : ["partial native relation: AXChildren"],
            nativeResources: encoder.resources)
    }
}
