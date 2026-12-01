// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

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

    private var active: Task<Void, Never>?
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

    func start(
        timeoutMs: Int? = nil,
        onTimeout: @escaping @MainActor () -> Void = {},
        _ operation: @escaping @MainActor () async -> Void
    ) -> Bool {
        guard !stopping, active == nil else { return false }
        cancellation = nil
        active = Task { @MainActor in
            defer {
                self.deadline?.cancel()
                self.deadline = nil
                self.active = nil
                self.cancellation = nil
                self.performingGlobalInput = false
            }
            guard !self.stopping else { return }
            await operation()
        }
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
