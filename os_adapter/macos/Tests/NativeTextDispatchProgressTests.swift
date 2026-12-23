// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeTextDispatchProgressTests: XCTestCase {
    func testQueuedStopAfterAModifierReleasesOnlyThePressedPrefix() async {
        // Sharing stops run on the main queue. A synchronous receiver check
        // need not yield to that queue, even when declared async.
        for (stopAt, global) in [(1, false), (2, false), (0, false), (1, true)] {
            let lifetime = RequestLifetime()
            var posted = [Int]()
            let pair = PairedInput<Int>(post: { posted.append($0) }, canRelease: { true }, settle: {})
            let cancelled = !global && stopAt != 0
            await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
                let started = lifetime.start {
                    defer { done.resume() }
                    if global { lifetime.preserveGlobalInputOnSharingStop() }
                    do {
                        try await pair.run {
                            for key in 1...3 {
                                try await pair.validateKeyDown(notBefore: nil, check: {})
                                try pair.press(release: -key) {
                                    posted.append(key)
                                    if key == stopAt {
                                        DispatchQueue.main.async { lifetime.cancelActive(.sharingStopped) }
                                    }
                                }
                            }
                            try pair.release()
                        }
                        XCTAssertFalse(cancelled)
                    } catch {
                        XCTAssertTrue(error is CancellationError)
                        XCTAssertTrue(cancelled)
                    }
                }
                if !started {
                    XCTFail("request was not admitted")
                    done.resume()
                }
            }
            let prefix = Array(1...(cancelled ? stopAt : 3))
            XCTAssertEqual(posted, prefix + prefix.reversed().map { -$0 })
        }
    }

    func testReplacementProbesBeforeOneFreshFullBoundaryForEveryKey() throws {
        var order: [String] = []
        let validate = NativeReplacementUnit.replacementCheck(
            sample: { order.append("receiver") }, check: { order.append("scope") }, contract: { order.append("contract") })
        for _ in 0..<3 { try validate() }
        XCTAssertEqual(order, Array(repeating: ["receiver", "scope", "contract"], count: 3).flatMap { $0 })
    }

    func testAChangedScopeStillPrecedesAReceiverFailureAndCancellationStopsBeforeAnyProbe() throws {
        enum Failure: Error { case receiver, modal }
        for blocked in [true, false] {
            var probed = false
            let validate = NativeReplacementUnit.replacementCheck(
                sample: { probed = true; throw Failure.receiver }, check: { if probed && blocked { throw Failure.modal } },
                contract: { XCTFail("stale receiver") })
            XCTAssertThrowsError(try validate()) { error in
                XCTAssertEqual(error as? Failure, blocked ? .modal : .receiver)
            }
        }
        try RequestDiagnostics.$deadline.withValue(0) {
            let validate = NativeReplacementUnit.replacementCheck(
                sample: { XCTFail("cancelled") }, check: { XCTFail("cancelled") }, contract: { XCTFail("cancelled") })
            XCTAssertThrowsError(try validate()) { XCTAssertTrue($0 is RequestDeadlineExceeded) }
        }
    }

    func testNumericSelectionChecksReceiverAndScopeOnceAfterSelectionDependencies() throws {
        enum Failure: Error { case moved }
        for move in [false, true] {
            var order = [String](), current = true
            let validate = NativeReplacementUnit.replacementCheck(sample: {
                order.append("receiver")
                guard current else { throw Failure.moved }
            }, check: { order.append("scope") }, contract: { order.append("contract") })
            let result = Result {
                try NativeSelectionSetter.set(
                    AXUIElementCreateApplication(101), attribute: kAXSelectedTextRangeAttribute,
                    value: "fixture" as CFString, check: validate, onDispatch: { final in
                        order.append("dependencies")
                        current = !move
                        try final()
                        order.append("dispatch")
                    }, configure: { _ in order.append("configure"); return .success },
                    invoke: { _, _, _ in order.append("invoke"); return .success })
            }
            if move {
                XCTAssertThrowsError(try result.get()) { XCTAssertEqual($0 as? Failure, .moved) }
                XCTAssertEqual(order, ["dependencies", "receiver", "scope"])
            } else {
                XCTAssertEqual(try result.get(), .success)
                XCTAssertEqual(order, ["dependencies", "receiver", "scope", "contract", "configure", "dispatch", "invoke"])
            }
        }
    }

    func testValueSetterRechecksTheProviderAfterTheLastSelectionQuery() throws {
        let endpoint = AXUIElementCreateApplication(getpid())
        for changesKind in [false, true] {
            var atomicEditor = true, writes = 0, started = false
            let dispatch = {
                try NativeElementControl.dispatchTextValue(element: endpoint, onDispatch: { finalCheck in
                    if changesKind { atomicEditor = false }
                    try finalCheck()
                    started = true
                }, validate: {
                    guard atomicEditor else { throw NativeRouteUnavailable(description: "text control changed") }
                }, invoke: { writes += 1; return .success })
            }
            if changesKind { XCTAssertThrowsError(try dispatch()) } else { XCTAssertEqual(try dispatch(), .success) }
            XCTAssertEqual(started, !changesKind)
            XCTAssertEqual(writes, changesKind ? 0 : 1)
        }
    }

    func testChordReleaseStopsAtProcessReplacementAndSettlesThePostedPrefix() async throws {
        for replace in [false, true] {
            var original = true, skipped = 0, settled = 0
            var originalUps: [String] = [], replacementUps: [String] = []
            let pair = PairedInput<String>(post: { _ in }, canRelease: { original }, postRelease: { up in
                if original { originalUps.append(up) } else { replacementUps.append(up) }
                if replace { original = false }
            }, skipped: { skipped += 1 }, settle: { settled += 1 })
            do {
                try await pair.run {
                    for key in ["command", "shift", "key"] { try pair.press(key, release: key) }
                    try pair.release()
                }
                XCTAssertFalse(replace, "A skipped release must remain unconfirmed")
            } catch { XCTAssertTrue(replace); XCTAssertEqual((error as? DriverError)?.code, .inputUnavailable) }
            XCTAssertEqual(originalUps, replace ? ["key"] : ["key", "shift", "command"])
            XCTAssertTrue(replacementUps.isEmpty, "A new owner of the PID cannot receive the original chord's key-ups")
            XCTAssertEqual(skipped, replace ? 1 : 0)
            XCTAssertEqual(settled, 1)
        }
    }

    func testFinalKeyboardCheckFollowsSelectionAndPreservesOnlyPostedModifiers() async throws {
        let execution = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {}, cancelForSharingStop: {})
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                       "surface": "window", "node": "field", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "super+a"]], mode: "write")
        let command = try NativeUnitCommand(["kind": "key_sequence", "primitiveId": "key", "target": target, "foreground": false])
        let unresolved = try NativeInspectQuery.Dependency(["observed": "missing", "node": "field", "fields": ["AXRole"],
                                                            "actions": false, "relations": []])
        for (selectionLost, modifierHeld) in [(true, false), (false, false), (false, true)] {
            let contract = NativePrimitiveContract(id: "key", node: "field", within: [], actuator: nil, receiver: nil,
                                                  basis: selectionLost ? [unresolved] : [], unit: .keyboard(.key))
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: target, release: {}, cancelActive: {})
            execution.resourceAccess.register(op, NativeSelectionBasis(access: execution.resourceAccess.objects), "write", "key")
            defer { _ = op.finish() }
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let boundary = try NativeUnitBoundary.make(command, op: op, resolved: .init(contract: contract, binding: .init(wire: target, blocked: [], node: "field")),
                                                   receipt: receipt, access: execution.controlAccess)
            var posts = [String](), endpointChecks = 0
            let pair = PairedInput<String>(post: { posts.append($0) }, canRelease: { true }, settle: {})
            do {
                try await pair.run {
                    if modifierHeld {
                        try boundary.markDispatchCheckingReceiver {}
                        try pair.press("command down", release: "command up")
                        receipt.recordAccepted()
                    }
                    try boundary.markDispatchCheckingReceiver {
                        endpointChecks += 1
                        throw DriverError("another field took focus", code: .staleTarget)
                    }
                    try pair.press("a down", release: "a up")
                }
                XCTFail("the main key must not reach the new receiver")
            } catch { receipt.recordFailure(error) }
            XCTAssertEqual(endpointChecks, selectionLost ? 0 : 1)
            XCTAssertEqual(op.inputStarted, modifierHeld)
            XCTAssertEqual(posts, modifierHeld ? ["command down", "command up"] : [])
            XCTAssertEqual(receipt.dispatch, modifierHeld ? "partial" : "notDispatched")
            XCTAssertEqual(receipt.cleanup, "complete")
        }
    }

    func testCancellationAfterAReleasedScalarPreservesDispatchProgress() async throws {
        for (text, dispatch) in [("中", "dispatched"), ("中🙂", "partial")] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var posts = [String]()
            let pair = PairedInput<String>(
                post: { posts.append($0) }, canRelease: { true },
                postRelease: {
                    posts.append($0)
                    withUnsafeCurrentTask { $0?.cancel() }
                }, skipped: { XCTFail("release was available") }, settle: {})
            // Cancel precisely at the first up. Only the two-scalar input
            // still owes another requested pair at that point.
            let task = Task { @MainActor in
                do {
                    try await NativeDispatchPipeline.run({
                        try await pair.run {
                            try await Input.sendTextPairs(text) { scalar, notBefore in
                                try await pair.validateKeyDown(notBefore: notBefore, check: {})
                                receipt.dispatch = "unknown"
                                try pair.press("down \(scalar)", release: "up \(scalar)")
                                receipt.recordAccepted()
                                try pair.release()
                            }
                        }
                        return false
                    }, receipt: receipt)
                } catch { receipt.recordFailure(error) }
            }
            await task.value
            XCTAssertEqual(posts, ["down 中", "up 中"])
            XCTAssertEqual(receipt.dispatch, dispatch)
            XCTAssertEqual(receipt.cleanup, "complete")
            XCTAssertEqual(receipt.errorCode == nil, text == "中")
            XCTAssertNotEqual(receipt.confirmation, "confirmed")
        }
    }

    func testCancellationAtAtomicTextReleasePreservesCompletedDispatch() async {
        for (fragments, cancelAfter, dispatch) in [(1, 1, "dispatched"), (2, 1, "partial"), (2, 2, "dispatched")] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var posts = [String]()
            var settled = 0
            let task = Task { @MainActor in
                do {
                    try await NativeDispatchPipeline.run({
                        for fragment in 1...fragments {
                            let pair = PairedInput<String>(
                                post: { posts.append($0) }, canRelease: { true },
                                postRelease: {
                                    posts.append($0)
                                    if fragment == cancelAfter { withUnsafeCurrentTask { $0?.cancel() } }
                                }, skipped: { receipt.recordCleanupUnknown() }, settle: { settled += 1 })
                            try await pair.run {
                                receipt.dispatch = "unknown"
                                try pair.press("down \(fragment)", release: "up \(fragment)")
                                receipt.recordAccepted()
                                try await Input.releaseAtomicText { try pair.release() }
                            }
                        }
                        return false
                    }, receipt: receipt)
                } catch { receipt.recordFailure(error) }
            }
            await task.value

            XCTAssertEqual(posts, (1...cancelAfter).flatMap { ["down \($0)", "up \($0)"] })
            XCTAssertEqual(settled, cancelAfter)
            XCTAssertEqual(receipt.dispatch, dispatch)
            XCTAssertEqual(receipt.cleanup, "complete")
            XCTAssertEqual(receipt.errorCode == nil, cancelAfter == fragments)
            XCTAssertNotEqual(receipt.confirmation, "confirmed")
        }
    }

    func testEmptyExplicitGlobalTextHasNoRequestedInput() async throws {
        for kind in ["insert", "paste"] {
            for allowed in [true, false] {
                let intent = try NativeIntent(["kind": kind, "parameters": ["text": ""], "globalInput": true], mode: "write")
                let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
                    release: {}, cancelActive: {})
                defer { _ = operation.finish() }
                let receipt = NativeExecutionReceipt(target: [:], onEffect: { XCTFail("empty text caused an effect") })
                do {
                    try await NativeInputAuthorization.$globalInputRequested.withValue(true) {
                        try await NativeInputAuthorization.$globalInputAllowed.withValue(allowed) {
                            try await NativeGlobalInputUnit.run(operation, receipt: receipt, drags: NativeDragSession(),
                                onEffect: { XCTFail("empty text crossed the input barrier") })
                        }
                    }
                } catch { receipt.recordFailure(error) }
                XCTAssertNil(receipt.errorCode, "\(kind), allowed=\(allowed)")
                XCTAssertEqual(receipt.dispatch, "notDispatched")
                XCTAssertEqual(receipt.confirmation, "confirmed")
                XCTAssertEqual(receipt.preparation, [])
                XCTAssertFalse(operation.inputStarted)
            }
        }
    }
}
