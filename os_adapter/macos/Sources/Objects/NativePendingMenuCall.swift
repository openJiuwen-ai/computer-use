// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Dispatch
import os

/// A one-shot worker for an AXShowMenu that can wait inside native menu tracking.
final class NativePendingMenuCall: Sendable {
    struct Result: Sendable {
        let status: AXError
        let invokedAt: UInt64?
        let returnedAt: UInt64?
        var called: Bool { invokedAt != nil }
    }

    private struct State {
        var authorized: CheckedContinuation<Void, Never>?
        var pending = false
        var result: Result?
        var join: CheckedContinuation<Result, Never>?
    }

    private static let queue = DispatchQueue(label: "computer-use.pending-menu-action", qos: .userInitiated)
    private let state = OSAllocatedUnfairLock(initialState: State())

    @MainActor static func perform(
        queue: DispatchQueue = queue, deadline: TimeInterval? = nil,
        authorize: @MainActor () throws -> Void,
        invoke: @escaping @Sendable () -> AXError,
        whilePending: @MainActor (_ isPending: @escaping @MainActor () -> Bool) async -> Void
    ) async rethrows -> Result {
        let call = Self()
        let admission = DispatchSemaphore(value: 0)
        // Reserve the serial worker first. A different menu can have occupied
        // it past this request's deadline. No target check or dispatch receipt
        // from before that wait can establish this request's native invocation.
        await withCheckedContinuation { ready in
            queue.async {
                ready.resume()
                admission.wait()
                let started = call.state.withLock { state -> CheckedContinuation<Void, Never>? in
                    guard let started = state.authorized else { return nil }
                    state.authorized = nil
                    state.pending = true
                    return started
                }
                guard let started else { return }
                let invokedAt = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
                started.resume()
                let status = invoke()
                call.finish(Result(status: status, invokedAt: invokedAt,
                                   returnedAt: clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)))
            }
        }
        guard !Task.isCancelled, deadline.map({ ProcessInfo.processInfo.systemUptime < $0 }) ?? true else {
            admission.signal()
            return Result(status: .cannotComplete, invokedAt: nil, returnedAt: nil)
        }
        do { try authorize() } catch {
            admission.signal()
            throw error
        }
        // The main actor has now crossed the original target's dispatch
        // boundary. The worker must issue precisely one call and then join.
        await withCheckedContinuation { started in
            call.state.withLock { $0.authorized = started }
            admission.signal()
        }
        if call.isPending() { await whilePending { call.isPending() } }
        return await withCheckedContinuation { join in
            let result: Result? = call.state.withLock { state in
                if let result = state.result { return result }
                state.join = join
                return nil
            }
            if let result { join.resume(returning: result) }
        }
    }

    private func isPending() -> Bool {
        state.withLock { $0.pending }
    }

    private func finish(_ result: Result) {
        let join = state.withLock { state in
            state.pending = false
            state.result = result
            let join = state.join
            state.join = nil
            return join
        }
        join?.resume(returning: result)
    }
}
