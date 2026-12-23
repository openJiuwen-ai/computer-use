// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// A separate, explicit request on the original read lease. Ordinary inspect and
/// capture calls never enter window preparation or dispatch mouse/keyboard input.
@MainActor enum NativeObservationPreparation {
    static func run(
        _ raw: Any?, operation: (Any?) throws -> NativeOperation,
        resolve: (Any) throws -> NativeGlobalClickTarget, onEffect: @escaping () -> Void
    ) async throws -> [String: Any] {
        let fields = try object(raw, keys: ["operation", "target"])
        let op = try operation(fields["operation"])
        let target = try NativeTarget(fields["target"])
        guard !op.writable, op.intent == "read", target.instance != nil, target.rootWindow != nil,
              target.surface != nil, target.node == nil, target.capture == nil,
              NSDictionary(dictionary: op.target).isEqual(to: target.wire) else {
            throw DriverError("observation preparation requires the original window read scope", code: .invalidRequest)
        }
        try op.check()
        let lease = try await DesktopLease.acquire(until: op.deadline)
        defer { lease.release() }
        try op.check()
        let window = try resolve(["target": target.wire, "point": NSNull()] as [String: Any])
        var activation = "notRequested", raise = "notRequested", foreground = false
        do {
            _ = try await window.prepareWindow(
                at: .zero, keyboard: true, check: { try op.check() },
                onCleanupUnknown: { op.recordUnconfirmedCleanup(); onEffect() }
            ) { change in
                onEffect()
                switch change {
                case .activate, .activateAX: activation = "requested"
                case .restore, .raise, .select: raise = "requested"
                }
            }
            foreground = true
        } catch let error as DriverError where error.code == .inputUnavailable {
            // Some panels are readable but cannot become key. Preserve the
            // observation and let the caller see that activation was unconfirmed.
            if raise == "notRequested" { raise = "unknown" }
        }
        try op.check()
        return [
            "kind": "observationPreparation", "binding": target.wire,
            "activation": activation, "raiseStatus": raise, "foreground": foreground, "redraw": "unknown"
        ]
    }
}
