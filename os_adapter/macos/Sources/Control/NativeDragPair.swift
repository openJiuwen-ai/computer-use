// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// The physical pair is independent of MainActor, where synchronous AX reads
/// may block. The lock serializes every post with the one terminal mouse-up;
/// mutable events and the timer never escape it. Only the release transport
/// crosses threads; window/preview/audit callbacks remain on MainActor.
final class NativeDragPair: @unchecked Sendable {
    enum EndReason: String, Sendable {
        case explicitRelease = "explicit_release"
        case expired, cancelled
        case operationFailed = "operation_failed"
        case connectionClosed = "connection_closed"
    }

    struct Snapshot: Sendable {
        let state: String
        let remainingMs: Int?
        let timeoutMs: Int?
        let endReason: EndReason?
        let position: CGPoint?
        let sampledAtUptimeMs: Double
        let releaseDispatch: String?
    }

    private let lock = NSLock()
    private let postRelease: @Sendable (CGEvent) -> Bool
    private var pending: CGEvent?
    private var point = CGPoint.zero
    private var closed = false
    private var timer: DispatchSourceTimer?
    private var releasedAt: TimeInterval?
    private var deadlineUptimeMs: Double?
    private var timeoutMs: Int?
    private var endReason: EndReason?
    private var releaseDispatch: String?

    init(postRelease: @escaping @Sendable (CGEvent) -> Void) {
        self.postRelease = { event in postRelease(event); return true }
    }

    init(dispatchedRelease: @escaping @Sendable (CGEvent) -> Bool) { self.postRelease = dispatchedRelease }

    var isClosed: Bool { lock.withLock { closed } }

    /// Sample the event pair under the same lock as input and terminal release.
    /// Reaching the deadline alone is not proof that mouse-up has been posted.
    func snapshot() -> Snapshot {
        lock.withLock {
            let sampled = Double(DispatchTime.now().uptimeNanoseconds) / 1_000_000
            // A begin may unwind before press. No held gesture existed in that
            // case, even though its event pair was closed during cleanup.
            let state = timeoutMs == nil ? "unknown"
                : closed ? (endReason == .expired ? "expired" : "released") : "holding"
            return Snapshot(
                state: state,
                remainingMs: state == "unknown" ? nil
                    : closed ? 0 : deadlineUptimeMs.map { max(0, Int(($0 - sampled).rounded(.down))) },
                timeoutMs: timeoutMs, endReason: state == "unknown" ? nil : endReason,
                position: state == "unknown" ? nil : point, sampledAtUptimeMs: sampled,
                releaseDispatch: releaseDispatch)
        }
    }

    @MainActor func send(_ event: CGEvent, post: (CGEvent) -> Void) throws {
        try lock.withLock {
            try requireOpen()
            point = event.location
            event.timestamp = DispatchTime.now().uptimeNanoseconds
            post(event)
        }
    }

    @MainActor func press(
        _ event: CGEvent, release: CGEvent, timeout: TimeInterval,
        post: (CGEvent) -> Void, onExpiry: @escaping @Sendable () -> Void
    ) throws {
        try lock.withLock {
            try requireOpen()
            pending = release
            point = event.location
            let pressedAt = DispatchTime.now()
            timeoutMs = Int(timeout * 1000)
            deadlineUptimeMs = Double(pressedAt.uptimeNanoseconds) / 1_000_000 + timeout * 1000
            event.timestamp = pressedAt.uptimeNanoseconds
            post(event)
            let timer = DispatchSource.makeTimerSource(queue: .global(qos: .userInitiated))
            timer.setEventHandler { @Sendable [weak self] in
                guard let self, self.release(reason: .expired) else { return }
                onExpiry()
            }
            timer.schedule(deadline: pressedAt + timeout, leeway: .milliseconds(1))
            self.timer = timer
            timer.resume()
        }
    }

    /// Both explicit release and the independent deadline use this transition.
    /// A deadline already queued for an old pair can only close that same pair.
    @MainActor @discardableResult func release(
        post: (CGEvent) -> Void, reason: EndReason = .explicitRelease
    ) -> Bool { releaseUsing({ event in post(event); return true }, reason: reason) }

    @MainActor @discardableResult func release(
        dispatchedPost: (CGEvent) -> Bool, reason: EndReason
    ) -> Bool { releaseUsing(dispatchedPost, reason: reason) }

    @discardableResult func release(reason: EndReason = .explicitRelease) -> Bool {
        releaseUsing(postRelease, reason: reason)
    }

    private func releaseUsing(_ post: (CGEvent) -> Bool, reason: EndReason) -> Bool {
        lock.withLock {
            guard !closed else { return false }
            closed = true
            endReason = reason
            timer?.cancel()
            timer = nil
            guard let event = pending else { return false }
            pending = nil
            event.location = point
            event.timestamp = DispatchTime.now().uptimeNanoseconds
            let dispatched = post(event)
            releaseDispatch = dispatched ? "dispatched" : "notDispatched"
            if dispatched { releasedAt = ProcessInfo.processInfo.systemUptime }
            return true
        }
    }

    func settle() async {
        let remaining = lock.withLock { releasedAt.map { max(0, 0.030 - (ProcessInfo.processInfo.systemUptime - $0)) } ?? 0 }
        guard remaining > 0 else { return }
        // A cancelled caller still holds the desktop lease until delivery has
        // settled. MainActor bookkeeping may run later, but mouse-up does not.
        await withCheckedContinuation { continuation in
            DispatchQueue.global().asyncAfter(deadline: .now() + remaining) { continuation.resume() }
        }
    }

    private func requireOpen() throws {
        guard !closed else { throw DriverError("drag gesture expired or was released", code: .staleTarget) }
    }
}
