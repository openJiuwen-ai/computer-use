// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import os

/// Own one native operation so disconnects cancel it before process shutdown.
/// The operation's defer blocks run before the returned task finishes.
@MainActor final class RequestLifetime {
    enum Cancellation {
        case caller, deadline, sharingStopped, operation

        var wireCode: String? {
            switch self {
            case .caller: "cancelled"
            case .deadline: "deadline_exceeded"
            case .sharingStopped, .operation: nil
            }
        }

        @MainActor func reportedFailure(_ error: Error) -> Error {
            if case .sharingStopped = self, error is CancellationError { return WindowSharing.userStopFailure }
            return error
        }
    }

    // The reader can see EOF while the main actor is inside a synchronous
    // AX call. Share only the request handle, never desktop or driver state.
    private let connection = OSAllocatedUnfairLock(initialState: (closed: false, active: Task<Void, Never>?.none))
    var disconnected: Bool { connection.withLock { $0.closed } }
    private var active: Task<Void, Never>? { connection.withLock { $0.active } }
    private var deadline: Task<Void, Never>?
    private let waitForDeadline: @MainActor (Int) async throws -> Void
    private var performingGlobalInput = false
    private(set) var cancellation: Cancellation?
    private(set) var stopping = false

    init(waitForDeadline: @escaping @MainActor (Int) async throws -> Void = {
        try await Task.sleep(for: .milliseconds($0))
    }) {
        self.waitForDeadline = waitForDeadline
    }

    nonisolated func inputClosed(shutdown: @escaping @MainActor @Sendable () -> Void) {
        let task = connection.withLock {
            $0.closed = true
            return $0.active
        }
        // Cancellation handlers can run synchronously. Keep them outside the
        // lock. Paired releases and shutdown still belong to the main actor.
        task?.cancel()
        DispatchQueue.main.async(execute: shutdown)
    }

    // On explicit input cancellation the SDK closes its write side at
    // once, interrupting even a synchronous AX validation. It can still
    // accept this command's cleanup receipt. Ordinary disconnects stay silent.
    func canReply(to method: String) -> Bool {
        if !stopping { return true }
        guard method == "execute", disconnected, case .caller = cancellation else { return false }
        return true
    }

    func start(
        timeoutMs: Int? = nil,
        onTimeout: @escaping @MainActor () -> Void = {},
        _ operation: @escaping @MainActor () async -> Void
    ) -> Bool {
        guard !stopping, connection.withLock({ !$0.closed && $0.active == nil }) else { return false }
        cancellation = nil
        let task = Task { @MainActor in
            defer {
                self.deadline?.cancel()
                self.deadline = nil
                self.connection.withLock { $0.active = nil }
                self.cancellation = nil
                self.performingGlobalInput = false
            }
            // EOF may have arrived between admission and publishing this task.
            guard !self.stopping, !self.disconnected else { return }
            await operation()
        }
        connection.withLock { $0.active = task }
        if let timeoutMs {
            deadline = Task { @MainActor in
                do { try await self.waitForDeadline(timeoutMs) } catch { return }
                // Completion cancels this timer before admitting another request.
                // Its already-ready continuation must not act on that new request.
                guard !Task.isCancelled, self.active != nil else { return }
                self.cancelActive(.deadline)
                onTimeout()
            }
        }
        return true
    }

    /// Stops accepting work synchronously. Callers await the task before exit.
    func cancel() -> Task<Void, Never>? {
        stopping = true
        deadline?.cancel()
        active?.cancel()
        return active
    }

    /// Sharing revocation ends capture and object operations. The current
    /// direct global-input request has its own permission and system receiver.
    func preserveGlobalInputOnSharingStop() { performingGlobalInput = true }

    /// Cancel one operation without admitting a replacement until cleanup ends.
    func cancelActive(_ reason: Cancellation = .operation) {
        guard let active else { return }
        if case .sharingStopped = reason, performingGlobalInput { return }
        if cancellation == nil { cancellation = reason }
        active.cancel()
    }
}
