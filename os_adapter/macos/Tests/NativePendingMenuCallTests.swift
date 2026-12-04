// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
import os

@testable import ComputerUseDriver

final class NativePendingMenuCallTests: XCTestCase {
    @MainActor func testPendingObserverRunsBeforeNativeReturnAndJoins() async {
        let release = DispatchSemaphore(value: 0)
        let invocations = OSAllocatedUnfairLock(initialState: 0)
        var pendingAfterJoin: (@MainActor () -> Bool)?
        let result = await NativePendingMenuCall.perform(authorize: {}) {
            invocations.withLock { $0 += 1 }
            guard release.wait(timeout: .now() + 2) == .success else { return .failure }
            return .cannotComplete
        } whilePending: { isPending in
            XCTAssertTrue(isPending())
            pendingAfterJoin = isPending
            release.signal()
        }
        XCTAssertEqual(invocations.withLock { $0 }, 1)
        XCTAssertTrue(result.called)
        XCTAssertEqual(result.status, .cannotComplete)
        XCTAssertFalse(pendingAfterJoin?() ?? true)
        let invokedAt = result.invokedAt ?? 0
        XCTAssertGreaterThan(invokedAt, 0)
        XCTAssertGreaterThanOrEqual(result.returnedAt ?? 0, invokedAt)
    }

    @MainActor func testCancellationBeforeWorkerEntryDisarmsNativeCall() async {
        let queue = DispatchQueue(label: "test.pending-menu-entry")
        let release = DispatchSemaphore(value: 0)
        queue.async { _ = release.wait(timeout: .now() + 2) }
        let invoked = OSAllocatedUnfairLock(initialState: false)
        let task = Task { @MainActor in
            await NativePendingMenuCall.perform(queue: queue, authorize: {
                XCTFail("A cancelled request must leave its dispatch barrier untouched")
            }) {
                invoked.withLock { $0 = true }
                return .success
            } whilePending: { _ in
                XCTFail("A disarmed action has no pending native call")
            }
        }
        task.cancel()
        release.signal()
        let result = await task.value
        XCTAssertFalse(invoked.withLock { $0 })
        XCTAssertFalse(result.called)
        XCTAssertNil(result.returnedAt)
    }

    @MainActor func testCancellationAfterWorkerEntryJoinsNativeCall() async {
        let release = DispatchSemaphore(value: 0)
        var task: Task<NativePendingMenuCall.Result, Never>?
        let started = Task { @MainActor in
            await NativePendingMenuCall.perform(authorize: {}) {
                guard release.wait(timeout: .now() + 2) == .success else { return .failure }
                return .success
            } whilePending: { isPending in
                task?.cancel()
                XCTAssertTrue(isPending())
                release.signal()
            }
        }
        task = started
        let result = await started.value
        XCTAssertTrue(started.isCancelled)
        XCTAssertTrue(result.called)
        XCTAssertEqual(result.status, .success)
        XCTAssertNotNil(result.returnedAt)
    }

    @MainActor func testDeadlineBeforeEntryDisarmsNativeCall() async {
        let invoked = OSAllocatedUnfairLock(initialState: false)
        let result = await NativePendingMenuCall.perform(deadline: 0, authorize: {
            XCTFail("An expired request must leave its dispatch barrier untouched")
        }) {
            invoked.withLock { $0 = true }
            return .success
        } whilePending: { _ in
            XCTFail("An expired action has no pending native call")
        }
        XCTAssertFalse(invoked.withLock { $0 })
        XCTAssertFalse(result.called)
    }

    @MainActor func testRevalidatesTheOpenerAfterWaitingAndReleasesARefusedWorker() async throws {
        struct Changed: Error {}
        let queue = DispatchQueue(label: "test.pending-menu-changed-opener")
        let release = DispatchSemaphore(value: 0)
        queue.async { release.wait() }
        var openerIsCurrent = true
        let task = Task { @MainActor in
            try await NativePendingMenuCall.perform(queue: queue, authorize: {
                guard openerIsCurrent else { throw Changed() }
            }) {
                XCTFail("The opener changed before its queued call could run")
                return .success
            } whilePending: { _ in }
        }
        await Task.yield()
        openerIsCurrent = false
        release.signal()
        do {
            _ = try await task.value
            XCTFail("Stale opener was authorized")
        } catch is Changed {}
        let next = await NativePendingMenuCall.perform(queue: queue, authorize: {}) { .success } whilePending: { _ in }
        XCTAssertTrue(next.called)
    }
}
