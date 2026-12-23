// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Negative probes only keep the caller waiting. Only the full route-specific
/// check can establish readiness or authorize the end of a preparation.
@MainActor struct NativeReceiverWait {
    enum Outcome { case ready, unchanged, unavailable }
    typealias Probe = () throws -> Bool?
    var now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    var pause: (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    private let interval: TimeInterval = 0.025
    static let focusWindow: TimeInterval = 1.25
    private static let responsiveFocusWindow: TimeInterval = 0.18
    // A delayed AXPress callback was observed up to 2 s after the press,
    // while the former second setter was waiting. This is a separate effect.
    static let pressWindow: TimeInterval = 2

    /// A cheap sample can time out while the application is busy. Check
    /// actual readiness first. Only a missing answer can be sampled again,
    /// and only once. A witnessed transition always retires this handoff.
    private func inspect(_ probe: Probe, verify: () throws -> Bool) throws -> Outcome {
        let same = try probe()
        if same == true { return .unchanged }
        if try verify() { return .ready }
        if same == nil, try probe() == true { return .unchanged }
        return .unavailable
    }

    /// Count observation already paid by the preceding preparation.
    func observeHandoff(until notBefore: TimeInterval, unchanged: Probe, verify: () throws -> Bool) async throws
        -> Outcome
    {
        // Preserve time for the remaining input routes. A tight deadline
        // withdraws only the optional press, not the original preparation.
        if let deadline = RequestDiagnostics.deadline, deadline - max(now(), notBefore) < Self.focusWindow {
            return .unavailable
        }
        return try await observe(until: notBefore, unchanged: unchanged, verify: verify)
    }

    func observe(until notBefore: TimeInterval, unchanged: Probe, verify: () throws -> Bool) async throws -> Outcome {
        while now() < notBefore {
            try RequestDiagnostics.checkCancellation()
            try await pause(min(interval, max(0, notBefore - now())))
            try RequestDiagnostics.checkCancellation()
            let result = try inspect(unchanged, verify: verify)
            if result != .unchanged { return result }
        }
        return .unchanged
    }

    /// An inconclusive probe restores ordinary preparation. The last check
    /// belongs to the consuming route even when no observation time remains.
    func resume(until end: TimeInterval, unchanged: Probe, verify: () throws -> Bool) async throws -> Outcome {
        try RequestDiagnostics.checkCancellation()
        let current = try inspect(unchanged, verify: verify)
        guard current == .unchanged else { return current }
        if let deadline = RequestDiagnostics.deadline, end > now(), deadline <= end { return .unavailable }
        let result = try await observe(until: end, unchanged: unchanged, verify: verify)
        guard result == .unchanged else { return result }
        if try verify() { return .ready }
        return try inspect(unchanged, verify: verify)
    }

    /// First phase after each AX request. Only a responsive, unchanged
    /// editor may advance early. Time spent verifying counts toward
    /// the next route's deadline. A sent press has its own longer lifetime.
    func poll(
        unchanged: Probe? = nil, editorState: () throws -> NativeReceiverFocusProbe.EditorState? = { nil },
        verify: () throws -> Bool
    ) async throws -> (outcome: Outcome, observeUntil: TimeInterval) {
        let began = now()
        let end = began + Self.focusWindow
        let rounds = 12
        var stable = unchanged != nil
        var responsive = true
        var verified = false
        var checkCost: TimeInterval = 0
        var initial: NativeReceiverFocusProbe.EditorState?
        func sample() throws -> Bool? {
            let same = try unchanged?()
            if same == nil { responsive = false }
            return same
        }
        func checked() throws -> Bool {
            verified = true
            let before = now()
            defer { checkCost = max(checkCost, now() - before) }
            return try verify()
        }
        for index in 0..<rounds {
            try RequestDiagnostics.checkCancellation()
            let start = now()
            verified = false
            if index > 0, stable {
                let result = try inspect(sample, verify: checked)
                if result == .ready { return (.ready, end) }
                stable = result == .unchanged
            }
            // Keep two initial checks, a midpoint and a final full sample.
            // Do not extrapolate a slow AX timeout into many seconds of sleep.
            let checkpoint = index < 2 || index == rounds / 2 || index == rounds - 1
            var delay = interval
            if !stable || checkpoint || checkCost > 4 * interval {
                if !verified, try checked() { return (.ready, end) }
                if index == 0, stable, checkCost <= 4 * interval { initial = try editorState() }
                if index == 1, stable, responsive, let initial, checkCost <= 4 * interval {
                    let early = began + Self.responsiveFocusWindow
                    let result = try await resume(until: early, unchanged: sample, verify: checked)
                    if result == .ready { return (result, early) }
                    if result == .unchanged, responsive, checkCost <= 4 * interval, try editorState() == initial {
                        return (result, early)
                    }
                    // A changing editor or slow response retires only the shortcut.
                    // A lost receiver also retires the cross-route handoff.
                    stable = result == .unchanged
                }
            } else {
                // The old cadence included validation *and* the interval.
                // Return the measured cost to the wait instead of moving a
                // subsequent mutation earlier by the cost of skipped checks.
                delay += max(0, checkCost - (now() - start))
            }
            if index < rounds - 1 {
                if let deadline = RequestDiagnostics.deadline { delay = min(delay, max(0, deadline - now())) }
                try await pause(delay)
            }
        }
        return (stable ? .unchanged : .unavailable, end)
    }
}
