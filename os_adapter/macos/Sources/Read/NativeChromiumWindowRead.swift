// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor final class NativeChromiumWindowRead {
    struct Input {
        let process: NativeProcessIdentity
        let window: CGWindowID
    }
    private var pending: [String: [CGWindowID: NativeProcessIdentity]] = [:]
    struct IsolatedHint {
        let input: Input
        let document: AXUIElement
        let point: CGPoint
        var deferredAutomaticSample = false
    }
    private var isolated = [String: IsolatedHint]()

    func recordIsolated(_ input: Input, scope: String, document: AXUIElement, point: CGPoint) {
        isolated[scope] = IsolatedHint(input: input, document: document, point: point)
    }

    func observeIsolated(_ scope: String, preserveRefresh: Bool, target: () -> Input?, sample: (IsolatedHint) -> Outcome) {
        guard let hint = isolated[scope], !(preserveRefresh && hint.deferredAutomaticSample),
              let current = target(), current.window == hint.input.window, current.process == hint.input.process else { return }
        if sample(hint) == .deferred, preserveRefresh {
            // The automatic suffix could not query. Keep one opportunity for the next explicit read.
            isolated[scope]?.deferredAutomaticSample = true
        } else {
            isolated.removeValue(forKey: scope)
        }
    }

    /// A foreground Chromium renderer can publish its AX tree after this application-local hit.
    /// Fresh content is acquired from the original window once the query returns.
    static func queryIsolated(_ hint: IsolatedHint, deadline: TimeInterval, clock: () -> TimeInterval) -> Outcome {
        let pid = hint.input.process.pid
        guard !Task.isCancelled, deadline - clock() > minimumBudget else { return .deferred }
        guard BackgroundEvents.accessibilityProcessID(hint.document) == pid else { return .inapplicable }
        let cutoff = min(deadline, clock() + 0.025)
        guard let response = try? AXMessaging.read(hint.document, until: cutoff, {
            AXAccess.read(hint.document, "ChromeAXNodeId")
        }) else { return .deferred }
        if case .unavailable = response { return .deferred }
        guard NativeProviderTextValueEvidence.nodeID(response.value as? String) != nil else { return .inapplicable }
        guard BackgroundEvents.inputWindow(at: hint.point) == hint.input.window,
              deadline - clock() > minimumBudget else { return .deferred }
        let app = AXUIElementCreateApplication(pid)
        guard AXUIElementSetMessagingTimeout(app, 0.025) == .success else { return .deferred }
        let hit = NativeInputWindowQuery.pointHit(at: hint.point, in: app)
        // Each caller collects from its original window. The optional hit alone never confirms the app outcome.
        return hit.status == .success ? .queried : .deferred
    }

    let recentPaste = NativeRecentWindowPaste()

    func record(_ input: Input, scope: String) {
        pending[scope, default: [:]][input.window] = input.process
    }
    typealias ClickScope = (scope: String, updates: NativeChromiumWindowRead)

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
        isolated.removeValue(forKey: scope)
        recentPaste.retire(scope)
    }

    enum Outcome { case deferred, inapplicable, queried }
    private static let minimumBudget: TimeInterval = 0.10

    func observe(_ scope: String, preserveRefresh: Bool = false, target: () -> Input?, sample: (Input) -> Outcome) {
        guard let windows = pending[scope], let input = target(), windows[input.window] == input.process,
            sample(input) != .deferred else { return }
        guard !preserveRefresh else { return }
        pending[scope]?.removeValue(forKey: input.window)
        if pending[scope]?.isEmpty == true { pending.removeValue(forKey: scope) }
    }

    static func whenIdle(remaining: TimeInterval, acquire: () -> DesktopLease?, sample: () -> Outcome) -> Outcome {
        guard remaining > minimumBudget, let lease = acquire() else { return .deferred }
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
        return whenIdle(remaining: deadline - clock(), acquire: { DesktopLease.tryAcquireForObservation() }) {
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
                guard try NativeWindowWebContent.published(in: root.element, owner: pid, until: deadline)
                else { return .inapplicable }
            } catch { return .deferred }
            guard let current = NSWorkspace.shared.frontmostApplication?.processIdentifier else { return .deferred }
            guard current != pid else { return .inapplicable }
            let remaining = deadline - clock()
            guard remaining > minimumBudget else { return .deferred }
            let app = AXUIElementCreateApplication(pid)
            guard AXUIElementSetMessagingTimeout(app, Float(min(0.05, remaining / 8))) == .success else { return .deferred }
            var hit: AXUIElement?
            let began = clock()
            let status = AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &hit)
            // The old document, an unrelated window, or no object can be returned.
            // Always acquire the requested tree from its original retained root.
            if NativeMetrics.spansEnabled {
                diagnose(["kind": "chromium_window_read", "targetPID": pid, "window": input.window,
                          "status": status.rawValue, "returnedObject": hit != nil, "point": [point.x, point.y],
                          "durationMs": (clock() - began) * 1000])
            }
            return .queried
        }
    }
}
