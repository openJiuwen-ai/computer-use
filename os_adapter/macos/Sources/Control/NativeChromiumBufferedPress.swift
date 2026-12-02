// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// A calibrated Chromium button can acknowledge the first release after the
/// system double-click interval. Keep the second pair's real source times
/// while waiting for a fresh renderer hit on the original control.
@MainActor final class NativeChromiumBufferedPress {
    struct MissingReply: Error {}
    private var permitted: (down: CGEvent, up: CGEvent)?
    private let confirm: (TimeInterval) async throws -> Bool

    init(confirm: @escaping (TimeInterval) async throws -> Bool) { self.confirm = confirm }

    func sourceTime(for event: CGEvent) -> CGEventTimestamp? {
        guard let permitted, event === permitted.down || event === permitted.up else { return nil }
        return event.timestamp
    }

    func validate(
        down: CGEvent, up: CGEvent, until gestureDeadline: TimeInterval, interval: TimeInterval,
        checkOnTime: () async throws -> Void
    ) async throws -> TimeInterval {
        let failure = DriverError("the first click was sent; Chromium did not confirm the button under the second press",
                                  code: .inputUnavailable)
        guard ProcessInfo.processInfo.systemUptime <= gestureDeadline else { throw failure }
        let captured = Task { @MainActor in
            // Timestamp each packet when the gesture reaches it. Normal target
            // validation runs concurrently and does not wait for this fallback.
            for event in [down, up] {
                try await Task.sleep(for: .milliseconds(25))
                guard ProcessInfo.processInfo.systemUptime <= gestureDeadline else { return false }
                event.timestamp = DispatchTime.now().uptimeNanoseconds
            }
            return true
        }
        defer { captured.cancel() }
        do {
            try await checkOnTime()
            return gestureDeadline
        } catch is MissingReply {
            guard try await captured.value else { throw failure }
        }
        try Task.checkCancellation()
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, gestureDeadline + min(interval, 0.5))
        guard ProcessInfo.processInfo.systemUptime < deadline, try await confirm(deadline),
              ProcessInfo.processInfo.systemUptime < deadline else { throw failure }
        try Task.checkCancellation()
        permitted = (down, up)
        return deadline
    }
}
