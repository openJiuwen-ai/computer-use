// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Resolve a coarse hosting view only inside the original window and only along
/// branches covering the requested point. Reading offscreen rows can scroll a table.
@MainActor enum NativeHostedPointerContent {
    @MainActor struct Reads {
        let deadline: TimeInterval
        var now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
        var timeout: (AXUIElement, Float) -> AXError = AXMessaging.configure
        var attribute: (AXUIElement, String) -> CFTypeRef? = { AXAccess.read($0, $1).value }
        var children: (AXUIElement, String, Int) -> [AXUIElement]? = { node, key, limit in
            var values: CFArray?
            guard AXUIElementCopyAttributeValues(node, key as CFString, 0, limit + 1, &values) == .success,
                  let children = values as? [AXUIElement], children.count <= limit else { return nil }
            return children
        }
        var process: @MainActor (AXUIElement) -> pid_t? = BackgroundEvents.accessibilityProcessID
        var actions: (AXUIElement) -> [String]? = { node in
            var names: CFArray?
            guard AXUIElementCopyActionNames(node, &names) == .success else { return nil }
            return names as? [String]
        }

        func read<T>(_ node: AXUIElement, _ request: () -> T?) throws -> T? {
            try AXMessaging.read(node, until: deadline, now: now, configureTimeout: timeout) {
                RequestDiagnostics.metrics?.count(.hostedPointerRead)
                return request()
            }
        }

        func value(_ node: AXUIElement, _ key: String) throws -> CFTypeRef? {
            try read(node) { attribute(node, key) }
        }
        func page(_ node: AXUIElement, _ key: String, limit: Int) throws -> [AXUIElement]? {
            try read(node) { children(node, key, limit) }
        }
    }

    /// Interpret the service's own hit for a bound element. A field editor or
    /// passive caption may differ from its control without being a second target.
    static func hitsOtherControl(_ hit: AXUIElement, target: AXUIElement, using reads: Reads) throws -> Bool {
        guard !CFEqual(hit, target),
              let hitRole = try reads.value(hit, kAXRoleAttribute) as? String,
              let targetRole = try reads.value(target, kAXRoleAttribute) as? String else { return false }
        let controls = [kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXPopUpButtonRole,
                        kAXTextFieldRole, kAXSliderRole, kAXIncrementorRole]
        if targetRole == kAXRowRole {
            if controls.contains(hitRole) { return true }
            if hitRole == kAXCellRole || hitRole == kAXStaticTextRole {
                func parent(_ node: AXUIElement) throws -> AXUIElement? {
                    guard let raw = try reads.value(node, kAXParentAttribute), CFGetTypeID(raw) == AXUIElementGetTypeID()
                    else { return nil }
                    return unsafeDowncast(raw, to: AXUIElement.self)
                }
                let receiver = try NativeRowClickReceiver.receiver(of: hit, role: { node in
                    if CFEqual(node, hit) { return hitRole }
                    return try reads.value(node, kAXRoleAttribute) as? String
                }, parent: parent, ownsPress: { node in
                    try reads.read(node) { reads.actions(node) }.map(NativeRowClickReceiver.ownsPress) == true
                })
                if case .separateControl = receiver { return true }
                guard case .row(let row) = receiver, !CFEqual(row, target), let list = try parent(target),
                    let owner = try parent(row), CFEqual(owner, list),
                    let role = try reads.value(list, kAXRoleAttribute) as? String else { return false }
                return [kAXTableRole, kAXOutlineRole, kAXListRole].contains(role)
            }
        }
        // Text areas and combo boxes can overlap a sibling button just as a
        // field can. An editor or button owned by the target has a different parent.
        let peerRoles = controls + [kAXTextAreaRole, kAXComboBoxRole]
        let peerControls = peerRoles.contains(hitRole) && peerRoles.contains(targetRole)
        guard peerControls || (hitRole == kAXRowRole && targetRole == kAXRowRole),
              let parent = try reads.value(target, kAXParentAttribute), CFGetTypeID(parent) == AXUIElementGetTypeID(),
              !CFEqual(parent, hit), !CFEqual(parent, target),
              let hitParent = try reads.value(hit, kAXParentAttribute) else { return false }
        return CFEqual(parent, hitParent)
    }

    /// The service sometimes hits a row's cell over its blank interior. A
    /// button or switch in that cell owns its own point and cannot select the row.
    static func passiveCell(
        _ cell: AXUIElement, of row: AXUIElement, at point: CGPoint, pid: pid_t, using reads: Reads
    ) throws -> Bool {
        guard try reads.value(cell, kAXRoleAttribute) as? String == kAXCellRole,
              try reads.value(row, kAXRoleAttribute) as? String == kAXRowRole,
              try reads.read(cell, { reads.process(cell) }) == pid,
              let parent = try reads.value(cell, kAXParentAttribute), CFEqual(parent, row),
              try reads.read(cell, { reads.actions(cell) })?.isEmpty == true,
              let children = try reads.page(cell, kAXChildrenAttribute, limit: 32)
        else { return false }
        for child in children {
            if try reads.value(child, kAXHiddenAttribute) as? Bool == true { continue }
            guard let position = try reads.value(child, kAXPositionAttribute),
                  let rect = AXAccess.rect(position: position, dimensions: try reads.value(child, kAXSizeAttribute)),
                  !rect.contains(point) else { return false }
        }
        return reads.now() < reads.deadline
    }

    /// Geometry of an already identified service window. The document and the
    /// control can each have different bounds from the window receiving the event.
    static func serviceWindowFrame(
        of endpoint: AXUIElement, pid: pid_t, id: CGWindowID, using reads: Reads,
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) throws -> CGRect? {
        func frame(of window: AXUIElement) throws -> CGRect? {
            guard try reads.read(window, { nativeID(window) }) == id,
                  try reads.read(window, { reads.process(window) }) == pid,
                  try reads.value(window, kAXRoleAttribute) as? String == kAXWindowRole,
                  let position = try reads.value(window, kAXPositionAttribute),
                  let rect = AXAccess.rect(position: position, dimensions: try reads.value(window, kAXSizeAttribute)),
                  !rect.isEmpty else { return nil }
            return rect
        }
        if let window = try reads.value(endpoint, kAXWindowAttribute), CFGetTypeID(window) == AXUIElementGetTypeID(),
           let rect = try frame(of: unsafeDowncast(window, to: AXUIElement.self)) {
            return rect
        }
        // AXWindow may name the presenting document. Inspect only the service's
        // declared windows, by the endpoint's existing address, without visiting content.
        let root = AXUIElementCreateApplication(pid)
        guard let windows = try reads.page(root, kAXWindowsAttribute, limit: 32) else { return nil }
        var matched: CGRect?
        for window in windows {
            if let rect = try frame(of: window) {
                if let matched, matched != rect { return nil }
                matched = rect
            }
        }
        return reads.now() < reads.deadline ? matched : nil
    }

    enum SheetControl: Equatable {
        case button, search, file(URL)

        var fileURL: URL? {
            if case .file(let url) = self { return url }
            return nil
        }
    }

    struct Hit {
        let element: AXUIElement
        let observedForeignPID: pid_t?
        var sheetControl: SheetControl?

        init(_ element: AXUIElement, observedForeignPID: pid_t? = nil, sheetControl: SheetControl? = nil) {
            self.element = element
            self.observedForeignPID = observedForeignPID
            self.sheetControl = sheetControl
        }
    }

    static func sheetPointerControl(_ node: AXUIElement, role: String?, using reads: Reads) throws -> SheetControl? {
        if role == kAXButtonRole {
            return try reads.read(node, { reads.actions(node) })?.contains(kAXPressAction) == true ? .button : nil
        }
        guard role == nil || role == kAXTextFieldRole else { return nil }
        if try reads.value(node, kAXSubroleAttribute) as? String == kAXSearchFieldSubrole { return .search }
        // In column view the filename is a selectable text field inside a list item.
        guard role == kAXTextFieldRole, let url = try reads.value(node, kAXURLAttribute) as? URL, url.isFileURL,
              try reads.value(node, kAXSelectedAttribute) is Bool else { return nil }
        func parent(_ element: AXUIElement) throws -> AXUIElement? {
            guard let raw = try reads.value(element, kAXParentAttribute), CFGetTypeID(raw) == AXUIElementGetTypeID()
            else { return nil }
            return unsafeDowncast(raw, to: AXUIElement.self)
        }
        guard let item = try parent(node), try reads.value(item, kAXRoleAttribute) as? String == kAXGroupRole,
              let list = try parent(item), try reads.value(list, kAXRoleAttribute) as? String == kAXListRole
        else { return nil }
        return .file(url)
    }

    static func find(_ root: AXUIElement, at point: CGPoint, presenter: pid_t, until limit: TimeInterval) throws -> [Hit] {
        let deadline = min(limit, RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.2)
        return try find(root, at: point, presenter: presenter, using: Reads(deadline: deadline))
    }

    static func find(_ root: AXUIElement, at point: CGPoint, presenter: pid_t, using reads: Reads,
                     scrollViewports: Bool = false, rootRole: String? = nil) throws -> [Hit] {
        let role = try rootRole ?? (reads.value(root, kAXRoleAttribute) as? String)
        let sheet = role == kAXSheetRole
        if role != kAXWindowRole && !sheet {
            guard role == kAXGroupRole, try reads.value(root, kAXSubroleAttribute) as? String == "AXHostingView"
            else { return [] }
        }
        RequestDiagnostics.metrics?.count(.hostedPointerSearch)
        var pending = [root], seen = [AXUIElement](), hits = [Hit]()
        var hasRemoteContent = false, viewports = [Hit]()
        var incomplete = false
        while let node = pending.popLast() {
            try RequestDiagnostics.checkCancellation()
            if seen.count >= 96 || reads.now() >= reads.deadline {
                incomplete = true
                break
            }
            if seen.contains(where: { CFEqual($0, node) }) { continue }
            seen.append(node)
            guard let position = try reads.value(node, kAXPositionAttribute),
                  let frame = AXAccess.rect(position: position, dimensions: try reads.value(node, kAXSizeAttribute))
            else { incomplete = true; continue }
            if frame.isEmpty {
                // A collapsed divider away from this point cannot cover it.
                // Its exact boundary may still represent a tracking region.
                if (frame.minX...frame.maxX).contains(point.x), (frame.minY...frame.maxY).contains(point.y) {
                    incomplete = true
                }
                continue
            }
            guard frame.contains(point) else { continue }
            guard let pid = try reads.read(node, { reads.process(node) }) else { incomplete = true; continue }
            if try reads.value(node, kAXHiddenAttribute) as? Bool == true { continue }
            hasRemoteContent = hasRemoteContent || pid != presenter
            let isRoot = CFEqual(node, root)
            let nodeRole = isRoot ? role : try reads.value(node, kAXRoleAttribute) as? String
            if scrollViewports {
                let hit = Hit(node, observedForeignPID: pid != presenter ? pid : nil)
                switch nodeRole {
                case kAXScrollAreaRole:
                    // The viewport receives the wheel. Reading its rows can itself scroll it.
                    viewports.append(hit)
                    continue
                case kAXGroupRole, kAXWindowRole, kAXSplitGroupRole, kAXSheetRole:
                    break
                default:
                    // A separate visible branch at this point can contradict the viewport's receiver.
                    if nodeRole == nil { incomplete = true } else { hits.append(hit) }
                    continue
                }
            }
            let children: [AXUIElement]?
            switch nodeRole {
            case kAXSheetRole where sheet && isRoot:
                children = try reads.page(node, kAXVisibleChildrenAttribute, limit: 64)
                    ?? reads.page(node, kAXChildrenAttribute, limit: 64)
            case kAXBrowserRole where sheet:
                children = try reads.page(node, kAXVisibleChildrenAttribute, limit: 64)
                    ?? reads.page(node, kAXChildrenAttribute, limit: 64)
            case kAXTableRole, kAXListRole, kAXOutlineRole:
                children = try reads.page(node, kAXVisibleRowsAttribute, limit: 96)
                    ?? reads.page(node, kAXVisibleChildrenAttribute, limit: 96)
            case kAXGroupRole, kAXWindowRole, kAXSplitGroupRole, kAXScrollAreaRole:
                children = try reads.page(node, kAXVisibleChildrenAttribute, limit: 64)
                    ?? reads.page(node, kAXChildrenAttribute, limit: 64)
            default:
                // The concrete hit is evidence for the receiver resolver. In
                // particular a WebArea retains its existing host-forwarding rules.
                var hit = Hit(node, observedForeignPID: pid != presenter ? pid : nil)
                if sheet, pid != presenter {
                    // This is a candidate in the sheet's visible tree. Resolution
                    // still checks its service, original document and event window.
                    guard let control = try sheetPointerControl(node, role: nodeRole, using: reads)
                    else { incomplete = true; continue }
                    hit.sheetControl = control
                } else if nodeRole == nil {
                    incomplete = true
                    continue
                }
                hits.append(hit)
                continue
            }
            if let children { pending.append(contentsOf: children) }
            else { incomplete = true }
        }
        if scrollViewports {
            guard viewports.contains(where: { $0.observedForeignPID != nil }) else { return [] }
            hits.append(contentsOf: viewports)
        }
        guard hasRemoteContent else { return [] }
        guard !incomplete, !hits.isEmpty else {
            throw DriverError("the original hosting view did not identify the content at this point", code: .inputUnavailable)
        }
        return hits
    }
}
