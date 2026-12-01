// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import CryptoKit

/// Opt in a settled, ordinary AppKit table selection. The real workspace,
/// selected row, focused control and possible presentations are sampled again
/// by the last holder, which can be a different driver.
@MainActor enum NativeRowActivityCleanup {
    struct Selection {
        let process: NativeProcessIdentity
        let row: AXUIElement
        let point: NativeSharedApplicationUse.RowPoint
    }

    struct Selected {
        typealias Address = NativeSharedApplicationUse.RowWitness.Address
        let identifier: Data?
        let index: Int?

        var address: Address? { identifier.map(Address.identifier) ?? index.map(Address.index) }

        func confirms(_ address: Address?, sameHolder: Bool) -> Bool {
            switch address {
            case .identifier(let original): return identifier == original
            case .index(let original): return index == original
            case nil: return sameHolder
            }
        }
    }

    /// The optional identity fields travel with the existing selection read. A
    /// provider without a batch can still confirm the selecting driver's own row.
    static func selected(_ row: AXUIElement, until deadline: TimeInterval) -> Selected? {
        let fields = [kAXSelectedAttribute, kAXIdentifierAttribute, kAXIndexAttribute]
        let result = try? AXMessaging.read(row, until: deadline) { AXAttributeReader.API().batch(row, fields) }
        if let (status, raw) = result, status == .success, let values = raw as? [Any],
           values.count == fields.count, let isSelected = values[0] as? Bool {
            guard isSelected else { return nil }
            let identifier = (values[1] as? String).flatMap { $0.isEmpty ? nil : Data(SHA256.hash(data: Data($0.utf8))) }
            let index = (values[2] as? Int).flatMap { $0 >= 0 ? $0 : nil }
            return Selected(identifier: identifier, index: index)
        }
        let selected = try? AXMessaging.read(row, until: deadline) { AXAccess.read(row, kAXSelectedAttribute).value as? Bool }
        return selected == true ? Selected(identifier: nil, index: nil) : nil
    }

    static func visibleWindowIDs(of pid: pid_t) -> [CGWindowID]? {
        guard let windows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]]
        else { return nil }
        let owned = windows.filter { ($0[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid }
        let ids = owned.compactMap { $0[kCGWindowNumber as String] as? CGWindowID }
        return ids.count == owned.count ? ids : nil
    }

    static func ineligibility(
        _ process: NativeProcessIdentity, point: NativeSharedApplicationUse.RowPoint, witness: NativeSharedApplicationUse.RowWitness,
        holder: NativeSharedApplicationUse, until cleanupDeadline: TimeInterval
    ) -> String? {
        guard let retained = holder.retainedRow else { return "originalRowUnconfirmed" }
        let deadline = min(cleanupDeadline, ProcessInfo.processInfo.systemUptime + 0.2)
        guard SyntheticFocusEvents.compatibilityEnabled, CGPreflightPostEventAccess(), AXIsProcessTrusted(),
              (try? BackgroundTarget.validateDesktop(input: true)) != nil,
              NativeProcessIdentity.read(process.pid) == process,
              let front = NSWorkspace.shared.frontmostApplication, front.processIdentifier != process.pid,
              let info = WindowServerInfo.window(point.window).flatMap(NativeInputWindowQuery.row), info.pid == process.pid,
              let visible = visibleWindowIDs(of: process.pid) else { return "desktopOrOwnerUnavailable" }
        guard visible == [point.window] else { return "otherVisibleWindow" }
        func read<T>(_ node: AXUIElement, _ request: () -> T?) -> T? {
            try? AXMessaging.read(node, until: deadline, request)
        }
        func value(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
            read(node) { AXAccess.read(node, key).value }
        }
        func element(_ node: AXUIElement, _ key: String) -> AXUIElement? {
            read(node) { AXAccess.element(node, key) }
        }
        let root = AXUIElementCreateApplication(process.pid)
        guard value(root, kAXFrontmostAttribute) as? Bool == true else { return "windowOrFocusUnconfirmed" }
        let all: [AXUIElement]? = read(root) {
            var list: CFArray?
            guard AXUIElementCopyAttributeValues(root, kAXWindowsAttribute as CFString, 0, 2, &list) == .success
            else { return nil }
            return list as? [AXUIElement]
        }
        guard let all, all.count == 1, let window = all.first,
              read(window, { BackgroundEvents.nativeWindowID(window) }) == point.window,
              value(window, kAXSubroleAttribute) as? String == kAXStandardWindowSubrole,
              value(window, kAXModalAttribute) as? Bool == false,
              let key = element(root, kAXFocusedWindowAttribute), CFEqual(window, key),
              let focus = element(root, kAXFocusedUIElementAttribute) else { return "windowOrFocusUnconfirmed" }
        func selectedRow(for hit: AXUIElement) -> AXUIElement? {
            NativeRowClickReceiver.row(
                for: hit, in: window, pid: process.pid, role: { value($0, kAXRoleAttribute) as? String },
                parent: { element($0, kAXParentAttribute) }, selected: { value($0, kAXSelectedAttribute) as? Bool },
                owner: { element($0, kAXWindowAttribute) },
                process: { node in read(node) { BackgroundEvents.accessibilityProcessID(node) } },
                ownsPress: { node in read(node) { NativeRowClickReceiver.ownsPress(node) } ?? false })
        }
        let location = CGPoint(x: info.frame.minX + point.x, y: info.frame.minY + point.y)
        guard info.frame.contains(location),
              let hit = read(root, { NativeInputWindowQuery.pointHit(at: location, in: root).element }),
              let row = selectedRow(for: hit), CFEqual(row, retained),
              let current = selected(row, until: deadline),
              let table = element(row, kAXParentAttribute) else { return "rowSelectionUnconfirmed" }
        guard current.confirms(witness.address, sameHolder: witness.holderID == holder.holderID) else { return "originalRowUnconfirmed" }
        let originalFocus = CFEqual(focus, table) || CFEqual(focus, window) || CFEqual(focus, row)
            || selectedRow(for: focus).map { CFEqual($0, row) } == true
        return originalFocus ? nil : "focusMoved"
    }
}
