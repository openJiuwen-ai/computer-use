// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWebToggleSettlingTests: XCTestCase {
    private let process = NativeProcessIdentity(pid: 123, parent: 1, seconds: 42, microseconds: 0, executable: "/test")

    private func sample(
        role: String = "AXCheckBox", enabled: Bool = true, value: Any = "", names: [String] = ["ChromeAXNodeId", "AXValue"],
        actions: [String] = ["AXShowMenu", "AXScrollToVisible"], state: String = "complete", web: Bool = true
    ) -> NativeCollectedObservation {
        func node(_ id: String, _ values: [String: Any]) -> NativeCollectedObservation.Node {
            .init(id: id, requested: [], values: values, statuses: [:],
                  actions: ["state": state, "items": actions.map { ["name": $0] }], extra: [.catalogue(names)],
                  read: .record([:]), nativeReads: [:])
        }
        return .init(
            session: "s", surface: "w", stamp: .init(id: "1", startedAt: 0, completedAt: 1), roots: ["r"],
            nodes: [node("r", ["AXRole": "AXWindow"]), node("p", ["AXRole": web ? "AXWebArea" : "AXGroup"]),
                    node("n", ["AXRole": role, "AXEnabled": enabled, "AXValue": value])], relations: [])
    }

    private func request(_ status: AXError = .notImplemented) -> AccessibilityActivation {
        let activation = AccessibilityActivation()
        let outcome = activation.request(
            process, isCurrent: { true }, readEnabled: { _ in false },
            writeEnabled: { $0 == .manual ? .attributeUnsupported : status }, now: { 20 })
        XCTAssertEqual(outcome.writeStatus, status)
        XCTAssertNil(activation.manualActivationReadyAt(process))
        return activation
    }

    func testInitialIncompleteProviderCanRefreshWithinOriginalBudget() {
        let activation = request()
        for role in ["AXCheckBox", "AXRadioButton"] {
            let read = activation.pendingWebRead(
                sample(role: role), pid: process.pid, startedAt: 20.4, now: 20.7, deadline: 25)
            XCTAssertEqual(read?.process, process)
            XCTAssertEqual(read?.readyAt, 22.1)
        }
        // The read may straddle the provider's transition.
        let past = request(.success).pendingWebRead(
            sample(), pid: process.pid, startedAt: 21.9, now: 22.3, deadline: 24)
        XCTAssertEqual(past?.process, process)
        XCTAssertNil(activation.manualActivationReadyAt(process))
        XCTAssertEqual(activation.request(
            process, isCurrent: { true }, readEnabled: { _ in false }, writeEnabled: { _ in
                XCTFail("do not renew provider activation")
                return .failure
            }).kind, .alreadyAttempted)
    }

    func testNormalAndUnavailableStatesNeverDelay() {
        let activation = request()
        for read in [sample(role: "AXTextField"), sample(enabled: false), sample(value: 0), sample(value: 1),
                     sample(names: ["AXValue"]), sample(actions: ["AXPress"]), sample(state: "partial"), sample(web: false)] {
            XCTAssertNil(activation.pendingWebRead(read, pid: process.pid, startedAt: 20.4, now: 20.7, deadline: 25))
        }
        for status in [AXError.cannotComplete, .failure, .attributeUnsupported] {
            XCTAssertNil(request(status).pendingWebRead(sample(), pid: process.pid, startedAt: 20.4, now: 20.7, deadline: 25))
        }
        XCTAssertNil(activation.pendingWebRead(sample(), pid: 456, startedAt: 20.4, now: 20.7, deadline: 25))
        XCTAssertNil(activation.pendingWebRead(sample(), pid: process.pid, startedAt: 22.2, now: 22.4, deadline: 25))
        XCTAssertNil(activation.pendingWebRead(sample(), pid: process.pid, startedAt: 20.4, now: 20.7, deadline: 22.3))
        XCTAssertNil(activation.pendingWebRead(sample(), pid: process.pid, startedAt: 20.1, now: 22.4, deadline: 24))
    }
}

extension NativeWebToggleSettlingTests {
    func testProviderReadDropsOnlyOptionalRefreshWhenCannotValidateOrRoomIsConsumed() async throws {
        let activation = request()
        for delay in [false, true] {
            var now = 20.3
            var checks = 0
            var probes = 0
            let snapshot = try await activation.settlePendingWebRead(
                sample(), pid: process.pid, startedAt: 20.1, deadline: 23,
                now: { now }, sleep: { now += $0 + (delay ? 0.6 : 0) },
                identify: { _ in probes += 1; return nil }, check: { checks += 1 }
            ) {
                XCTFail("a bounded read with an unknown process must not resample")
                return self.sample(value: 1)
            }
            XCTAssertEqual(snapshot.nodes[2].values["AXValue"] as? String, "")
            XCTAssertEqual(checks, 2)
            XCTAssertEqual(probes, delay ? 0 : 1)
        }
    }

    func testCancellationAndRecycledProcessNeverRefreshAnotherLifetime() async throws {
        let activation = request()
        let replacement = NativeProcessIdentity(pid: process.pid, parent: 1, seconds: 43, microseconds: 0, executable: "/test")
        for cancelled in [false, true] {
            var now = 20.3
            do {
                _ = try await activation.settlePendingWebRead(
                    sample(), pid: process.pid, startedAt: 20.1, deadline: 25,
                    now: { now }, sleep: { now += $0 }, identify: { _ in replacement },
                    check: { if cancelled && now > 21 { throw CancellationError() } }
                ) {
                    XCTFail("the original activation no longer applies")
                    return self.sample(value: 1)
                }
                XCTFail("must surface the intervening failure")
            } catch is CancellationError {
                XCTAssertTrue(cancelled)
            } catch is DriverError {
                XCTAssertFalse(cancelled)
            }
        }
    }

    func testDelayedRendererCanStillPublishAfterTheFirstPostActivationRead() async throws {
        for remainsReduced in [false, true] {
            let activation = request()
            var now = 20.4, reads = 0
            let result = try await activation.settlePendingWebRead(
                sample(), pid: process.pid, startedAt: 20.1, deadline: 25,
                now: { now }, sleep: { now += $0 }, identify: { _ in self.process }, check: {}
            ) {
                reads += 1
                XCTAssertLessThanOrEqual(reads, 2)
                now += 0.12
                if reads == 1 || remainsReduced { return self.sample() }
                return self.sample(value: 1, actions: ["AXPress"])
            }
            XCTAssertEqual(reads, 2)
            if remainsReduced {
                XCTAssertEqual(result.nodes[2].values["AXValue"] as? String, "")
            } else {
                XCTAssertEqual(result.nodes[2].values["AXValue"] as? Int, 1)
            }
        }
    }

    func testLatePublicationNeverExtendsBudgetOrBorrowsAnotherProcess() async throws {
        for expired in [true, false] {
            let activation = request()
            var now = 20.4, reads = 0
            do {
                _ = try await activation.settlePendingWebRead(
                    sample(), pid: process.pid, startedAt: 20.1, deadline: expired ? 23 : 25,
                    now: { now }, sleep: { now += $0 }, identify: { _ in
                        if reads == 0 { return self.process }
                        return NativeProcessIdentity(pid: self.process.pid, parent: 1, seconds: 99,
                                                     microseconds: 0, executable: "/other")
                    }, check: {}
                ) {
                    reads += 1
                    now += expired ? 0.58 : 0.1
                    return self.sample()
                }
                XCTAssertTrue(expired)
            } catch is DriverError {
                XCTAssertFalse(expired)
            }
            XCTAssertEqual(reads, 1)
        }
    }

    func testSingleResampleKeepsOneWholeObservation() async throws {
        let activation = request()
        var now = 20.3
        var reads = 0
        let current = try await activation.settlePendingWebRead(
            sample(), pid: process.pid, startedAt: 20.1, deadline: 23,
            now: { now }, sleep: { now += $0 }, identify: { _ in self.process }, check: {}
        ) {
            reads += 1
            XCTAssertGreaterThanOrEqual(now, 22.1)
            return self.sample(value: 0, actions: ["AXPress"])
        }
        XCTAssertEqual(reads, 1)
        XCTAssertEqual(current.nodes[2].values["AXValue"] as? Int, 0)
    }
}
