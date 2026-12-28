// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Keep directed gestures and borrowed resources close to their requested
/// durations even when the system coalesces ordinary timers.
@MainActor enum NativeDirectedInputDelay {
    static func wait(
        _ milliseconds: Int,
        makeTimer: (DispatchSource.TimerFlags) -> DispatchSourceTimer = {
            DispatchSource.makeTimerSource(flags: $0, queue: .global(qos: .userInitiated))
        }
    ) async throws {
        try Task.checkCancellation()
        let deadline = DispatchTime.now() + .milliseconds(milliseconds)
        let timer = makeTimer(.strict)
        let (stream, wake) = AsyncStream<Void>.makeStream()
        timer.schedule(deadline: deadline, leeway: .milliseconds(1))
        timer.setEventHandler { @Sendable in wake.finish() }
        timer.activate()
        defer { timer.cancel() }

        // Ending the stream wakes the waiter. Cancellation also ends next()
        // and is checked before returning to the event's live owner checks.
        var waiter = stream.makeAsyncIterator()
        _ = await waiter.next()
        try Task.checkCancellation()
        let now = DispatchTime.now()
        if now < deadline {
            try await Task.sleep(nanoseconds: deadline.uptimeNanoseconds - now.uptimeNanoseconds)
        }
    }

    /// Hold the lease through delivery even when the operation was cancelled.
    /// A precise wait can shorten the extra time a user's input is exposed to
    /// a borrowed window, but never the original minimum interval.
    static func settleDelivery(
        prompt: Bool = false, minimumMs: Int = 30, since release: DispatchTime? = nil, fallbackQueue: DispatchQueue = .main,
        waitPrecisely: @MainActor (Int) async throws -> Void = { try await wait($0) }
    ) async {
        let now = DispatchTime.now()
        let deadline = (release ?? now) + .milliseconds(minimumMs)
        guard now < deadline else { return }
        if prompt {
            let remaining = deadline.uptimeNanoseconds - now.uptimeNanoseconds
            try? await waitPrecisely(Int((remaining + 999_999) / 1_000_000))
            if DispatchTime.now() >= deadline { return }
        }
        // A cancelled or early wake still owes the rest of the original
        // interval, including during graceful EOF/signal/deadline shutdown.
        await withCheckedContinuation { continuation in
            fallbackQueue.asyncAfter(deadline: deadline) { continuation.resume() }
        }
    }
}
