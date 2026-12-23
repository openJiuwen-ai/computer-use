// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor enum WindowGeometry {
    // Controlled diagnostics only: extra AX reads can change timing-sensitive
    // behavior. Ordinary input must retain its original query/wait sequence.
    static let inputDiagnosticsEnabled = ProcessInfo.processInfo.environment["COMPUTER_USE_DIAGNOSE_INPUT"] == "1"
    // Optional macOS SPI maps an AX window to its WindowServer identity. It is
    // shared by capture and input; if absent, keep the unique public-data route.
    private typealias NativeWindowID = @convention(c) (AXUIElement, UnsafeMutablePointer<CGWindowID>) -> Int32
    private static let accessibilityLibrary = dlopen(
        "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework/HIServices",
        RTLD_LAZY | RTLD_LOCAL)
    private static let getNativeWindowID: NativeWindowID? = accessibilityLibrary.flatMap {
        dlsym($0, "_AXUIElementGetWindow")
    }.map { unsafeBitCast($0, to: NativeWindowID.self) }
    /// Disjoint, positive-area portions of a rectangle outside one occluder.
    nonisolated static func uncoveredParts(of region: CGRect, excluding cover: CGRect) -> [CGRect] {
        let overlap = region.intersection(cover)
        guard !overlap.isNull, !overlap.isEmpty else { return [region] }
        return [
            CGRect(x: region.minX, y: region.minY, width: overlap.minX - region.minX, height: region.height),
            CGRect(x: overlap.maxX, y: region.minY, width: region.maxX - overlap.maxX, height: region.height),
            CGRect(x: overlap.minX, y: region.minY, width: overlap.width, height: overlap.minY - region.minY),
            CGRect(x: overlap.minX, y: overlap.maxY, width: overlap.width, height: region.maxY - overlap.maxY),
        ].filter { !$0.isEmpty }
    }

    struct WindowMapping: Equatable {
        let id: CGWindowID
        let pid: pid_t
        let frame: CGRect
        let title: String?
        let width: Int
        let height: Int
    }
    /// This window's own raw AXDocument. Unknown metadata stays unknown; no
    /// parent lookup, URI normalization or filesystem access is performed.
    static func documentIdentity(_ window: AXUIElement, queryTiming: NativeWindowQueryTiming? = nil) -> AXRead<String> {
        var raw: CFTypeRef?
        let status = NativeWindowQueryTiming.measure(queryTiming, "getter.documentIdentity", property: kAXDocumentAttribute, root: window) {
            AXUIElementCopyAttributeValue(window, kAXDocumentAttribute as CFString, &raw)
        }
        queryTiming?.status(status, phase: "getter.documentIdentity", property: kAXDocumentAttribute, root: window)
        guard status == .success else { return .result(status, nil) }
        if let value = raw as? String, !value.isEmpty { return .value(value) }
        // CFGetTypeID establishes the bridged native type before this conversion.
        // swiftlint:disable:next force_cast
        if let raw, CFGetTypeID(raw) == CFURLGetTypeID() { return .value((raw as! URL).absoluteString) }
        return .unavailable(.noValue)
    }

    static func hint(_ element: AXUIElement) -> WindowSelection.Hint? { hint(element, onWindowsRead: nil) }

    static func hint(
        _ element: AXUIElement, onWindowsRead: NativeWindowsReadObserver?, queryTiming: NativeWindowQueryTiming? = nil,
        roles: NativeWindowRoleSamples = .init()
    ) -> WindowSelection.Hint? {
        func attribute(_ key: String) -> CFTypeRef? {
            var value: CFTypeRef?
            let status = NativeWindowQueryTiming.measure(queryTiming, "getter.hint", property: key, root: element) {
                AXUIElementCopyAttributeValue(element, key as CFString, &value)
            }
            queryTiming?.status(status, phase: "getter.hint", property: key, root: element)
            if key == kAXRoleAttribute, status == .success { queryTiming?.root(element, role: value as? String) }
            return status == .success ? value : nil
        }
        func readRole() -> String? {
            roles.read(element) { attribute(kAXRoleAttribute) as? String }
        }
        var origin = CGPoint.zero, size = CGSize.zero
        let title = attribute(kAXTitleAttribute) as? String ?? ""
        var number: CGWindowID = 0
        let status = NativeWindowQueryTiming.measure(queryTiming, "getter.hint.nativeID", root: element) {
            getNativeWindowID?(element, &number)
        }
        let id = status == AXError.success.rawValue && number != 0 ? number : nil
        queryTiming?.root(element, nativeID: id)
        // AXWindows can expose a content element as its top-level surface (for
        // example an inline editor). Its AX frame describes content, not window
        // pixels. Declared roots and popovers may use WindowServer geometry only
        // with an exact native ID; arbitrary controls retain their AX bounds.
        if let id, ![kAXWindowRole, kAXSheetRole].contains(readRole() ?? ""),
            (readRole() == "AXPopover"
                || isDeclaredWindowRoot(element, onWindowsRead: onWindowsRead, queryTiming: queryTiming)), let info = WindowServerInfo.window(id)
        {
            var pid: pid_t = 0
            if AXUIElementGetPid(element, &pid) == .success,
                (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid,
                let bounds = info[kCGWindowBounds as String] as? [String: Any],
                let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary), frame.width > 1, frame.height > 1
            {
                return WindowSelection.Hint(frame: frame, title: title, id: id)
            }
        }
        if let position = attribute(kAXPositionAttribute), CFGetTypeID(position) == AXValueGetTypeID(),
            let dimensions = attribute(kAXSizeAttribute), CFGetTypeID(dimensions) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(position, to: AXValue.self), .cgPoint, &origin),
            AXValueGetValue(unsafeDowncast(dimensions, to: AXValue.self), .cgSize, &size), origin.x.isFinite,
            origin.y.isFinite, size.width.isFinite, size.height.isFinite, size.width > 0, size.height > 0
        {
            return WindowSelection.Hint(frame: CGRect(origin: origin, size: size), title: title, id: id)
        }
        return title.isEmpty && id == nil ? nil : WindowSelection.Hint(frame: nil, title: title, id: id)
    }

    /// Keep only genuine AX proxies inside the original range. An invalid
    /// child never becomes an AX getter argument or enlarges the search.
    static func relatedElements(_ raw: CFTypeRef?, limit: Int = .max) -> [AXUIElement] {
        AXAccess.typedElements(raw, limit: limit).elements
    }

    static func isDeclaredWindowRoot(
        _ element: AXUIElement, onWindowsRead: NativeWindowsReadObserver? = nil,
        queryTiming: NativeWindowQueryTiming? = nil
    ) -> Bool {
        var pid: pid_t = 0
        guard AXUIElementGetPid(element, &pid) == .success else { return false }
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.1)
        let read = NativeWindowQueryTiming.measure(queryTiming, "getter.declaredRoot", property: kAXWindowsAttribute) {
            AXAccess.read(root, kAXWindowsAttribute)
        }
        onWindowsRead?(pid, root, read)
        return relatedElements(read.value).contains(where: { CFEqual($0, element) })
    }

    /// A logical interaction scope is an AX subtree, not a WindowServer ID.
    /// Use native object relationships; neither matching titles nor a common
    /// process authorizes input in another document.
    static func contains(_ element: AXUIElement, in root: AXUIElement) -> Bool {
        var current: AXUIElement? = element, seen = [AXUIElement]()
        while let node = current, seen.count < 32, !seen.contains(where: { CFEqual($0, node) }) {
            if CFEqual(node, root) { return true }
            seen.append(node)
            current = AXAccess.element(node, kAXParentAttribute)
        }
        for key in [kAXWindowAttribute, kAXTopLevelUIElementAttribute] {
            if let owner = AXAccess.element(element, key), CFEqual(owner, root) { return true }
        }
        // Some providers omit parent links but still expose their children.
        let deadline = ProcessInfo.processInfo.systemUptime + 0.15
        return WindowSelection.containing(
            seen, in: [root], same: { CFEqual($0, $1) }, isWindow: { _ in false },
            children: { AXAccess.elements($0, kAXChildrenAttribute, limit: 64) ?? [] },
            withinBudget: { ProcessInfo.processInfo.systemUptime < deadline }) != nil
    }

    static func matches(
        _ element: AXUIElement, _ mapping: WindowMapping, onWindowsRead: NativeWindowsReadObserver? = nil
    ) -> Bool {
        var pid: pid_t = 0
        guard AXUIElementGetPid(element, &pid) == .success, pid == mapping.pid,
            let hint = hint(element, onWindowsRead: onWindowsRead)
        else { return false }
        return matches(hint, mapping)
    }

    static func matches(_ hint: WindowSelection.Hint, _ mapping: WindowMapping) -> Bool {
        guard let frame = hint.frame else { return false }
        guard WindowSelection.sameFrame(frame, mapping.frame) else { return false }
        if let id = hint.id { return id == mapping.id }
        if let title = mapping.title, !title.isEmpty, !hint.title.isEmpty { return title == hint.title }
        return true
    }

    /// A view service can report its backing window as AX focus while the host
    /// exposes the visible window and forwards the exact same AX children. Keep
    /// service identity for controls/events, but use the confirmed presenter for
    /// window containment, capture and modal boundaries. Never match by pixels.
    static func presentedWindow(
        _ element: AXUIElement, pid: pid_t, onWindowsRead: NativeWindowsReadObserver? = nil,
        queryTiming: NativeWindowQueryTiming? = nil, roles: NativeWindowRoleSamples = .init()
    ) -> AXUIElement
    {
        func queryRead(_ node: AXUIElement, _ key: String) -> AXRead<CFTypeRef> {
            NativeWindowQueryTiming.measure(queryTiming, "getter.presentedWindow", property: key) {
                AXAccess.read(node, key)
            }
        }
        func readRole(_ node: AXUIElement) -> String? {
            roles.read(node) { queryRead(node, kAXRoleAttribute).value as? String }
        }
        guard let service = BackgroundEvents.accessibilityProcessID(element), service != pid,
            let role = readRole(element),
            [kAXWindowRole, kAXSheetRole].contains(role)
        else { return element }
        var presenter: pid_t = 0
        guard AXUIElementGetPid(element, &presenter) == .success, presenter == pid else { return element }
        func children(_ node: AXUIElement) -> [AXUIElement]? {
            var count: CFIndex = 0, raw: CFArray?
            let status = NativeWindowQueryTiming.measure(queryTiming, "getter.presentedWindow.count", property: kAXChildrenAttribute) {
                AXUIElementGetAttributeValueCount(node, kAXChildrenAttribute as CFString, &count)
            }
            queryTiming?.status(status, phase: "getter.presentedWindow.count", property: kAXChildrenAttribute)
            guard status == .success, count > 0, count <= 64 else { return nil }
            let rangeStatus = NativeWindowQueryTiming.measure(queryTiming, "getter.presentedWindow.range", property: kAXChildrenAttribute) {
                AXUIElementCopyAttributeValues(node, kAXChildrenAttribute as CFString, 0, count, &raw)
            }
            queryTiming?.status(rangeStatus, phase: "getter.presentedWindow.range", property: kAXChildrenAttribute)
            guard rangeStatus == .success, let raw,
                let result = AXAccess.completeElements(raw), result.count == count
            else { return nil }
            return result
        }
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.1)
        let read = queryRead(root, kAXWindowsAttribute)
        onWindowsRead?(pid, root, read)
        var pending = relatedElements(read.value)
        for key in [kAXFocusedWindowAttribute, kAXMainWindowAttribute] {
            if let raw = queryRead(root, key).value, CFGetTypeID(raw) == AXUIElementGetTypeID() {
                pending.append(unsafeDowncast(raw, to: AXUIElement.self))
            }
        }
        var seen = [AXUIElement](), candidates = [AXUIElement](), cursor = 0
        let deadline = ProcessInfo.processInfo.systemUptime + 0.2
        while cursor < pending.count, seen.count < 32, ProcessInfo.processInfo.systemUptime < deadline {
            let candidate = pending[cursor]
            cursor += 1
            guard !seen.contains(where: { CFEqual($0, candidate) }) else { continue }
            seen.append(candidate)
            AXUIElementSetMessagingTimeout(candidate, 0.05)
            let candidateRole = readRole(candidate)
            guard [kAXWindowRole, kAXSheetRole].contains(candidateRole ?? "") else { continue }
            if candidateRole == role, BackgroundEvents.accessibilityProcessID(candidate) == pid,
                let id = BackgroundEvents.nativeWindowID(candidate), let info = WindowServerInfo.window(id),
                (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid
            {
                candidates.append(candidate)
            }
            pending +=
                relatedElements(queryRead(candidate, "AXSheets").value)
                + (children(candidate) ?? []).filter {
                    [kAXWindowRole, kAXSheetRole].contains(readRole($0) ?? "")
                }
        }
        // Incomplete candidate enumeration cannot establish uniqueness.
        guard cursor == pending.count,
            let host = WindowSelection.contentHost(
                element, candidates: candidates, children: children, same: { CFEqual($0, $1) }),
            BackgroundEvents.accessibilityProcessID(element) == service
        else { return element }
        return host
    }

    /// AXWindow names the containing AXWindow, whereas AXTopLevelUIElement can
    /// name a sheet. Neither is the WindowServer surface used for screenshots.
    static func keyboardWindow(_ surface: AXUIElement, pid: pid_t) throws -> AXUIElement {
        func link(_ element: AXUIElement, _ key: String) -> AXUIElement? {
            guard let value = AXAccess.element(element, key) else { return nil }
            var owner: pid_t = 0
            return AXUIElementGetPid(value, &owner) == .success && owner == pid ? value : nil
        }
        return try NativeReceiverEvidence.keyboardWindow(
            surface: surface, same: { CFEqual($0, $1) },
            role: {
                try RequestDiagnostics.checkCancellation()
                return AXAccess.read($0, kAXRoleAttribute).value as? String
            }, parent: { link($0, kAXParentAttribute) }, window: { link($0, kAXWindowAttribute) },
            topLevel: { link($0, kAXTopLevelUIElementAttribute) })
    }

    /// Only group relations after the leaf has supplied its own owner.
    /// This traversal still visits every ancestor and handles a newly linked
    /// sheet before its document. A failed group cannot suppress single reads.
    @MainActor struct MembershipLinks {
        private var supported = true
        private static let keys = [kAXTopLevelUIElementAttribute, kAXWindowAttribute, kAXParentAttribute]

        mutating func sample(
            _ node: AXUIElement, selected: AXUIElement?, linked: [AXUIElement], timing: NativeWindowQueryTiming? = nil,
            batch: (AXUIElement, [String]) -> (AXError, CFArray?) = AXAttributeReader.API().batch
        ) -> [String: AXUIElement] {
            guard supported, let selected, linked.count == 1, CFEqual(linked[0], selected) else { return [:] }
            let (status, raw) = NativeWindowQueryTiming.measure(timing, "getter.owningWindow.links") {
                batch(node, Self.keys)
            }
            timing?.status(status, phase: "getter.owningWindow.links")
            guard status == .success, let slots = raw as? [AnyObject], slots.count == Self.keys.count else {
                supported = false
                return [:]
            }
            var result = [String: AXUIElement]()
            for (key, slot) in zip(Self.keys, slots) where CFGetTypeID(slot) == AXUIElementGetTypeID() {
                result[key] = unsafeDowncast(slot, to: AXUIElement.self)
            }
            // Fewer than two typed links cannot save a round trip.
            supported = result.count >= 2
            return result
        }
    }

    /// Resolve native containment without borrowing screenshot identity or the
    /// application's current keyboard window. Sheets precede their owner document.
    static func owningWindow(
        _ element: AXUIElement, pid: pid_t, within observed: WindowMapping? = nil, in selected: AXUIElement? = nil,
        onWindowsRead: NativeWindowsReadObserver? = nil, queryTiming: NativeWindowQueryTiming? = nil,
        roles: NativeWindowRoleSamples = .init()
    ) -> AXUIElement? {
        let metric = RequestDiagnostics.metrics?.start(.windowMembership)
        defer { metric?.end() }
        if let selected,
            roles.read(selected, { AXAccess.read(selected, kAXRoleAttribute).value as? String }) == "AXPopover",
            contains(element, in: selected)
        {
            return selected
        }
        func value(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
            var raw: CFTypeRef?
            let status = NativeWindowQueryTiming.measure(queryTiming, "getter.owningWindow", property: key) {
                AXUIElementCopyAttributeValue(element, key as CFString, &raw)
            }
            queryTiming?.status(status, phase: "getter.owningWindow", property: key)
            if key == kAXWindowsAttribute { onWindowsRead?(pid, element, .result(status, raw)) }
            return status == .success ? raw : nil
        }
        func native(_ element: AXUIElement, _ key: String, _ sampled: [String: AXUIElement] = [:]) -> AXUIElement? {
            guard let raw = sampled[key] as CFTypeRef? ?? value(element, key), CFGetTypeID(raw) == AXUIElementGetTypeID()
            else { return nil }
            let result = unsafeDowncast(raw, to: AXUIElement.self)
            var owner: pid_t = 0
            return AXUIElementGetPid(result, &owner) == .success && owner == pid ? result : nil
        }
        func readRole(_ node: AXUIElement) -> String? {
            roles.read(node) { value(node, kAXRoleAttribute) as? String }
        }
        func presented(_ node: AXUIElement) -> AXUIElement {
            presentedWindow(node, pid: pid, onWindowsRead: onWindowsRead, queryTiming: queryTiming, roles: roles)
        }
        var declaredRoots: [AXUIElement]?
        func isWindow(_ element: AXUIElement) -> Bool {
            if [kAXWindowRole, kAXSheetRole].contains(readRole(element) ?? "") { return true }
            if declaredRoots == nil {
                declaredRoots = relatedElements(value(AXUIElementCreateApplication(pid), kAXWindowsAttribute))
            }
            return declaredRoots!.contains { CFEqual($0, element) }
        }
        let deadline = ProcessInfo.processInfo.systemUptime + 0.3
        var relations = MembershipLinks()
        var ancestors = [AXUIElement](), links = [AXUIElement](), current: AXUIElement? = element
        while let node = current, ancestors.count < 32, ProcessInfo.processInfo.systemUptime < deadline {
            guard !ancestors.contains(where: { CFEqual($0, node) }) else { break }
            ancestors.append(node)
            if isWindow(node) { return presented(node) }
            let row = relations.sample(node, selected: selected, linked: links, timing: queryTiming)
            for key in [kAXTopLevelUIElementAttribute, kAXWindowAttribute] {
                if let owner = native(node, key, row), isWindow(owner), !links.contains(where: { CFEqual($0, owner) }) {
                    if readRole(owner) == kAXSheetRole {
                        return presented(owner)
                    }
                    links.append(owner)
                }
            }
            current = native(node, kAXParentAttribute, row)
        }
        if let linked = links.first { return presented(linked) }
        // AXWindows often lists documents but omits attached file panels.
        // Accessory controls can also omit their parent/window links. Resolve
        // the native window catalogue before searching containment, using the
        // same declared sheet edges as observation. Main/key status contributes
        // candidates only; it never establishes the control's membership.
        func windowRoots() -> [AXUIElement] {
            let root = AXUIElementCreateApplication(pid)
            var pending = relatedElements(value(root, kAXWindowsAttribute))
            for key in [kAXFocusedWindowAttribute, kAXMainWindowAttribute] {
                if let window = native(root, key) { pending.append(window) }
            }
            var result = [AXUIElement](), seen = [AXUIElement](), cursor = 0
            while cursor < pending.count, seen.count < 32, ProcessInfo.processInfo.systemUptime < deadline {
                let candidate = presented(pending[cursor])
                cursor += 1
                guard !seen.contains(where: { CFEqual($0, candidate) }) else { continue }
                seen.append(candidate)
                var owner: pid_t = 0
                guard AXUIElementGetPid(candidate, &owner) == .success, owner == pid, isWindow(candidate) else {
                    continue
                }
                result.append(candidate)
                pending += relatedElements(value(candidate, "AXSheets"))
                pending += relatedElements(value(candidate, kAXChildrenAttribute), limit: 64).filter {
                    [kAXWindowRole, kAXSheetRole].contains(readRole($0) ?? "")
                }
            }
            return result
        }
        // When an action already names its observed window, only search that
        // native subtree. Unrelated documents must not consume the bounded
        // membership query. This is still an identity lookup, not permission
        // to assume containment; conflicting direct parent/window links above
        // remain authoritative and are rejected by the caller.
        let candidates: [AXUIElement]
        if let selected {
            var owner: pid_t = 0
            guard AXUIElementGetPid(selected, &owner) == .success, owner == pid, isWindow(selected) else { return nil }
            candidates = [selected]
        } else if let observed {
            guard observed.pid == pid else { return nil }
            candidates = windowRoots().filter { matches($0, observed, onWindowsRead: onWindowsRead) }
            guard candidates.count == 1 else { return nil }
        } else {
            candidates = windowRoots()
        }
        return WindowSelection.containing(
            ancestors, in: candidates, same: { CFEqual($0, $1) }, isWindow: isWindow,
            children: { node in
                var raw: CFArray?, count: CFIndex = 0
                let status = NativeWindowQueryTiming.measure(queryTiming, "getter.owningWindow.count", property: kAXChildrenAttribute) {
                    AXUIElementGetAttributeValueCount(node, kAXChildrenAttribute as CFString, &count)
                }
                queryTiming?.status(status, phase: "getter.owningWindow.count", property: kAXChildrenAttribute)
                guard status == .success, count > 0 else { return [] }
                let rangeStatus = NativeWindowQueryTiming.measure(queryTiming, "getter.owningWindow.range", property: kAXChildrenAttribute) {
                    AXUIElementCopyAttributeValues(node, kAXChildrenAttribute as CFString, 0, min(count, 64), &raw)
                }
                queryTiming?.status(rangeStatus, phase: "getter.owningWindow.range", property: kAXChildrenAttribute)
                guard rangeStatus == .success else { return [] }
                return relatedElements(raw, limit: 64)
            }, withinBudget: { ProcessInfo.processInfo.systemUptime < deadline })
    }

    /// Only native identity and AX status are logged. Titles, values, document
    /// URLs and text are deliberately excluded from focus diagnostics.
    private static func focusDiagnostic(_ element: AXUIElement?) -> [String: Any] {
        guard let element else { return ["present": false] }
        var pid: pid_t = 0, id: CGWindowID = 0, role: CFTypeRef?
        let pidStatus = AXUIElementGetPid(element, &pid)
        let roleStatus = AXUIElementCopyAttributeValue(element, kAXRoleAttribute as CFString, &role)
        var result: [String: Any] = [
            "present": true, "pidStatus": pidStatus.rawValue, "roleStatus": roleStatus.rawValue
        ]
        if pidStatus == .success { result["pid"] = pid }
        if roleStatus == .success { result["role"] = role as? String ?? "<not a string>" }
        if let getNativeWindowID {
            let status = getNativeWindowID(element, &id)
            result["windowStatus"] = status
            if status == 0 { result["windowID"] = id }
        } else {
            result["windowStatus"] = "unavailable"
        }
        return result
    }

    static func attachedSurfaceCandidates(
        _ element: AXUIElement, queryTiming: NativeWindowQueryTiming? = nil,
        batch: ((AXUIElement, [String]) -> (AXError, CFArray?))?,
        attribute: (AXUIElement, String) -> CFTypeRef?
    ) -> [AXUIElement] {
        // These two arrays were both read in full by this helper. Keep their
        // order and use the original single read for each uncertain field.
        // No value is shared with the subsequent live window boundary.
        let fields = ["AXSheets", kAXChildrenAttribute]
        var values = [String: AXRead<CFTypeRef>]()
        if let batch {
            let phase = "getter.inputWindow.batch", label = "AXSheets+AXChildren"
            let (status, raw) = NativeWindowQueryTiming.measure(queryTiming, phase, property: label) {
                batch(element, fields)
            }
            queryTiming?.status(status, phase: phase, property: label)
            values = NativeWindowQueryAPI.windowValues(fields, status: status, raw: raw)
        }
        return fields.flatMap { field in
            if let supplied = values[field] { return relatedElements(supplied.value) }
            return relatedElements(attribute(element, field))
        }
    }

    static func inputWindow(
        pid: pid_t, preferring expected: WindowMapping? = nil, diagnosticStage: String? = nil,
        onWindowsRead: NativeWindowsReadObserver? = nil, queryTiming: NativeWindowQueryTiming? = nil,
        roles: NativeWindowRoleSamples = .init()
    ) -> AXUIElement? {
        let diagnosticStage = inputDiagnosticsEnabled ? diagnosticStage : nil
        let diagnosticStarted = diagnosticStage == nil ? nil : ProcessInfo.processInfo.systemUptime
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.1)
        var evidence = [String: Any]()
        func attribute(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
            var raw: CFTypeRef?
            let status = NativeWindowQueryTiming.measure(queryTiming, "getter.inputWindow", property: key) {
                AXUIElementCopyAttributeValue(element, key as CFString, &raw)
            }
            queryTiming?.status(status, phase: "getter.inputWindow", property: key)
            return status == .success ? raw : nil
        }
        func readRole(_ node: AXUIElement) -> String? {
            roles.read(node) { attribute(node, kAXRoleAttribute) as? String }
        }
        func nativeElement(_ element: AXUIElement, _ key: String) -> AXUIElement? {
            var raw: CFTypeRef?
            let status = NativeWindowQueryTiming.measure(queryTiming, "getter.inputWindow.link", property: key) {
                AXUIElementCopyAttributeValue(element, key as CFString, &raw)
            }
            queryTiming?.status(status, phase: "getter.inputWindow.link", property: key)
            let isElement = raw.map { CFGetTypeID($0) == AXUIElementGetTypeID() } ?? false
            if diagnosticStage != nil {
                evidence[key] =
                    [
                        "status": status.rawValue, "isElement": isElement,
                        "element": focusDiagnostic(isElement ? unsafeDowncast(raw!, to: AXUIElement.self) : nil)
                    ] as [String: Any]
            }
            guard status == .success, let raw, isElement else { return nil }
            let result = unsafeDowncast(raw, to: AXUIElement.self)
            var owner: pid_t = 0
            guard AXUIElementGetPid(result, &owner) == .success, owner == pid else { return nil }
            return result
        }
        func finish(_ selected: AXUIElement?, source: String) -> AXUIElement? {
            if let diagnosticStage {
                var fields: [String: Any] = [
                    "kind": "input_window_resolution", "stage": diagnosticStage, "pid": pid,
                    "foregroundPID": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? 0,
                    "attributes": evidence, "source": source, "selected": focusDiagnostic(selected)
                ]
                if let expected {
                    fields["expectedWindowID"] = expected.id
                    fields["matchesExpected"] =
                        selected.map { matches($0, expected, onWindowsRead: onWindowsRead) } ?? false
                }
                if let diagnosticStarted {
                    fields["durationMs"] = (ProcessInfo.processInfo.systemUptime - diagnosticStarted) * 1000
                }
                diagnose(fields)
            }
            return selected
        }
        func hasHint(_ node: AXUIElement) -> Bool {
            Self.hint(node, onWindowsRead: onWindowsRead, queryTiming: queryTiming, roles: roles) != nil
        }
        func attachedSheet(_ base: AXUIElement) -> AXUIElement {
            var window = base
            var seen = [AXUIElement]()
            while seen.count < 16 && !seen.contains(where: { CFEqual($0, window) }) {
                seen.append(window)
                let children = attachedSurfaceCandidates(
                    window, queryTiming: queryTiming,
                    batch: onWindowsRead == nil ? nil : AXAttributeReader.API().batch, attribute: attribute)
                var sheets = [AXUIElement]()
                for child in children
                where readRole(child) == kAXSheetRole
                    && hasHint(child)
                    && !sheets.contains(where: { CFEqual($0, child) })
                { sheets.append(child) }
                guard sheets.count == 1 else { break }
                window = sheets[0]
            }
            return window
        }
        let receiver = WindowSelection.inputReceiver(
            focusedOwner: {
                guard let focus = nativeElement(root, kAXFocusedUIElementAttribute),
                    readRole(focus) != nil else { return nil }
                // A preferred window narrows the first lookup. It does not
                // hide a different actual owner, such as a new popup.
                return NativeWindowQueryTiming.measure(queryTiming, "helper.inputWindow.owningWindow") {
                    owningWindow(focus, pid: pid, within: expected, onWindowsRead: onWindowsRead,
                                 queryTiming: queryTiming, roles: roles)
                } ?? (expected == nil ? nil : NativeWindowQueryTiming.measure(queryTiming, "helper.inputWindow.owningWindowFallback") {
                    owningWindow(focus, pid: pid, onWindowsRead: onWindowsRead,
                                 queryTiming: queryTiming, roles: roles)
                })
            }, fallback: {
                // A defunct AXFocusedWindow must still permit AXMainWindow.
                [kAXFocusedWindowAttribute, kAXMainWindowAttribute].compactMap { key in
                    nativeElement(root, key).map { (source: key, window: $0) }
                }.first { hasHint($0.window) }
            }, attachedSheet: attachedSheet, same: { CFEqual($0, $1) })
        return finish(receiver.window, source: receiver.source)
    }

    static func verifyInputWindow(_ window: WindowMapping) throws {
        guard
            let current = inputWindow(
                pid: window.pid, preferring: window,
                diagnosticStage: inputDiagnosticsEnabled ? "verify-input-window" : nil), matches(current, window)
        else {
            throw DriverError(
                """
                target window could not be prepared for input; window focus may have changed; remaining \
                input was not dispatched
                """, code: .inputUnavailable, next: "read the app to inspect the active window before continuing")
        }
    }
}
