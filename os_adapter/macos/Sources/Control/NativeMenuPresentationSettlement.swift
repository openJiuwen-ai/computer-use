// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// A bounded read-only wait for an existing menu's natural presentation end.
/// Still-open and unknown results are observations, never input failures.
@MainActor enum NativeMenuPresentationSettlement {
    struct Result {
        let samples: Int
        let elapsed: TimeInterval
        let stillPresented: Bool
    }

    /// A clicked window (typically a menu) can disappear before its owner
    /// presents the next dialog. Share the existing half-second interval
    /// with the caller's observation. Stable windows get no extra wait.
    static func afterWithdrawal(
        window: CGWindowID, released: TimeInterval, deadline: TimeInterval,
        visible: () -> Set<CGWindowID>?, stillOriginal: () -> Bool,
        check: () throws -> Void, now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        pause: (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    ) async throws {
        let until = min(released + 0.5, deadline - 0.15)
        guard now() < until, stillOriginal(), visible()?.contains(window) == false else { return }
        _ = try await wait(initiallyPresented: stillOriginal(), deadline: until, check: check,
                           presented: stillOriginal, now: now, pause: pause)
    }

    static func wait(
        initiallyPresented: Bool, deadline: TimeInterval,
        check: () throws -> Void, presented: () throws -> Bool,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        pause: (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    ) async throws -> Result {
        let started = now(), until = min(deadline, started + 0.5)
        var pending = initiallyPresented, samples = 0
        while pending, now() < until {
            try check()
            try await pause(min(0.05, max(0, until - now())))
            try check()
            pending = try presented()
            samples += 1
        }
        return Result(samples: samples, elapsed: now() - started, stillPresented: pending)
    }
}
