// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeColdWindowCommandTests: XCTestCase {
    func testColdCandidateRequiresExplicitNoValueForAllThreeReports() {
        func eligible(_ active: Bool?, _ main: AXError, _ window: AXError, _ focus: AXError) -> Bool {
            NativeChromiumColdCommand.cold(active: active, main: main, focused: window, receiver: focus)
        }
        XCTAssertTrue(eligible(false, .noValue, .noValue, .noValue))
        XCTAssertFalse(eligible(nil, .noValue, .noValue, .noValue))
        XCTAssertFalse(eligible(true, .noValue, .noValue, .noValue))
        for status: AXError in [.success, .cannotComplete, .attributeUnsupported, .invalidUIElement, .apiDisabled] {
            XCTAssertFalse(eligible(false, status, .noValue, .noValue))
            XCTAssertFalse(eligible(false, .noValue, status, .noValue))
            XCTAssertFalse(eligible(false, .noValue, .noValue, status))
        }
    }

    func testExteriorPressPreservesNativeWindowAndLeavesPhysicalHitFieldsAlone() throws {
        let id: CGWindowID = 9008
        let pair = try XCTUnwrap(NativeChromiumColdCommand.exteriorPair(window: id,
            frame: CGRect(x: 200, y: 200, width: 400, height: 300)))
        for (event, type, number) in [(pair.0, NSEvent.EventType.leftMouseDown, 1), (pair.1, .leftMouseUp, 2)] {
            let appKit = try XCTUnwrap(NSEvent(cgEvent: event))
            XCTAssertEqual(appKit.type, type)
            XCTAssertEqual(appKit.windowNumber, Int(id))
            XCTAssertEqual(appKit.locationInWindow, CGPoint(x: -1, y: -1))
            XCTAssertEqual(appKit.eventNumber, number)
            XCTAssertEqual(event.getIntegerValueField(.mouseEventWindowUnderMousePointer), 0)
            XCTAssertEqual(event.getIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent), 0)
            XCTAssertEqual(event.getIntegerValueField(.eventSourceUnixProcessID), Int64(getpid()))
        }
        let position = pair.0.location
        XCTAssertNil(NativeChromiumColdCommand.exteriorPair(window: id,
            frame: CGRect(x: position.x - 5, y: position.y - 5, width: 10, height: 10)))
    }

    func testDocumentWriteRequiresFreshOriginalAndChecksTheReportedEffectBeforeReturning() throws {
        for (ready, status, retained) in [(true, AXError.success, true), (false, .success, true),
            (true, .cannotComplete, true), (true, .success, false)] {
            var calls = [String]()
            let result = try NativeChromiumColdCommand.reassert(check: { calls.append("check") },
                ready: { calls.append("live"); return ready }, set: { calls.append("focus once"); return status },
                retained: { calls.append("original"); return retained })
            XCTAssertEqual(result, ready && status == .success && retained)
            XCTAssertEqual(calls, ["check", "live"] + (ready ? ["focus once", "check"] : [])
                + (ready && status == .success ? ["original"] : []))
        }
    }

    func testExpiredOriginalBudgetSkipsTheDocumentWrite() {
        XCTAssertThrowsError(try RequestDiagnostics.$deadline.withValue(0) {
            try NativeChromiumColdCommand.reassert(check: {}, ready: { true }, set: {
                XCTFail("deadline expired before the AX write"); return .success
            }, retained: { true })
        }) { XCTAssertTrue($0 is RequestDeadlineExceeded) }
    }

    func testHandbackDoesNotReplayAnActivityPostButCanRecoverAWindowSelection() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 91, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        let request = NativeFocusRequest(target: target, window: window, element: nil, needsKeyWindow: true,
            check: {}, onPreparation: { _ in }, onCleanupUnknown: {})
        for firstPost in [true, false] {
            var returned = false, attempts = 0, posts = 0
            let stages = NativeFocusStages(begin: { _ in }, applicationContext: { request in
                attempts += 1
                if firstPost || returned {
                    posts += 1
                    request.onNativePreparation(.init(kind: .focusNotification, phase: .returned,
                                                        detail: "local activity", window: nil))
                }
            }, sample: { _ in
                .init(foreground: false, reportedActive: !returned, focusedWindow: firstPost ? 91 : 92, prepared: false)
            }, notify: { _ in XCTFail() }, selectWindow: { _ in XCTAssertFalse(firstPost) },
               settle: { _ in }, confirm: { _ in XCTAssertTrue(returned) },
               finishPreparation: { _ in returned = true; return true })
            let result = try await NativeFocusPipeline.run(request, observeOutcome: false, stages: stages)
            XCTAssertEqual(posts, 1)
            XCTAssertEqual(attempts, firstPost ? 1 : 2)
            XCTAssertEqual(result.final.reportedActive, false)
        }
    }

    func testPreparedDocumentDoesNotSendProcessActivationWhileApplicationStillReportsInactive() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 91, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        for (command, established) in [(true, true), (true, false), (false, false)] {
            let request = NativeFocusRequest(target: target, window: window, element: nil, needsKeyWindow: true,
                check: {}, onPreparation: { _ in }, onCleanupUnknown: {}, preparesWindowCommand: command)
            var calls = [String]()
            let stages = NativeFocusStages(begin: { _ in }, applicationContext: { _ in calls.append("activity") },
                sample: { _ in .init(foreground: false, reportedActive: false, focusedWindow: 91, prepared: false) },
                notify: { _ in calls.append("notify") }, selectWindow: { _ in calls.append("select") },
                settle: { _ in }, confirm: { _ in calls.append("confirm") },
                prepareColdCommand: { _ in calls.append("document"); return established })
            _ = try await NativeFocusPipeline.run(request, observeOutcome: false, stages: stages)
            let expected = (command ? ["document"] : []) + (established ? [] : ["activity", "notify"]) + ["confirm"]
            XCTAssertEqual(calls, expected)
        }
    }
}
