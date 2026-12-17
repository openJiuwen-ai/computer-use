// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class WindowPublicationTests: XCTestCase {
    private let original = NativeProcessIdentity(pid: 88, parent: 12, seconds: 100,
                                                  microseconds: 300_000, executable: "/owned")

    func testOnlyMissingDocumentDuringInitialDeclaration() {
        func window(_ id: CGWindowID) -> NativeWindows.Window {
            let mapping = WindowGeometry.WindowMapping(
                id: id, pid: original.pid, frame: CGRect(x: 12, y: 40, width: 410, height: 300),
                title: "Common", width: 410, height: 300)
            return NativeWindows.Window(application: .current, process: original, mapping: mapping, onScreen: true, level: 0)
        }
        func pending(_ native: [NativeWindows.Window], _ ids: [CGWindowID],
                     at time: TimeInterval = 100.48, declared: Bool = false) -> NativeProcessIdentity? {
            let hints = ids.map { id in
                NativeApplicationReader.Window(ref: "window-\(id)", title: "Common",
                    element: AXUIElementCreateApplication(pid_t(id)), applicationDeclared: declared, nativeID: id)
            }
            return NativeWindowPublication.pending(pid: original.pid, startedAt: time, native: native, ax: hints)
        }
        let a = window(5), b = window(6)
        XCTAssertEqual(pending([a, b], [5]), original)
        XCTAssertEqual(pending([b, a], [6]), original)
        XCTAssertNil(pending([a, b], [5], at: 112))
        XCTAssertNil(pending([a, b], [5], at: 99))
        XCTAssertNil(pending([a, b], [5], declared: true))
        XCTAssertNil(pending([a, b], [5, 6]))
        XCTAssertNil(pending([a], [5]))
        XCTAssertNil(pending([a, b], []))
        XCTAssertNil(pending([a, b], [7]))
        var other = NativeWindows.Window(application: .current, process: original, mapping: b.mapping, onScreen: false, level: 0)
        XCTAssertNil(pending([a, other], [5]))
        other = b
        other.level = Int(CGWindowLevelForKey(.popUpMenuWindow))
        XCTAssertNil(pending([a, other], [5]))
    }

    func testAvailableAndUnsupportedRepliesDoNotSleep() async throws {
        for response in [true, nil] as [Bool?] {
            var probes = 0
            let ready = try await NativeWindowPublication.wait(original, deadline: 10, identify: { _ in self.original },
                published: { _, _ in probes += 1; return response }, now: { 1 }, sleep: { _ in XCTFail("unexpected wait") })
            XCTAssertEqual(probes, 1)
            XCTAssertEqual(ready, response == true)
        }
    }

    func testPartialWindowsRemainUsableWhenNoDeclarationArrivesOrTimeIsShort() async throws {
        var time = 1.0, probes = 0
        for deadline in [1.1, 3.0] {
            let result = try await NativeWindowPublication.wait(original, deadline: deadline, identify: { _ in self.original },
                published: { _, until in probes += 1; XCTAssertLessThan(until, deadline); return false },
                now: { time }, sleep: { time += $0 })
            XCTAssertFalse(result)
            if deadline == 1.1 { XCTAssertEqual(time, 1); XCTAssertEqual(probes, 0) }
        }
        XCTAssertGreaterThan(probes, 1)
        XCTAssertLessThanOrEqual(time, 1.35)
    }

    func testReplacementAndCancellationInterruptTheOriginalWait() async throws {
        var probes = 0
        do {
            _ = try await NativeWindowPublication.wait(original, deadline: 2, identify: { _ in
                probes == 0 ? self.original : NativeProcessIdentity(
                    pid: 88, parent: 12, seconds: 101, microseconds: 0, executable: "/owned")
            }, published: { _, _ in probes += 1; return false }, now: { 1 }, sleep: { _ in })
            XCTFail("a new process cannot supply a root for the previous one")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .staleTarget)
        }
        XCTAssertEqual(probes, 1)
        do {
            _ = try await NativeWindowPublication.wait(original, deadline: 2, identify: { _ in self.original },
                published: { _, _ in false }, now: { 1 }, sleep: { _ in throw CancellationError() })
            XCTFail("cancellation was ignored")
        } catch is CancellationError {}
    }

    func testSlowCallsDoNotConsumeTheLastPublicationCheck() async throws {
        var time = 0.0
        var offsets = [TimeInterval]()
        let result = try await NativeWindowPublication.wait(original, deadline: 3, identify: { _ in self.original },
            published: { _, until in
                XCTAssertLessThanOrEqual(until, 0.35)
                offsets.append(time)
                time += 0.021
                return time >= 0.30
            }, now: { time }, sleep: { time += $0 })
        XCTAssertTrue(result)
        XCTAssertLessThanOrEqual(offsets.count, 6)
        XCTAssertLessThanOrEqual(time, 0.35)
    }

    func testLateSuccessfulReplyStillAllowsOrdinaryDiscoveryWithinOperationBudget() async throws {
        var time = 0.0
        let result = try await NativeWindowPublication.wait(original, deadline: 3, identify: { _ in self.original },
            published: { _, _ in time = 0.36; return true }, now: { time },
            sleep: { _ in XCTFail("publication already confirmed") })
        XCTAssertTrue(result)
        time = 0
        let expired = try await NativeWindowPublication.wait(original, deadline: 0.51, identify: { _ in self.original },
            published: { _, _ in time = 0.38; return true }, now: { time },
            sleep: { _ in XCTFail("no time to wait") })
        XCTAssertFalse(expired)
    }
}
