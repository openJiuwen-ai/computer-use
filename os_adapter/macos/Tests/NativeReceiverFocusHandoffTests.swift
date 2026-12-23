// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeReceiverFocusHandoffTests: XCTestCase {
    private func node(_ pid: pid_t) -> AXUIElement { AXUIElementCreateApplication(pid) }

    private func operation() throws -> NativeOperation {
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "abc"]], mode: "write")
        return NativeOperation(
            timeoutMs: 5000, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
    }

    func testExplicitClicksAndActionsDoNotOptIntoTextFocusRecovery() throws {
        let cases: [(String, [String: Any])] = [
            ("click", [:]), ("click", ["x": 24, "y": 36]), ("action", ["action": kAXPressAction])
        ]
        for (kind, parameters) in cases {
            let intent = try NativeIntent(["kind": kind, "parameters": parameters], mode: "write")
            let op = NativeOperation(
                timeoutMs: 3000, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
            defer { _ = op.finish() }
            XCTAssertNil(op.receiverFocus)
        }
    }

    func testHandoffIsLocalToAnOperationAndExactWindowElementAndForegroundState() throws {
        let first = try operation()
        let next = try operation()
        defer {
            _ = first.finish()
            _ = next.finish()
        }
        let history = try XCTUnwrap(first.receiverFocus)
        let root = node(1001), window = node(1002), field = node(1003)
        let probe = NativeReceiverFocusProbe(root: root, window: window, previous: node(1004), field: field)
        let attempt = NativeReceiverFocusHandoff.Attempt(probe: probe, foreground: false, observeUntil: 1.25)
        func take(_ handoff: NativeReceiverFocusHandoff?) -> NativeReceiverFocusHandoff.Attempt? {
            handoff?.take(root: root, window: window, field: field, foreground: false)
        }
        history.retain(attempt)
        XCTAssertNil(take(next.receiverFocus))
        XCTAssertNotNil(take(history))
        XCTAssertNil(take(history))
        for index in 0...3 {
            history.retain(attempt)
            XCTAssertNil(
                history.take(
                    root: index == 0 ? node(1010) : root, window: index == 1 ? node(1011) : window,
                    field: index == 2 ? node(1012) : field, foreground: index == 3))
            XCTAssertNil(take(history))
        }
        history.retain(attempt)
        history.discard()
        XCTAssertNil(take(history))
    }

    func testInterveningActivityLossOrReceiverChangeCannotBeUndoneByAMatchingLaterRead() throws {
        let root = node(1021), window = node(1022), field = node(1023), previous = node(1024)
        let probe = NativeReceiverFocusProbe(root: root, window: window, previous: previous, field: field)
        let history = NativeReceiverFocusHandoff()
        let original = NativeReceiverSnapshot(
            windowRoute: "yes", focus: previous, ancestors: [], foreground: false, window: window, rawLocalFocus: true,
            localApplicationActive: true)
        for index in 0...6 {
            history.retain(.init(probe: probe, foreground: false, observeUntil: 1.25))
            var sample = original
            switch index {
            case 0: sample.localApplicationActive = false
            case 1: sample.localApplicationActive = nil
            case 2: sample.rawLocalFocus = nil
            case 3: sample.window = node(1025)
            case 4:
                sample = NativeReceiverSnapshot(
                    windowRoute: "yes", focus: field, ancestors: [], foreground: false, window: window,
                    rawLocalFocus: true, localApplicationActive: true)
            case 5:
                sample = NativeReceiverSnapshot(
                    windowRoute: "yes", focus: previous, ancestors: [], foreground: true, window: window,
                    rawLocalFocus: true, localApplicationActive: true)
            default: break
            }
            history.observe(sample)
            history.observe(original)
            let retained = history.take(root: root, window: window, field: field, foreground: false)
            XCTAssertEqual(retained != nil, index == 6)
        }
    }

    func testStableReceiverOnlyConsumesResidualTimeAndChecksNewRouteIndependently() async throws {
        for elapsed in [0.58, 1.25, 2.80] {
            var now = elapsed
            var validations = 0
            var sleeps = 0
            let wait = NativeReceiverWait(
                now: { now },
                pause: {
                    now += $0
                    sleeps += 1
                })
            let result = try await wait.resume(
                until: NativeReceiverWait.focusWindow, unchanged: { true },
                verify: {
                    validations += 1
                    return false
                })
            XCTAssertEqual(result, .unchanged)
            XCTAssertEqual(now, max(elapsed, 1.25), accuracy: 0.000_001)
            XCTAssertEqual(sleeps == 0, elapsed >= 1.25)
            XCTAssertEqual(validations, 1)
        }
    }

    func testDelayedFocusAndPressDuringHandoffCanStillSucceedWithoutAnotherAction() async throws {
        for arrival in [0.65, 0.90, 1.15, 1.25, 1.50, 1.75, 2.00] {
            let press = arrival > 1.25
            var elapsed = press ? 1.4 : 0.56
            var validations = 0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let outcome = try await wait.resume(
                until: press ? NativeReceiverWait.pressWindow : NativeReceiverWait.focusWindow,
                unchanged: { elapsed < arrival },
                verify: {
                    validations += 1
                    return elapsed >= arrival
                })
            XCTAssertEqual(outcome, .ready)
            XCTAssertEqual(validations, 1)
            XCTAssertLessThanOrEqual(elapsed - arrival, 0.026)
        }
    }

    func testChangedOrUnavailableEvidenceRestoresOrdinaryPreparationUnlessNowReady() async throws {
        for changeAt in [0, 2, 3] {
            for ready in [false, true] {
                var elapsed = 0.0
                var samples = 0
                let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
                let outcome = try await wait.resume(
                    until: 0.05,
                    unchanged: {
                        defer { samples += 1 }
                        return samples < changeAt
                    }, verify: { ready })
                XCTAssertEqual(outcome, ready ? .ready : .unavailable)
            }
        }
    }

    func testAnExhaustedObservationStillRequiresFreshKeyboardReadiness() async throws {
        let wait = NativeReceiverWait(now: { 2.5 }, pause: { _ in XCTFail("no residual wait") })
        let outcome = try await wait.resume(until: 1.25, unchanged: { true }, verify: { true })
        XCTAssertEqual(outcome, .ready)
    }

    func testHandoffDoesNotSleepThroughTheOriginalRequestDeadline() async throws {
        let now = ProcessInfo.processInfo.systemUptime
        let wait = NativeReceiverWait(now: { now }, pause: { _ in XCTFail("must preserve remaining time") })
        let outcome = try await RequestDiagnostics.$deadline.withValue(now + 0.3) {
            try await wait.resume(until: now + 0.8, unchanged: { true }, verify: { false })
        }
        XCTAssertEqual(outcome, .unavailable)
    }

    func testCancellationAndModalChecksSurviveTheHandoff() async throws {
        for cancelled in [true, false] {
            var elapsed = 0.4
            let wait = NativeReceiverWait(
                now: { elapsed },
                pause: { interval in
                    if cancelled { throw CancellationError() }
                    elapsed += interval
                })
            do {
                _ = try await wait.resume(
                    until: 0.42, unchanged: { true }, verify: { throw DriverError("new sheet", code: .blockedByModal) })
                XCTFail("another preparation is not authorized")
            } catch is CancellationError { XCTAssertTrue(cancelled) } catch let error as DriverError {
                XCTAssertFalse(cancelled)
                XCTAssertEqual(error.code, .blockedByModal)
            }
        }
    }

    func testFocusArrivingDuringPointerPreparationSuppressesTheClick() async throws {
        for intent in [NativeKeyboardIntent.Kind.insert, .replace, .paste] {
            var prepared = false
            var clicks = 0
            let access = NativePointerFocusUnit.PreparationAccess(
                ready: { prepared }, selection: { nil }, preparePointer: { prepared = true },
                clickPointer: { clicks += 1 }, receives: { prepared }, selectionWritable: { false },
                restoreSelection: { _ in
                    XCTFail("no click changed the selection")
                    return .failure
                })
            try await NativePointerFocusUnit.prepare(intent: intent, access: access, check: {}, wait: {})
            XCTAssertTrue(prepared)
            XCTAssertEqual(clicks, 0)
        }
    }

    func testModalDuringPointerWindowPreparationIsCheckedBeforeAnyClick() async throws {
        var modal = false
        let access = NativePointerFocusUnit.PreparationAccess(
            ready: { false }, selection: { nil }, preparePointer: { modal = true },
            clickPointer: { XCTFail("the sheet appeared during preparation") }, receives: { true },
            selectionWritable: { false }, restoreSelection: { _ in .failure })
        do {
            try await NativePointerFocusUnit.prepare(
                intent: .replace, access: access,
                check: { if modal { throw DriverError("sheet", code: .blockedByModal) } }, wait: {})
            XCTFail("must report the new modal")
        } catch let error as DriverError { XCTAssertEqual(error.code, .blockedByModal) }
    }

    func testArrivalBetweenHoverAndMouseDownConsumesNoClickOrSelectionRestoration() async throws {
        for arrival in [0, 1, 2, 3] {
            var packets = [String]()
            let access = NativePointerFocusUnit.PreparationAccess(
                ready: { false }, selection: { CFRange(location: 2, length: 3) }, preparePointer: {},
                clickPointer: {
                    for packet in ["entry", "hover", "down"] {
                        try NativePointerFocusUnit.stopIfFocused(packets.count == arrival)
                        packets.append(packet)
                    }
                    packets.append("up")
                }, receives: { true }, selectionWritable: { true },
                restoreSelection: { _ in
                    XCTFail("unexpected selection change")
                    return .failure
                })
            try await NativePointerFocusUnit.prepare(intent: .paste, access: access, check: {}, wait: {})
            let expected = ["entry", "hover", "down", "up"]
            XCTAssertEqual(packets, arrival == 3 ? expected : Array(expected.prefix(arrival)))
        }
    }
}
