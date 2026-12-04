// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Chromium can acknowledge AX queries while its frame-aligned mouse moves are still queued.
/// An unviewed virtual desktop can go several seconds without a renderer frame. Do not let
/// mouse-up flush the first displacement after we have already approved the destination.
@MainActor final class IsolatedWebDrop {
    private let end: IsolatedObjectTarget
    private let generation: Int
    private let check: () throws -> Void
    private let nearSource: CGFloat
    private var waited = false
    private var calibration: NativeChromiumHitRefresh<AXUIElement>.Calibration?
    private var calibratedPoint: CGPoint?

    init?(end: IsolatedObjectTarget?, from: CGPoint, to: CGPoint?, generation: Int?, check: @escaping () throws -> Void) {
        guard let end, let to, let generation, let element = end.foreground.element,
              NativeProviderTextValueEvidence.nodeID(AXAccess.read(element, "ChromeAXNodeId").value as? String) != nil
        else { return nil }
        self.end = end
        self.generation = generation
        self.check = check
        nearSource = min(12, hypot(to.x - from.x, to.y - from.y) / 2)
    }

    private func query(at point: CGPoint) throws -> NativeChromiumHitRefresh<AXUIElement>? {
        guard let original = end.foreground.element, let rect = AXAccess.frame(original) else { return nil }
        let app = AXUIElementCreateApplication(end.foreground.application.processIdentifier)
        AXUIElementSetMessagingTimeout(app, Float(NativeChromiumHitRefresh<AXUIElement>.pointQueryTimeout))
        return .init(point: point, frame: rect, window: try end.windowFrame(), same: CFEqual, hit: { [check] at in
            try check()
            return NativeInputWindowQuery.pointHit(at: at, in: app).element
        }, bounds: AXAccess.frame)
    }

    func prepare(at point: CGPoint) async throws {
        calibration = try await query(at: point)?.calibrate()
        calibratedPoint = point
    }

    func moved(from press: CGPoint, to point: CGPoint) async throws {
        guard !waited, nearSource > 0, hypot(point.x - press.x, point.y - press.y) >= nearSource else { return }
        waited = true
        // Blink's MainThreadEventQueue has a five-second fallback for a pending
        // frame. A native transfer advertises itself earlier on a responsive page.
        // JS pointer-capture drags have no drag pasteboard and continue after this window.
        try await Self.waitForTransfer(generation: generation,
                                       current: { NSPasteboard(name: .drag).changeCount }, check: check)
    }

    static func waitForTransfer(generation: Int, current: () -> Int, check: () throws -> Void,
                                now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
                                sleep: (Duration) async throws -> Void = { try await Task.sleep(for: $0) }) async throws {
        let deadline = now() + 5.25
        while current() == generation, now() < deadline {
            try check()
            try await sleep(.milliseconds(25))
        }
        try check()
    }

    func confirm(at point: CGPoint) async throws {
        guard let query = try query(at: point) else { return }
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.45)
        if let calibration, calibratedPoint == point {
            guard let hit = try await query.bufferedCenterHit(preferred: calibration, deadline: deadline) else {
                throw DriverError("the renderer did not confirm the original drop receiver", code: .inputUnavailable)
            }
            try end.requireElementReceiver(hit)
        } else if let hit = try await query.confirmInitialHit(until: deadline) {
            try end.requireElementReceiver(hit)
        }
    }
}
