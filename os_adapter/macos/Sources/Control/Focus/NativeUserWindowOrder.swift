// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Before/after evidence for raising only the user's still-focused ordinary
/// window back above windows promoted by a background process.
@MainActor struct NativeUserWindowOrder {
    typealias Window = NativeWindowOrder.Window
    let user: NativeProcessIdentity
    let focused: NativeForegroundWindow
    let owner: NativeProcessIdentity
    let original: [Window]
    let activity: [UInt32]
    private let cursor: CGPoint?
    private let focusedLeaf: AXUIElement?

    static func rows() -> [[String: Any]]? {
        CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], 0) as? [[String: Any]]
    }

    static func windows(_ rows: [[String: Any]]) -> [Window] {
        NativeWindowOrder.regularWindows(in: rows)
    }

    static func retainsPhysicalPopup(
        pid: pid_t, from observed: [[String: Any]], in latest: [[String: Any]]
    ) -> Bool {
        func popupID(_ rows: [[String: Any]]) -> CGWindowID? {
            let matches = rows.filter { NativePresentedMenu.isPopup($0, of: pid) }
            guard matches.count == 1,
                let id = (matches[0][kCGWindowNumber as String] as? NSNumber)?.uint32Value, id != 0
            else { return nil }
            return id
        }
        guard let original = popupID(observed) else { return false }
        return popupID(latest) == original
    }

    static func inputCounts() -> [UInt32] {
        let types: [CGEventType] = [.leftMouseDown, .rightMouseDown, .otherMouseDown, .leftMouseUp, .rightMouseUp,
            .otherMouseUp, .mouseMoved, .leftMouseDragged, .rightMouseDragged, .otherMouseDragged, .keyDown, .keyUp,
            .flagsChanged, .scrollWheel]
        return types.map { CGEventSource.counterForEventType(.hidSystemState, eventType: $0) }
    }

    static func capture(
        pid: pid_t, front: pid_t, ordered: [Window], activity: [UInt32]? = nil, exactUserContext: Bool = false
    ) -> Self? {
        guard let first = ordered.first, first.pid == front, front != pid,
            ordered.contains(where: { $0.pid == pid && $0.frame.intersects(first.frame) }) else { return nil }
        let initialActivity = activity ?? inputCounts()
        let cursor = exactUserContext ? CGEvent(source: nil)?.location : nil
        let leaf = exactUserContext ? readFocus(front) : nil
        guard let owner = NativeProcessIdentity.read(pid), let user = NativeProcessIdentity.read(front),
            let focused = NativeForegroundWindow.focused(front), focused.id == first.id,
            NSWorkspace.shared.frontmostApplication?.processIdentifier == front, inputCounts() == initialActivity,
            !exactUserContext || (cursor.map({ CGEvent(source: nil)?.location == $0 }) == true
                && leaf.map({ original in readFocus(front).map { CFEqual($0, original) } == true }) == true)
        else { return nil }
        return Self(user: user, focused: focused, owner: owner, original: ordered, activity: initialActivity,
                    cursor: cursor, focusedLeaf: leaf)
    }

    func stillOwned() -> Bool {
        guard NativeProcessIdentity.read(user.pid) == user, NativeProcessIdentity.read(owner.pid) == owner,
            let current = NativeForegroundWindow.focused(user.pid), focused.matches(current)
        else { return false }
        if let focusedLeaf {
            guard current.id == focused.id, CFEqual(current.element, focused.element),
                let leaf = Self.readFocus(user.pid), CFEqual(focusedLeaf, leaf)
            else { return false }
        }
        return hasUserActivityOwnership()
    }

    private static func readFocus(_ pid: pid_t) -> AXUIElement? {
        let application = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(application, 0.05)
        return AXAccess.element(application, kAXFocusedUIElementAttribute)
    }

    private func hasUserActivityOwnership() -> Bool {
        NSWorkspace.shared.frontmostApplication?.processIdentifier == user.pid && Self.inputCounts() == activity
            && cursor.map { CGEvent(source: nil)?.location == $0 } != false
    }

    /// Only windows above the user will be passed by AXRaise. Match them to the
    /// original order and check that all intervening windows stayed in place.
    /// The menu presenter may already have passed a window from another process.
    static func expectedOrder(
        original: [Window], current: [Window], owner: pid_t, opener: CGWindowID?, exactOriginal: Bool = false
    ) -> [Window]? {
        guard let user = original.first, user.pid != owner, let index = current.firstIndex(of: user), index > 0
        else { return nil }
        let raised = current[..<index]
        guard raised.allSatisfy({ $0.pid == owner && $0.frame.intersects(user.frame) }),
            opener.map({ id in raised.contains(where: { $0.id == id }) }) != false
        else { return nil }
        if exactOriginal {
            // Raising the user's window can only put that window first.
            // Everything else must already be in its exact original order.
            return ([user] + raised + current.dropFirst(index + 1)) == original ? original : nil
        }
        let ids = Set(raised.map(\.id))
        guard let last = original.lastIndex(where: { ids.contains($0.id) }), last > 0 else { return nil }
        let span = original[1...last]
        guard span.filter({ ids.contains($0.id) }).elementsEqual(raised) else { return nil }
        let stayed = span.filter { !ids.contains($0.id) }
        guard current.dropFirst(index + 1).starts(with: stayed) else { return nil }
        return [user] + raised + stayed
    }

    /// nil means the action was not invoked. Check ownership and the original
    /// order again at the mutation boundary, then verify the actual stack.
    func restore(
        _ expected: [Window], deadline: TimeInterval, check: () throws -> Void,
        samePopup: (([[String: Any]]) -> Bool)? = nil, onCall: () -> Void
    ) async -> (confirmed: Bool, status: AXError)? {
        func orderMatches(_ rows: [[String: Any]]) -> Bool {
            Self.expectedOrder(
                original: original, current: Self.windows(rows), owner: owner.pid, opener: nil,
                exactOriginal: samePopup != nil) == expected
        }
        guard (try? check()) != nil, stillOwned(), let rows = Self.rows(), orderMatches(rows),
            (try? check()) != nil else { return nil }
        let remaining = min(deadline, RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
        guard remaining > 0 else { return nil }
        var called = false
        let status = NativeInputActivity.$stage.withValue(.cleanup) {
            AXMessaging.performAction(allowCall: {
                guard (try? check()) != nil, hasUserActivityOwnership() else { return false }
                guard let samePopup else { return true }
                var actions: CFArray?
                guard AXUIElementCopyActionNames(focused.element, &actions) == .success,
                    (actions as? [String])?.contains(kAXRaiseAction) == true,
                    let live = Self.rows(), orderMatches(live), samePopup(live), stillOwned(),
                    let latest = Self.rows(), orderMatches(latest),
                    Self.retainsPhysicalPopup(pid: owner.pid, from: live, in: latest)
                else { return false }
                return (try? check()) != nil && hasUserActivityOwnership()
            },
                                      focused.element, kAXRaiseAction as CFString, window: focused.id,
                                      timeout: Float(min(0.05, remaining))) {
                called = true
                onCall()
            }
        }
        guard called else { return nil }
        let restored: Bool? = try? await NativeMenuUnit.waitForEvidence(seconds: 0.075, state: expected, sample: { prefix in
            try check()
            guard let rows = Self.rows() else { return nil }
            if let samePopup {
                guard Self.windows(rows) == prefix, samePopup(rows), stillOwned(),
                    let latest = Self.rows(), Self.windows(latest) == prefix,
                    Self.retainsPhysicalPopup(pid: owner.pid, from: rows, in: latest),
                    hasUserActivityOwnership()
                else { return nil }
                return true
            }
            return Self.windows(rows).starts(with: prefix) ? true : nil
        }, pause: { try await Task.sleep(for: .seconds($0)) })
        return (restored == true, status)
    }
}
