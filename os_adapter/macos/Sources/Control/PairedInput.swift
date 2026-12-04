// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// One operation owns its downs and releases. The delivery closure captures
/// the original route, window, process incarnation and event source.
@MainActor final class PairedInput<Event> {
    private let source: AnyObject?
    private let post: (Event) throws -> Void
    private let postRelease: (Event) throws -> Void
    private let canRelease: () -> Bool
    private let skipped: () -> Void
    private let settle: () async -> Void
    private let settleUnpaired: Bool
    private var held: [Event] = []
    private var released = false
    private var releaseUnconfirmed = false

    init(
        source: AnyObject? = nil, post: @escaping (Event) throws -> Void, canRelease: @escaping () -> Bool,
        postRelease: ((Event) throws -> Void)? = nil, skipped: @escaping () -> Void = {}, settleUnpaired: Bool = false,
        settle: @escaping () async -> Void = PairedInput.settleDelivery
    ) {
        self.source = source
        self.post = post
        self.postRelease = postRelease ?? post
        self.canRelease = canRelease
        self.skipped = skipped
        self.settle = settle
        self.settleUnpaired = settleUnpaired
    }

    func press(_ event: Event, release: Event) throws {
        try requireReleaseKnown()
        // A route can reject the event immediately before its native post.
        try post(event)
        held.append(release)
    }

    func release() throws {
        releasePending()
        try requireReleaseKnown()
    }

    private func requireReleaseKnown() throws {
        if releaseUnconfirmed {
            throw DriverError("release of an earlier input event could not be confirmed", code: .inputUnavailable)
        }
    }

    private func releasePending() {
        let pending = held.reversed()
        held.removeAll()
        for event in pending {
            // The process can exit between two releases in the same chord.
            guard canRelease() else {
                releaseUnconfirmed = true
                skipped()
                return
            }
            do { try postRelease(event) }
            catch {
                releaseUnconfirmed = true
                skipped()
                return
            }
            released = true
        }
    }

    func run<Value>(_ operation: @MainActor () async throws -> Value) async throws -> Value {
        let result: Value
        do {
            try Task.checkCancellation()
            result = try await operation()
        } catch {
            // The earlier failure remains authoritative. The cleanup callback
            // independently records the result of releasing our held events.
            await finish()
            throw error
        }
        await finish()
        try requireReleaseKnown()
        return result
    }

    /// A session-owned gesture may keep its pair between RPCs. Its owner must
    /// call finish on release, cancellation, expiry and connection shutdown.
    func finish() async {
        releasePending()
        // Event posting is asynchronous. Cancellation used to skip the normal
        // post-release interval and let shutdown discard a queued mouse-up.
        // Keep that same bounded interval on both paths, inside the input lease.
        // This is delivery settling, not proof of an application's outcome.
        if released || settleUnpaired {
            released = false
            await settle()
        }
    }

    private static func settleDelivery() async {
        // Task.sleep would immediately throw in a cancelled operation. A timer
        // keeps cleanup alive through graceful EOF/signal/deadline shutdown.
        await withCheckedContinuation { continuation in
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(30)) { continuation.resume() }
        }
    }
}
