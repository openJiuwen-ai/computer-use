// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class IsolatedWindowReadTests: XCTestCase {
    @MainActor func testOnlyCompletedObjectClickAndDragQualifyTheirRead() {
        let point = CGPoint(x: 70, y: 81)
        let single: [String: Any] = ["button": "left", "count": 1]
        func selected(_ kind: String, _ scope: IsolatedTargetInput.Scope = .element,
                      _ parameters: [String: Any] = [:], _ release: CGPoint? = nil) -> CGPoint? {
            IsolatedTargetInput.readPoint(after: kind, scope: scope, parameters: parameters, releasedAt: release)
        }
        XCTAssertNil(selected("click", .element, single))
        XCTAssertNil(selected("drag"))
        XCTAssertNil(selected("openMenu", .element, single, point))
        XCTAssertNil(selected("action", .element, single, point))
        XCTAssertNil(selected("click", .closeControl, single, point))
        XCTAssertNil(selected("scroll", .element, [:], point))
        XCTAssertEqual(selected("click", .element, single, point), point)
        XCTAssertEqual(selected("drag", .window, [:], point), point)
    }

    @MainActor func testReturnedWriteObservationAndExplicitReadShareOneOriginalWindowQuery() {
        let reads = NativeChromiumWindowRead()
        let process = NativeProcessIdentity(pid: 7101, parent: 1, seconds: 9, microseconds: 2, executable: "fixture")
        let input = NativeChromiumWindowRead.Input(process: process, window: 73)
        let replacement = NativeProcessIdentity(pid: process.pid, parent: 1, seconds: 12, microseconds: 4, executable: "fixture")
        let wrongPID = NativeChromiumWindowRead.Input(process: replacement, window: input.window)
        let wrongWindow = NativeChromiumWindowRead.Input(process: process, window: 99)
        let document = AXUIElementCreateApplication(process.pid)
        let point = CGPoint(x: 100, y: 73)
        var samples: [CGPoint] = []
        func observe(_ scope: String, _ current: NativeChromiumWindowRead.Input, explicit: Bool = true) {
            reads.observeIsolated(scope, preserveRefresh: !explicit, target: { current }) { hint in
                samples.append(hint.point)
                return .queried
            }
        }
        observe("original", input)
        reads.recordIsolated(input, scope: "original", document: document, point: .zero)
        reads.recordIsolated(input, scope: "original", document: document, point: point)
        observe("sibling", input)
        observe("original", wrongPID)
        observe("original", wrongWindow)
        XCTAssertEqual(samples, [])
        observe("original", input, explicit: false)
        XCTAssertEqual(samples, [point])
        observe("original", input)
        observe("original", input)
        XCTAssertEqual(samples, [point])
        reads.recordIsolated(input, scope: "original", document: document, point: point)
        reads.retire("original")
        observe("original", input)
        XCTAssertEqual(samples, [point])

        reads.recordIsolated(input, scope: "original", document: document, point: point)
        reads.observeIsolated("original", preserveRefresh: true, target: { input }) { _ in .deferred }
        reads.observeIsolated("original", preserveRefresh: true, target: { XCTFail(); return nil }) { _ in
            XCTFail("repeated implicit collection retried the same hint")
            return .queried
        }
        observe("original", input)
        observe("original", input)
        XCTAssertEqual(samples, [point, point])
    }
}
