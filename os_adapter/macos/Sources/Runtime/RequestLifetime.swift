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
    private var performingGlobalInput = false
    private(set) var cancellation: Cancellation?
    private(set) var stopping = false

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
                do { try await Task.sleep(for: .milliseconds(timeoutMs)) } catch { return }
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
