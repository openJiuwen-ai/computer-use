// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// The physical pair is independent of MainActor, where synchronous AX reads
/// may block. The lock serializes every post with the one terminal mouse-up;
/// mutable events and the timer never escape it. Only the release transport
/// crosses threads; window/preview/audit callbacks remain on MainActor.
final class NativeDragPair: @unchecked Sendable {
    private let lock = NSLock()
    private let postRelease: @Sendable (CGEvent) -> Void
    private var pending: CGEvent?
    private var point = CGPoint.zero
    private var closed = false
    private var timer: DispatchSourceTimer?
    private var releasedAt: TimeInterval?

    init(postRelease: @escaping @Sendable (CGEvent) -> Void) { self.postRelease = postRelease }

    var isClosed: Bool { lock.withLock { closed } }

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
            event.timestamp = pressedAt.uptimeNanoseconds
            post(event)
            let timer = DispatchSource.makeTimerSource(queue: .global(qos: .userInitiated))
            timer.setEventHandler { @Sendable [weak self] in
                guard let self, self.release() else { return }
                onExpiry()
            }
            timer.schedule(deadline: pressedAt + timeout, leeway: .milliseconds(1))
            self.timer = timer
            timer.resume()
        }
    }

    /// Both explicit release and the independent deadline use this transition.
    /// A deadline already queued for an old pair can only close that same pair.
    @MainActor @discardableResult func release(post: (CGEvent) -> Void) -> Bool { releaseUsing(post) }

    @discardableResult func release() -> Bool { releaseUsing(postRelease) }

    private func releaseUsing(_ post: (CGEvent) -> Void) -> Bool {
        lock.withLock {
            guard !closed else { return false }
            closed = true
            timer?.cancel()
            timer = nil
            guard let event = pending else { return false }
            pending = nil
            event.location = point
            event.timestamp = DispatchTime.now().uptimeNanoseconds
            post(event)
            releasedAt = ProcessInfo.processInfo.systemUptime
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
