// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// During launch, a focused AXWindow and multiple on-screen documents
/// can precede a provider's first nonempty AXWindows declaration. A focus
/// hint cannot stand in for the missing document's root.
@MainActor enum NativeWindowPublication {
    static func pending(
        pid: pid_t, startedAt: TimeInterval, native: [NativeWindows.Window], ax: [NativeApplicationReader.Window]
    ) -> NativeProcessIdentity? {
        guard native.count > 1, !ax.isEmpty, !ax.contains(where: \.applicationDeclared),
            let process = native.first(where: { $0.process.pid == pid })?.process
        else { return nil }
        let age = startedAt - Double(process.seconds) - Double(process.microseconds) / 1_000_000
        guard age >= 0, age < 1 else { return nil }
        let visible = Set(native.lazy.filter {
            $0.process == process && $0.onScreen && $0.level == Int(CGWindowLevelForKey(.normalWindow))
        }.map { $0.mapping.id })
        let hints = Set(ax.compactMap(\.nativeID))
        guard !hints.isDisjoint(with: visible), !visible.isSubset(of: hints) else { return nil }
        return process
    }

    static func published(_ pid: pid_t, until deadline: TimeInterval) throws -> Bool? {
        let app = AXUIElementCreateApplication(pid)
        return try AXMessaging.read(app, until: deadline) {
            var count = CFIndex(0)
            guard AXUIElementGetAttributeValueCount(app, kAXWindowsAttribute as CFString, &count) == .success,
                count >= 0 else { return nil }
            return count > 0
        }
    }

    /// The cheap count only wakes ordinary catalogue collection. It cannot
    /// bind a root. Keep time for that collection and the requested content.
    static func wait(
        _ process: NativeProcessIdentity, deadline: TimeInterval,
        identify: (pid_t) -> NativeProcessIdentity?, published: @MainActor (pid_t, TimeInterval) throws -> Bool?,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        sleep: @MainActor (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    ) async throws -> Bool {
        let start = now()
        let latestCollection = deadline - 0.25
        let until = min(latestCollection, start + 0.35)
        // Schedule from entry. Adding intervals to each AX round trip can
        // use up the entire wait before the last document is published.
        for offset in [0.0, 0.025, 0.070, 0.130, 0.210, 0.310] {
            try RequestDiagnostics.checkCancellation()
            let pause = start + offset - now()
            guard start + offset + 0.005 < until else { break }
            if pause > 0 { try await sleep(pause) }
            try RequestDiagnostics.checkCancellation()
            guard now() < until, let actual = identify(process.pid) else { break }
            guard actual == process else {
                throw DriverError("application changed during window discovery", code: .staleTarget)
            }
            guard let ready = try published(process.pid, min(until, now() + 0.035)) else { break }
            if ready { return now() < latestCollection }
        }
        return false
    }
}
