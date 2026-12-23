// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Quartz uses the same event type for both edges of a modifier key.
/// Its pair knows when a release belongs to interrupted input.
enum PairedRelease: Sendable {
    case normal, cleanup
    @TaskLocal static var current: PairedRelease?
}

/// One operation owns its downs and releases. The delivery closure captures
/// the original route, window, process incarnation and event source.
@MainActor final class PairedInput<Event> {
    private let source: AnyObject?
    private let post: (Event) -> Void
    private let postRelease: (Event) -> Void
    private let canRelease: () -> Bool
    private let skipped: () -> Void
    private let settle: () async -> Void
    private let settleUnpaired: Bool
    private var held: [Event] = []
    private var released = false
    private var releaseUnconfirmed = false

    var hasPendingRelease: Bool { !held.isEmpty }

    init(
        source: AnyObject? = nil, post: @escaping (Event) -> Void, canRelease: @escaping () -> Bool,
        postRelease: ((Event) -> Void)? = nil, skipped: @escaping () -> Void = {}, settleUnpaired: Bool = false,
        settle: @escaping () async -> Void = { await NativeDirectedInputDelay.settleDelivery() }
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
        held.append(release)
        post(event)
    }

    /// A checked post may throw only before the native down. Do not send
    /// the corresponding up if that last synchronous check failed.
    func press(release: Event, validateAndPost: () throws -> Void) throws {
        try requireReleaseKnown()
        try validateAndPost()
        held.append(release)
    }

    func release() throws {
        releasePending(.normal)
        try requireReleaseKnown()
    }

    private func requireReleaseKnown() throws {
        if releaseUnconfirmed {
            throw DriverError("release of an earlier input event could not be confirmed", code: .inputUnavailable)
        }
    }

    private func releasePending(_ reason: PairedRelease) {
        let pending = held.reversed()
        held.removeAll()
        for event in pending {
            // The process can exit between two releases in the same chord.
            guard canRelease() else {
                releaseUnconfirmed = true
                skipped()
                return
            }
            PairedRelease.$current.withValue(reason) { postRelease(event) }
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
        releasePending(.cleanup)
        // Event posting is asynchronous. Cancellation used to skip the normal
        // post-release interval and let shutdown discard a queued mouse-up.
        // Keep that same bounded interval on both paths, inside the input lease.
        // This is delivery settling, not proof of an application's outcome.
        if released || settleUnpaired {
            released = false
            await settle()
        }
    }
}
