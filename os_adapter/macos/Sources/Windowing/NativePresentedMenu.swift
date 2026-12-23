// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Match a physical tracking popup with the exact menu and document exposed by AX.
@MainActor enum NativePresentedMenu {
    struct Proof: Equatable {
        let process: NativeProcessIdentity
        let document: AXUIElement
        let menu: AXUIElement
        let popup: CGWindowID
    }

    static func isPopup(_ row: [String: Any], of pid: pid_t) -> Bool {
        (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid
            && (row[kCGWindowLayer as String] as? NSNumber)?.intValue == Int(CGWindowLevelForKey(.popUpMenuWindow))
    }

    static func current(
        pid: pid_t, localDocument: AXUIElement? = nil, addressedWindow: AXUIElement? = nil,
        rows: () -> [[String: Any]]? = {
            CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
        }, query: NativeMenuSurfaces.Query = .init(),
        process: (pid_t) -> NativeProcessIdentity? = NativeProcessIdentity.read
    ) -> Proof? {
        // No AX traversal in the usual case where this process has no popup.
        // A cascaded menu needs its own tracking-level proof.
        let popups = rows()?.filter { isPopup($0, of: pid) }
        guard let popups, popups.count == 1, let row = popups.first,
            let id = (row[kCGWindowNumber as String] as? NSNumber)?.uint32Value, id != 0,
            let raw = row[kCGWindowBounds as String] as? NSDictionary,
            let frame = CGRect(dictionaryRepresentation: raw), !frame.isEmpty
        else { return nil }

        // A window-scoped navigation key can address the physical popup
        // itself. List popups can retain AXFocusedWindow on their opener.
        // Do not infer an owner or redirect sibling/element commands.
        if let window = addressedWindow, query.nativeID(window) == id, query.role(window) == kAXWindowRole,
            let lists = query.children(window)?.filter({ query.role($0) == kAXListRole }),
            lists.count == 1, let list = lists.first, query.nativeID(list) == id, let process = process(pid) {
            return Proof(process: process, document: window, menu: list, popup: id)
        }

        let root = query.application(pid)
        query.configure(root)
        guard let hit = query.hit(root, CGPoint(x: frame.midX, y: frame.midY)) else { return nil }
        query.configure(hit)
        let menu: AXUIElement
        switch query.role(hit) {
        case kAXMenuRole: menu = hit
        case kAXMenuItemRole:
            guard let parent = query.parent(hit) else { return nil }
            query.configure(parent)
            guard query.role(parent) == kAXMenuRole else { return nil }
            menu = parent
        default: return nil
        }
        let document: AXUIElement
        if let localDocument {
            guard confirmsLocalDocument(menu, document: localDocument, query: query) else { return nil }
            document = localDocument
        } else {
            guard let owner = query.parent(menu), query.role(owner) == kAXWindowRole,
                query.children(owner)?.contains(where: { CFEqual($0, menu) }) == true
            else { return nil }
            document = owner
        }
        guard let bounds = query.frame(menu, pid), WindowSelection.sameFrame(bounds, frame),
            let process = process(pid)
        else { return nil }
        return Proof(process: process, document: document, menu: menu, popup: id)
    }

    private static func confirmsLocalDocument(
        _ menu: AXUIElement, document: AXUIElement, query: NativeMenuSurfaces.Query
    ) -> Bool {
        guard query.role(document) == kAXWindowRole else { return false }
        var node = menu, seen = [menu]
        let deadline = query.now() + 0.05
        for _ in 0..<40 {
            guard query.now() < deadline, let parent = query.parent(node),
                !seen.contains(where: { CFEqual($0, parent) })
            else { return false }
            query.configure(parent)
            guard query.children(parent)?.contains(where: { CFEqual($0, node) }) == true else { return false }
            if CFEqual(parent, document) { return true }
            guard let role = query.role(parent), !role.isEmpty,
                ![kAXUnknownRole, kAXWindowRole, kAXSheetRole, "AXPopover", kAXMenuBarRole, kAXMenuBarItemRole,
                  kAXApplicationRole].contains(role)
            else { return false }
            seen.append(parent)
            node = parent
        }
        return false
    }
}
