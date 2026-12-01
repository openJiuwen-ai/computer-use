// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Keeps the original exact-window read open while one eligible result list
/// settles. Application notifications only wake the local AX probe.
@MainActor final class NativeResultRowSettling {
    typealias Wait = @MainActor (NativeAppObserver.Stamp, Int) async throws -> NativeAppObserver.Stamp?
    enum Probe {
        case pending
        case retired
        case changed(NativeRecycledButtonRows.Change)

        static func inspect(
            originalListChange: () throws -> NativeRecycledButtonRows.Change?,
            editorChanged: () throws -> Bool
        ) rethrows -> Probe {
            if let change = try originalListChange() { return .changed(change) }
            return try editorChanged() ? .retired : .pending
        }
    }
    private struct Plan {
        let stamp: NativeAppObserver.Stamp?
        let probe: @MainActor (TimeInterval) throws -> Probe
        let refresh: @MainActor (NativeRecycledButtonRows.Change, TimeInterval) throws -> NativeCollectedObservation
    }
    private let deadline: TimeInterval
    private let wait: Wait
    private let clock: () -> TimeInterval
    private let sleep: @MainActor (TimeInterval) async throws -> Void
    private var plan: Plan?

    init(
        deadline: TimeInterval, wait: @escaping Wait,
        clock: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        sleep: @escaping @MainActor (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    ) {
        self.deadline = deadline
        self.wait = wait
        self.clock = clock
        self.sleep = sleep
    }

    func stage(
        stamp: NativeAppObserver.Stamp?, probe: @escaping @MainActor (TimeInterval) throws -> Probe,
        refresh: @escaping @MainActor (NativeRecycledButtonRows.Change, TimeInterval) throws -> NativeCollectedObservation
    ) {
        plan = Plan(stamp: stamp, probe: probe, refresh: refresh)
    }

    func settle(original: NativeCollectedObservation) async throws -> NativeCollectedObservation {
        guard let plan else { return original }
        self.plan = nil
        let began = clock()
        // A fast initial read leaves more of the same caller budget for the
        // original list. Spread the probes across that time even if early
        // application notifications arrive in a burst.
        let waitUntil = deadline - 0.175
        let probeLimit = 12
        let minimumInterval = max(0.032, (waitUntil - began) / Double(probeLimit))
        var stamp = plan.stamp
        var probes = 0
        var outcome = "unconfirmed"
        defer {
            if NativeMetrics.spansEnabled {
                diagnose(["kind": "recycled_action_rows_settling_finished", "outcome": outcome, "probes": probes,
                          "elapsedMs": (clock() - began) * 1000, "initialAllowanceMs": (deadline - began) * 1000])
            }
        }
        for _ in 0..<probeLimit {
            try RequestDiagnostics.checkCancellation()
            let before = clock()
            guard waitUntil - before >= 0.015 else { break }
            let tick = min(0.145, waitUntil - before)
            if let previous = stamp {
                do {
                    let next = try await wait(previous, max(1, Int(tick * 1000)))
                    stamp = next.flatMap {
                        $0.session == previous.session && $0.application == previous.application
                            && $0.incarnation == previous.incarnation ? $0 : nil
                    }
                } catch is CancellationError {
                    throw CancellationError()
                } catch is RequestDeadlineExceeded {
                    throw RequestDeadlineExceeded()
                } catch {
                    // The list can still settle without the app-wide hint.
                    stamp = nil
                }
                let remainingTick = min(before + minimumInterval, waitUntil) - clock()
                if remainingTick > 0 { try await sleep(remainingTick) }
            } else {
                try await sleep(tick)
            }
            try RequestDiagnostics.checkCancellation()
            let now = clock()
            guard now < deadline - 0.14 else { break }
            probes += 1
            switch try plan.probe(min(deadline - 0.14, now + 0.09)) {
            case .pending: continue
            case .retired:
                outcome = "editorChanged"
                return original
            case .changed(let change):
                outcome = "changed"
                return try plan.refresh(change, deadline)
            }
        }
        return original
    }
}
