// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Darwin
import XCTest

@testable import ComputerUseDriver

final class NativeInputActivityTests: XCTestCase {
    @MainActor func testPassiveHostWindowRequiresExactlyTheRegisteredOwnerAndWindow() throws {
        let overlay = try XCTUnwrap(NativeDesktopDecoration.PassiveWindow("231:47"))
        func excluded(_ id: CGWindowID, _ pid: pid_t) -> Bool {
            NativeDesktopDecoration.isDecoration(id: id, pid: pid, title: nil, host: overlay)
        }
        XCTAssertTrue(excluded(47, 231))
        XCTAssertFalse(excluded(48, 231))  // A sibling can be interactive.
        XCTAssertFalse(excluded(47, 232))  // A recycled window number is not the overlay.
        XCTAssertFalse(NativeDesktopDecoration.isDecoration(id: 47, pid: 231, title: nil, host: nil))
        for value in ["", "231", "231:0", "0:47", "-1:47", "231:47:1", "231::47", "231:4294967296"] {
            XCTAssertNil(NativeDesktopDecoration.PassiveWindow(value))
        }
    }

    @MainActor func testWindowOrderIgnoresTheAgentPointerButRetainsAnotherPanelFromTheSameDriver() {
        let frame = CGRect(x: 5, y: 5, width: 240, height: 90).dictionaryRepresentation
        func row(_ id: CGWindowID, _ pid: pid_t) -> [String: Any] {
            [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid, kCGWindowLayer as String: 0,
             kCGWindowBounds as String: frame]
        }
        let marker = row(31, getpid()), panel = row(32, getpid()), original = row(33, 81)
        func observation(_ rows: [[String: Any]]) -> NativeWindowOrder.RaiseObservation {
            let windows = NativeWindowOrder.regularWindows(in: rows) {
                ($0[kCGWindowNumber as String] as? CGWindowID) == 31
            }
            return .init(owner: 81, original: 33, frontOwner: 81, focused: 33, sameFocusedObject: true, windows: windows)
        }
        XCTAssertNil(observation([marker, original]).refusal)
        XCTAssertNotNil(observation([marker, panel, original]).refusal)
    }

    @MainActor private final class WindowSample {
        var stack: [NativeWindowOrder.Window]?

        init(_ stack: [NativeWindowOrder.Window]) { self.stack = stack }
    }

    @MainActor func testWindowRaisedAndReturnedWhileForegroundPIDStaysTheSame() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let original = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let target = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let sample = WindowSample([original, target])
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "click", intent: "click", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
            sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
        let effect = activity.begin(device: .mouse, transport: .process, mechanism: "test", pid: 2, window: 200)
        sample.stack = [target, original]
        effect?.returned()
        sample.stack = [original, target]
        let impact = activity.finish(dispatch: "dispatched", cleanup: "complete")

        XCTAssertEqual(impact["foregroundChanged"] as? String, "no")
        XCTAssertNil(impact["targetWindowRaisedOverForeground"])
        XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, "yes")
    }

    @MainActor func testWindowOrderLeavesUnavailableSamplesUnknown() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let original = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let target = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame.offsetBy(dx: 300, dy: 0))
        let sample = WindowSample([original, target])
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "click", intent: "click", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
            sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
        let effect = activity.begin(device: .mouse, transport: .process, mechanism: "test", pid: 2, window: 200)
        sample.stack = [target, original]
        effect?.returned()
        XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, "no")
        sample.stack = nil
        activity.finish(dispatch: "dispatched", cleanup: "complete")
        XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, "unknown")
    }

    @MainActor func testExactPreparationWindowIsComparedWithItsForegroundSibling() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let target = NativeWindowOrder.Window(id: 200, pid: 1, frame: frame)
        for owner: pid_t? in [1, nil] {
            let sample = WindowSample([user, target])
            var records = [[String: Any]]()
            var samples = 0
            let activity = NativeInputActivity(
                operation: "operation", step: 0, command: "execute", intent: "focus", target: [:],
                globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
                sampleWindowOrder: { samples += 1; return sample.stack }, emit: { records.append($0) })
            let effect = activity.begin(device: .focus, transport: .accessibility, mechanism: "AXRaise",
                                        pid: owner, window: target.id, stage: .preparation)
            sample.stack = [target, user]
            effect?.returned()
            sample.stack = [user, target]
            let impact = activity.finish(dispatch: "dispatched", cleanup: "complete")
            XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, "yes")
            XCTAssertEqual(records.last?["newlyOverlappingWindowIDs"] as? [CGWindowID], [target.id])
            XCTAssertEqual(impact["foregroundChanged"] as? String, "no")
            XCTAssertNil(impact["targetWindowRaisedOverForeground"])
            XCTAssertEqual(samples, 4)
        }
    }

    @MainActor func testWindowOnlyAndHostedReceiverNeedAConsistentRegularWindowOwner() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let original = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let service = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        for (window, owner): (CGWindowID, pid_t?) in [(200, 3), (999, nil)] {
            let sample = WindowSample([original, service])
            var records = [[String: Any]]()
            let activity = NativeInputActivity(
                operation: "operation", step: 1, command: "prepare_receiver", intent: "click", target: [:],
                globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
                sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
            let effect = activity.begin(device: .focus, transport: .windowServer, mechanism: "focus",
                                        window: window, stage: .preparation, presenterPID: owner)
            sample.stack = [service, original]
            effect?.returned()
            XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, "unknown")
            XCTAssertEqual(records.last?["newlyOverlappingWindowIDs"] as? [CGWindowID], [])
        }
    }

    @MainActor func testOtherWindowOfAddressedProcessCannotImpersonateTheTarget() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let target = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let sibling = NativeWindowOrder.Window(id: 201, pid: 2, frame: frame)
        for (id, expected): (CGWindowID?, String) in [(target.id, "no"), (nil, "unknown"), (998, "unknown")] {
            let sample = WindowSample([user, target, sibling])
            var records = [[String: Any]]()
            let activity = NativeInputActivity(
                operation: "operation", step: 1, command: "prepare_receiver", intent: "click", target: [:],
                globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
                sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
            let effect = activity.begin(device: .focus, transport: .accessibility, mechanism: "AXRaise",
                                        pid: target.pid, window: id, stage: .preparation)
            sample.stack = [sibling, user, target]
            effect?.returned()
            XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, expected)
            XCTAssertEqual(records.last?["newlyOverlappingWindowIDs"] as? [CGWindowID], [])
            XCTAssertNil(records.last?["processWindowRaisedOverForeground"])
        }
    }

    @MainActor func testHostedPointerIdentifiesWhichOfTheTwoWindowsCrossedTheForeground() {
        let frame = CGRect(x: 10, y: 10, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let host = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let service = NativeWindowOrder.Window(id: 300, pid: 3, frame: frame)
        let sibling = NativeWindowOrder.Window(id: 201, pid: 2, frame: frame)
        let original = [user, host, service, sibling]
        for lifted in [host, service, sibling] {
            let sample = WindowSample(original)
            var records = [[String: Any]](), samples = 0
            let activity = NativeInputActivity(
                operation: "hosted", step: 1, command: "pointer_sequence", intent: "click", target: [:],
                globalInputAllowed: false, snapshot: { ["foregroundPID": user.pid] },
                sampleWindowOrder: { samples += 1; return sample.stack }, emit: { records.append($0) })
            let effect = activity.begin(device: .mouse, transport: .process, mechanism: "CGEvent.postToPid",
                                        pid: service.pid, window: service.id, presenterPID: host.pid,
                                        windowOrderScope: .hostedPointer(presenterWindow: host.id))
            XCTAssertEqual(records.last?["presenterWindow"] as? CGWindowID, host.id)
            XCTAssertEqual(records.last?["window"] as? CGWindowID, service.id)
            sample.stack = [lifted] + original.filter { $0 != lifted }
            effect?.returned()
            sample.stack = original
            let impact = activity.finish(dispatch: "dispatched", cleanup: "complete")
            let expected = lifted == sibling ? [] : [lifted.id]
            XCTAssertEqual(records.last?["newlyOverlappingWindowIDs"] as? [CGWindowID], expected)
            XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, expected.isEmpty ? "no" : "yes")
            XCTAssertEqual(impact["foregroundChanged"] as? String, "no")
            XCTAssertEqual(samples, 4)
        }
    }

    @MainActor func testProcessActivationRecordsLateSamePIDWindowOrderChangeWithoutAddressingTheWindow() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let sibling = NativeWindowOrder.Window(id: 201, pid: 2, frame: frame)
        let original = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let foreign = NativeWindowOrder.Window(id: 301, pid: 3, frame: frame)
        let sample = WindowSample([user, sibling, original, foreign])
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "prepare_receiver", intent: "key", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
            sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
        let effect = activity.begin(
            device: .focus, transport: .process, mechanism: "processApplicationActivationNotification",
            pid: 2, stage: .preparation, windowOrderScope: .applicationWindows)
        XCTAssertTrue(records.last?["window"] is NSNull)
        effect?.returned()
        XCTAssertEqual(records.last?["processWindowRaisedOverForeground"] as? String, "no")
        sample.stack = [foreign, original, user, sibling]
        let impact = activity.finish(dispatch: "notDispatched", cleanup: "complete")
        XCTAssertEqual(records.last?["processWindowRaisedOverForeground"] as? String, "yes")
        XCTAssertEqual(records.last?["newlyOverlappingProcessWindowIDs"] as? [CGWindowID], [original.id])
        XCTAssertEqual(records.last?["targetWindowRaisedOverForeground"] as? String, "unknown")
        XCTAssertEqual(records.last?["newlyOverlappingWindowIDs"] as? [CGWindowID], [])
        XCTAssertEqual(impact["foregroundChanged"] as? String, "no")
        XCTAssertNil(impact["processWindowRaisedOverForeground"])
    }

    @MainActor func testProcessActivationDoesNotCountAWindowAlreadyRaisedBeforePostingOrObservedOnlyAfterward() async {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let original = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let sibling = NativeWindowOrder.Window(id: 201, pid: 2, frame: frame)
        let new = NativeWindowOrder.Window(id: 202, pid: 2, frame: frame)
        let sample = WindowSample([user, original, sibling])
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "prepare_receiver", intent: "key", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
            sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
        sample.stack = [original, user, sibling]
        let effect = activity.begin(
            device: .focus, transport: .process, mechanism: "processApplicationActivationNotification",
            pid: 2, stage: .preparation, windowOrderScope: .applicationWindows)
        sample.stack = [original, new, user, sibling]
        effect?.returned()
        XCTAssertEqual(records.last?["processWindowRaisedOverForeground"] as? String, "no")
        XCTAssertEqual(records.last?["newlyOverlappingProcessWindowIDs"] as? [CGWindowID], [])
        let reused = NativeWindowOrder.Window(id: sibling.id, pid: 3, frame: frame)
        sample.stack = [original, new, reused, user]
        activity.finish(dispatch: "notDispatched", cleanup: "complete")
        XCTAssertEqual(records.last?["processWindowRaisedOverForeground"] as? String, "unknown")
        XCTAssertEqual(records.last?["newlyOverlappingProcessWindowIDs"] as? [CGWindowID], [])
    }

    @MainActor func testDragActivityOrderRecordsAWindowPassingAnotherBelowTheForeground() {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame.offsetBy(dx: 300, dy: 0))
        let target = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let shield = NativeWindowOrder.Window(id: 300, pid: 3, frame: frame)
        let auxiliary = NativeWindowOrder.Window(id: 201, pid: target.pid, frame: frame)
        let before = [user, shield, target]

        XCTAssertEqual(NativeWindowOrder.foreignWindowsPassed(
            by: target, from: before, to: [user, target, auxiliary, shield]), [shield])
        XCTAssertEqual(NativeWindowOrder.foreignWindowsPassed(
            by: target, from: before, to: [user, auxiliary, shield, target]), [])
    }

    @MainActor func testDragActivityOrderCannotAttributeAnUnstableStackToTheTarget() {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 200)
        let user = NativeWindowOrder.Window(id: 100, pid: 1, frame: frame)
        let target = NativeWindowOrder.Window(id: 200, pid: 2, frame: frame)
        let shield = NativeWindowOrder.Window(id: 300, pid: 3, frame: frame)
        let moved = NativeWindowOrder.Window(id: shield.id, pid: shield.pid, frame: frame.offsetBy(dx: 10, dy: 0))
        let before = [user, shield, target]

        XCTAssertNil(NativeWindowOrder.foreignWindowsPassed(by: target, from: before, to: [shield, user, target]))
        XCTAssertNil(NativeWindowOrder.foreignWindowsPassed(by: target, from: before, to: [user, target, moved]))
        XCTAssertNil(NativeWindowOrder.foreignWindowsPassed(by: target, from: before, to: [user, shield]))
    }

    @MainActor func testWindowOrderTraceRecordsThePostedButtonPairWithoutChangingPublicImpact() throws {
        let sample = WindowSample([
            .init(id: 100, pid: 1, frame: CGRect(x: 0, y: 0, width: 400, height: 400)),
        ])
        var records = [[String: Any]]()
        let before = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "click", intent: "click", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] },
            sampleWindowOrder: { sample.stack }, emit: { records.append($0) })
        let pair: [(CGEventType, UInt64, Double)] = [
            (.leftMouseDown, 10_000_000, 1), (.leftMouseUp, 70_000_000, 0),
        ]
        for (type, timestamp, pressure) in pair {
            let event = try XCTUnwrap(
                CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: .zero, mouseButton: .left))
            event.timestamp = timestamp
            event.flags = []
            event.setIntegerValueField(.mouseEventSubtype, value: 3)
            event.setIntegerValueField(.mouseEventNumber, value: 42)
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            event.setIntegerValueField(.eventTargetUnixProcessID, value: 2)
            event.setIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent, value: 200)
            event.setDoubleValueField(.mouseEventPressure, value: pressure)
            let effect = activity.begin(
                device: .mouse, transport: .process, mechanism: "test", pid: 2, window: 200, event: event)
            effect?.returned()
        }
        let impact = activity.finish(dispatch: "dispatched", cleanup: "complete")
        let after = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
        let stamps = records.compactMap { $0["monotonicNs"] as? UInt64 }
        XCTAssertEqual(stamps.count, records.count)
        XCTAssertEqual(stamps, stamps.sorted())
        XCTAssertTrue(stamps.allSatisfy { (before...after).contains($0) })
        let packets = records.filter { $0["phase"] as? String == "willCall" }
            .compactMap { $0["pointerEvent"] as? [String: Any] }
        XCTAssertEqual(packets.count, 2)
        XCTAssertEqual(packets.compactMap { $0["timestampNs"] as? UInt64 }, [10_000_000, 70_000_000])
        XCTAssertEqual(packets.compactMap { $0["pressure"] as? Double }, [1, 0])
        XCTAssertEqual(packets.compactMap { $0["subtype"] as? Int64 }, [3, 3])
        XCTAssertEqual(packets.compactMap { $0["eventNumber"] as? Int64 }, [42, 42])
        XCTAssertEqual(packets.compactMap { $0["addressedPID"] as? Int64 }, [2, 2])
        XCTAssertEqual(packets.compactMap { $0["handlingWindow"] as? Int64 }, [200, 200])
        XCTAssertNil(impact["pointerEvent"])
        XCTAssertNil(impact["monotonicNs"])
    }
}
