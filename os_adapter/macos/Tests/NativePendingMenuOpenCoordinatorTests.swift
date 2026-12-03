// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePendingMenuOpenCoordinatorTests: XCTestCase {
    func testPopupObservationRestoresTheNormalTimeoutOnTheSameProxy() {
        let node = AXUIElementCreateApplication(91)
        var timeouts = [Float]()
        var base = NativeMenuSurfaces.Query()
        base.role = { _ in
            XCTAssertLessThanOrEqual(timeouts.last ?? 1, 0.025)
            return kAXMenuRole
        }
        let query = NativeMenuOpenObservation.boundedQuery(until: ProcessInfo.processInfo.systemUptime + 1,
            base: base, configure: { object, timeout in
                XCTAssertTrue(CFEqual(object, node))
                timeouts.append(timeout)
                return .success
            }).menu
        XCTAssertEqual(query.role(node), kAXMenuRole)
        XCTAssertEqual(timeouts.last, AXMessaging.timeoutSeconds)
    }

    func testPendingMenuRestoresOnceBeforeNativeReturn() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let proof = NativePresentedMenu.Proof(process: owner, document: AXUIElementCreateApplication(101),
                                              menu: AXUIElementCreateApplication(102), popup: 24501)
        var timeline = ["native dispatch"]
        var ready = false
        let invoked = await NativeMenuOpenObservation.restoreWhilePending(
            isPending: { true }, observe: {
                timeline.append("sample")
                return ready ? proof : nil
            }, restore: { observed in
                XCTAssertEqual(observed, proof)
                timeline.append("AXRaise")
                return true
            }, pause: { ready = true })
        timeline.append("native return")
        XCTAssertTrue(invoked)
        XCTAssertEqual(timeline, ["native dispatch", "sample", "sample", "AXRaise", "native return"])
    }

    func testPendingMenuCannotRestoreAfterTheActionReturnedDuringItsProbe() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let proof = NativePresentedMenu.Proof(process: owner, document: AXUIElementCreateApplication(101),
                                              menu: AXUIElementCreateApplication(102), popup: 24501)
        var pending = true
        let invoked = await NativeMenuOpenObservation.restoreWhilePending(
            isPending: { pending }, observe: { pending = false; return proof },
            restore: { _ in XCTFail("restoration crossed the native return boundary"); return true })
        XCTAssertFalse(invoked)
    }

    func testCancelledPendingProbeDoesNotKeepSamplingOrInvokeRestoration() async {
        var observations = 0
        let invoked = await NativeMenuOpenObservation.restoreWhilePending(
            isPending: { true }, observe: { observations += 1; return nil },
            restore: { _ in XCTFail("restoration requires a popup"); return true },
            pause: { throw CancellationError() })
        XCTAssertFalse(invoked)
        XCTAssertEqual(observations, 1)
    }
}
