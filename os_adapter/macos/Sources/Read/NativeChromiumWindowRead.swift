// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor final class NativeChromiumWindowRead {
    /// Local layout-key pairs can be queued after their releases. The old full
    /// selection, or a caret part-way through the input, is a reason to look
    /// again. Neither one proves that a page accepted or rejected an edit.
    struct Replacement {
        let editor: AXUIElement
        let length: Int
        let posted: ClosedRange<TimeInterval>

        @MainActor func selection(until deadline: TimeInterval) throws -> CFRange? {
            let cutoff = min(deadline, ProcessInfo.processInfo.systemUptime + 0.025)
            return try AXMessaging.read(editor, until: cutoff) {
                var raw: CFTypeRef?
                guard AXUIElementCopyAttributeValue(editor, kAXSelectedTextRangeAttribute as CFString, &raw) == .success,
                    let raw, CFGetTypeID(raw) == AXValueGetTypeID() else { return nil }
                var range = CFRange()
                guard AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range),
                    range.location >= 0, range.length >= 0 else { return nil }
                return range
            }
        }

        @MainActor func settle(
            until deadline: TimeInterval, clock: () -> TimeInterval,
            selection: () throws -> CFRange?, refresh: () -> Outcome,
            pause: (TimeInterval) async throws -> Void = {
                try await NativeDirectedInputDelay.wait(Int(($0 * 1000).rounded(.up)))
            }
        ) async throws -> Bool {
            let start = clock()
            // A delayed reader gets no new allowance. Keep most of the original
            // budget for collecting the actual window, including vetoed edits.
            let limit = min(posted.upperBound + 0.43, start + (deadline - start) / 4)
            var attempts = 0
            defer {
                if attempts > 0, NativeMetrics.spansEnabled {
                    diagnose(["kind": "editor_publication_wait", "queries": attempts, "elapsedMs": (clock() - start) * 1000])
                }
            }
            // Poll slowly enough to avoid repeated AX hit tests per rendered
            // frame, with one last publication near the dispatch cutoff.
            for gap in [0.04, 0.075, 0.1, 0.105, 0.11] {
                try RequestDiagnostics.checkCancellation()
                guard limit - clock() >= 0.02, let range = try selection(),
                    range.location == 0 && range.length > 0
                        || range.length == 0 && range.location < length else { break }
                // A selection still at the beginning can be waiting for the first
                // content key. A partial commit may be waiting for the last one.
                // Do not restart either clock after key-up or during the read.
                let cutoff = range.location == 0 ? min(limit, posted.lowerBound + 0.43) : limit
                let delay = min(gap, cutoff - clock())
                guard delay > 0 else { break }
                try await pause(delay)
                try RequestDiagnostics.checkCancellation()
                attempts += 1
                guard deadline - clock() > NativeChromiumWindowRead.minimumBudget, refresh() == .queried else { break }
            }
            return attempts > 0
        }
    }

    struct Input {
        let process: NativeProcessIdentity
        let window: CGWindowID
        weak var pairedClick: NativeOperation?
        var replacement: Replacement?
    }
    private var pending: [String: [CGWindowID: Input]] = [:]
    let recentPaste = NativeRecentWindowPaste()

    func record(_ input: Input, scope: String) {
        pending[scope, default: [:]][input.window] = input
    }
    // A paired edit can finish before an occluded local renderer publishes its
    // text to AX. The read still owns window identity, coverage and budget.
    static func afterKeyboard(
        _ kind: NativeKeyboardIntent.Kind, localWebEditor: Bool, foreground: Bool, noChange: Bool
    ) -> Bool {
        switch kind {
        case .key, .paste: return true
        case .insert, .replace: return localWebEditor && !foreground && !noChange
        case .focus: return false
        }
    }

    struct ClickScope {
        let scope: String
        let updates: NativeChromiumWindowRead
        weak var operation: NativeOperation?
    }

    // Coupled only to the completed local mouse pair. The existing read side
    // owns the document, app, coverage and idle checks for one optional query.
    func recordPairedClick(_ request: NativePointerIntent, input: Input, scope: String,
                           recipientPID: pid_t, recipientWindow: CGWindowID, remote: Bool) {
        guard request.kind == .click, request.count == 1, request.button == "left", !remote,
            input.process.pid == recipientPID, input.window == recipientWindow else { return }
        record(input, scope: scope)
    }

    func retire(_ scope: String) {
        pending.removeValue(forKey: scope)
        recentPaste.retire(scope)
    }

    enum Outcome { case deferred, inapplicable, queried }
    private static let minimumBudget: TimeInterval = 0.10

    @discardableResult func observe(
        _ scope: String, preserveRefresh: Bool = false, target: () -> Input?, sample: (Input) -> Outcome
    ) -> Input? {
        guard let windows = pending[scope], let input = target(), let change = windows[input.window],
            change.process == input.process else { return nil }
        let outcome = sample(change)
        guard outcome != .deferred else { return nil }
        if preserveRefresh {
            // The automatic write result is itself delivered to the caller.
            // Use the editor hint here, keeping only the ordinary window refresh
            // for a later explicit observation.
            pending[scope]?[input.window]?.replacement = nil
        } else {
            pending[scope]?.removeValue(forKey: input.window)
            if pending[scope]?.isEmpty == true { pending.removeValue(forKey: scope) }
        }
        return outcome == .queried ? change : nil
    }

    static func whenIdle(remaining: TimeInterval, pairedClick: NativeOperation? = nil,
                         acquire: () -> DesktopLease?, sample: () -> Outcome) -> Outcome {
        guard remaining > minimumBudget else { return .deferred }
        // The click keeps the desktop through its automatic observation. Only
        // its completed pair can sample here, without relocking or releasing it.
        if pairedClick?.state == .observingClick { return sample() }
        guard let lease = acquire() else { return .deferred }
        defer { lease.release() }
        return sample()
    }

    /// WindowServer and AX application hit tests use top-left screen coordinates. Other
    /// applications can cover the point without owning the application-local answer.
    static func coveredContentPoint(
        _ rows: [[String: Any]], pid: pid_t, window: CGWindowID,
        displays: () throws -> [CGRect]
    ) throws -> CGPoint? {
        guard let index = rows.firstIndex(where: { ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == window }),
            rows[index][kCGWindowLayer as String] as? Int == 0,
            let target = NativeInputWindowQuery.row(rows[index]), target.pid == pid else { return nil }
        let center = CGPoint(x: target.frame.midX, y: target.frame.midY)
        let preceding = rows[..<index]
        func isCover(_ row: [String: Any]) -> Bool {
            row[kCGWindowLayer as String] as? Int == 0 && (row[kCGWindowAlpha as String] as? NSNumber)?.doubleValue != 0
        }
        var centerBlocked = false, centerCovered = false
        for raw in preceding {
            guard let above = NativeInputWindowQuery.row(raw), above.frame.contains(center) else { continue }
            if above.pid == pid {
                centerBlocked = true
                break
            }
            if isCover(raw) { centerCovered = true }
        }
        if !centerBlocked { return centerCovered ? center : nil }

        // Convert AppKit's nominal titled content bounds (bottom-left) to the AX/WS
        // top-left coordinate system. The alternate point stays inside the body.
        let local = CGRect(origin: .zero, size: target.frame.size)
        let body = NSWindow.contentRect(forFrameRect: local, styleMask: .titled)
        guard body.width > 2, body.height > 2 else { return nil }
        let interior = CGRect(x: target.frame.minX + body.minX, y: target.frame.minY + local.maxY - body.maxY,
                              width: body.width, height: body.height).insetBy(dx: 1, dy: 1)
        var regions = [interior], covers = [CGRect]()
        for raw in preceding {
            guard let above = NativeInputWindowQuery.row(raw) else { continue }
            let overlap = interior.intersection(above.frame)
            guard !overlap.isEmpty else { continue }
            if above.pid == pid {
                regions = regions.flatMap { WindowGeometry.uncoveredParts(of: $0, excluding: overlap) }
                // Never retain a partial subtraction when many windows fragment the region.
                guard !regions.isEmpty else { return nil }
                guard regions.count <= 256 else {
                    throw DriverError("window overlap exceeded the optional AX read budget", code: .observationIncomplete)
                }
            } else if isCover(raw) {
                covers.append(overlap)
            }
        }
        guard !covers.isEmpty else { return nil }
        let screens = try displays()
        var best: CGPoint?, clearance: CGFloat = 0
        for cover in covers {
            for region in regions {
                let covered = region.intersection(cover)
                guard !covered.isEmpty else { continue }
                for screen in screens {
                    let rect = covered.intersection(screen)
                    let span = min(rect.width, rect.height)
                    guard !rect.isEmpty, span > clearance else { continue }
                    // AX encodes the screen point as Float. Narrow seams can round
                    // their midpoint onto a sibling, display boundary or title edge.
                    let point = CGPoint(x: CGFloat(Float(rect.midX)), y: CGFloat(Float(rect.midY)))
                    guard point.x > rect.minX, point.x < rect.maxX,
                        point.y > rect.minY, point.y < rect.maxY else { continue }
                    best = point
                    clearance = span
                }
            }
        }
        return best
    }

    static func refresh(_ input: Input, root: ApplicationElements.Target, deadline: TimeInterval,
                        clock: () -> TimeInterval) -> Outcome {
        let pid = input.process.pid
        guard root.application.processIdentifier == pid, root.role == kAXWindowRole else { return .inapplicable }
        guard deadline - clock() > minimumBudget, !Task.isCancelled,
            let front = NSWorkspace.shared.frontmostApplication?.processIdentifier else { return .deferred }
        guard front != pid else { return .inapplicable }
        return whenIdle(remaining: deadline - clock(), pairedClick: input.pairedClick,
                        acquire: { DesktopLease.tryAcquireForObservation() }) {
            guard !Task.isCancelled,
                let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], 0) as? [[String: Any]]
            else { return .deferred }
            let point: CGPoint
            do {
                guard let selected = try coveredContentPoint(rows, pid: pid, window: input.window, displays: {
                    try DesktopCapture.geometry().displays.map(\.frame)
                }) else { return .inapplicable }
                point = selected
            } catch { return .deferred }
            do {
                guard try NativeWindowWebContent.isLocalWebContent(
                    in: root.element, owner: pid, until: deadline, includeDocumentHost: false)
                else { return .inapplicable }
            } catch { return .deferred }
            guard let current = NSWorkspace.shared.frontmostApplication?.processIdentifier else { return .deferred }
            guard current != pid else { return .inapplicable }
            return requestAXUpdate(pid: pid, at: point, remaining: deadline - clock(), window: input.window, clock: clock)
        }
    }

    @discardableResult
    static func refreshEditorSelection(_ element: AXUIElement, pid: pid_t) -> Bool {
        guard !Task.isCancelled, let frame = AXAccess.frame(element), !frame.isNull, !frame.isInfinite else { return false }
        let remaining = (RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
        return requestAXUpdate(pid: pid, at: CGPoint(x: frame.midX, y: frame.midY), remaining: remaining) == .queried
    }

    static func publicationTimeout(remaining: TimeInterval) -> Float? {
        remaining > minimumBudget ? Float(min(0.05, remaining / 8)) : nil
    }

    // This process-local AX query posts no input and changes no window state.
    // Even a successful query can return an unrelated node. Callers always
    // sample the selection or document again from their original AX object.
    private static func requestAXUpdate(
        pid: pid_t, at point: CGPoint, remaining: TimeInterval, window: CGWindowID? = nil,
        clock: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    ) -> Outcome {
        guard let timeout = publicationTimeout(remaining: remaining) else { return .deferred }
        let app = AXUIElementCreateApplication(pid)
        guard AXUIElementSetMessagingTimeout(app, timeout) == .success else { return .deferred }
        var hit: AXUIElement?
        let began = clock()
        let status = AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &hit)
        if let window, NativeMetrics.spansEnabled {
            diagnose(["kind": "chromium_window_read", "targetPID": pid, "window": window,
                      "status": status.rawValue, "returnedObject": hit != nil, "point": [point.x, point.y],
                      "durationMs": (clock() - began) * 1000])
        }
        return .queried
    }
}
