// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeClickPositioningTests: XCTestCase {
    private let point = CGPoint(x: 24, y: 36)
    private let windowID: CGWindowID = 827

    func testReadyWindowResamplesThePointWithoutRepeatingItsDirectoryWalk() throws {
        let frame = CGRect(x: 0, y: 0, width: 120, height: 80)
        let mapping = WindowGeometry.WindowMapping(
            id: windowID, pid: 821, frame: frame, title: nil, width: 120, height: 80)
        let viewport = NativeElementViewport(
            frame: frame, clipped: frame, exposure: nil, verticalClip: nil, mapping: mapping,
            requiresExactElementHit: false)
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        let evidence = NativeClickEvidence(target: [:], family: "macos.windowDirected.v1")
        let sample = NativeClickExposurePipeline.Result.visible(viewport)
        let ready = sample.unpreparedViewport(receipt, evidence)
        XCTAssertEqual(ready?.mapping.id, windowID)
        XCTAssertNil(NativeClickExposurePipeline.Result.scrolled.unpreparedViewport(receipt, evidence))
        XCTAssertNil(NativeClickExposurePipeline.Result.notApplicable.unpreparedViewport(receipt, evidence))
        evidence.record(.init(kind: .focusNotification, phase: .willSend, detail: "local activation", window: windowID))
        XCTAssertNil(sample.unpreparedViewport(receipt, evidence))
        receipt.recordPreparation("selected another document")
        XCTAssertNil(sample.unpreparedViewport(receipt, .init(target: [:], family: "macos.windowDirected.v1")))
        typealias Stage = SampleNativeClickPreparationPass.Stage
        var calls = [String]()
        for stage in [Stage.initial, .sameWindow(viewport), .afterPreparation] {
            try stage.check(scope: { calls.append("scope") }, operation: { calls.append("operation") })
        }
        XCTAssertEqual(calls, ["scope", "operation", "scope"])
    }

    func testPreparedElementDoesNotQueryTheDirectoryToCopyItsPoint() async throws {
        enum Stop: Error { case cancelled }
        let window = AXUIElementCreateApplication(821)
        let unit = NativeElementPointerUnit(application: .current, window: window, element: window)
        let frame = CGRect(x: 0, y: 0, width: 120, height: 80)
        let mapping = WindowGeometry.WindowMapping(
            id: windowID, pid: 821, frame: frame, title: nil, width: 120, height: 80)
        let preparation = NativeClickWindowPreparation(
            pointer: unit.pointerUnit(mapping: mapping), point: point, needed: false,
            elementGeometry: .init(
                mapping: mapping, frame: frame, visible: frame, candidate: .init(point: point, source: .center)))
        for (prepared, count, expected) in [(true, 1, "guard"), (true, 2, "scope"), (false, 1, "scope")] {
            let intent = try NativePointerIntent(
                unit: "pointer_sequence", kind: "click", parameters: ["button": "left", "count": count],
                foreground: false, element: true)
            var stages = [String]()
            do {
                try await unit.deliver(
                    intent,
                    check: {
                        stages.append("scope");
                        throw Stop.cancelled
                    },
                    guardOperation: {
                        stages.append("guard");
                        throw Stop.cancelled
                    }, onDispatch: { XCTFail() }, onPosted: { XCTFail() }, onCleanupUnknown: { XCTFail() },
                    clickPreparation: prepared ? preparation : nil)
                XCTFail("cancelled input reached dispatch")
            } catch Stop.cancelled {}
            XCTAssertEqual(stages, [expected])
        }
    }

    func testOnlyThePreparedCopyRequiresAnExactElementHit() {
        let element = AXUIElementCreateApplication(71), window = AXUIElementCreateApplication(72)
        let original = NativeElementPointerUnit(application: .current, window: window, element: element)
        let prepared = original.requiring(.contentReceiver, exactElementHit: true)
        XCTAssertEqual(original.hitRequirement, .ordinary)
        XCTAssertEqual(prepared.hitRequirement, .exactElement)
    }

    func testDirectPressCanRejectAChangedReceiverBeforeAnyBusinessEvent() async throws {
        let sequence = try click(positionBeforeGesture: false)
        var events = [CGEventType]()
        do {
            try await sequence.deliver(check: { _, _ in }, post: { event, _ in events.append(event.type) },
                                       canRelease: { true }, skipped: {}, onDispatch: {}, onPosted: {},
                                       beforeFirstInput: { _, positioned in
                                           XCTAssertFalse(positioned)
                                           throw DriverError("fixture receiver changed", code: .inputUnavailable)
                                       })
            XCTFail("the receiver changed before the press")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .inputUnavailable)
        }
        XCTAssertTrue(events.isEmpty)
    }

    func testWindowOrderCleanupOnlyBorrowsAnOriginalWindowDirectedRightClick() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                      "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let element = AXUIElementCreateApplication(71), window = AXUIElementCreateApplication(72)
        let original = NativeElementPointerUnit(application: .current, window: window, element: element)
        let offer = NativeClickContract(routeFamily: "windowDirected", delivery: .windowDirected,
                                        admission: .ready, reason: nil, preparationOptions: [])
        for (button, count, foreground, refined, expected) in [
            ("right", 1, false, false, true), ("left", 1, false, false, false),
            ("right", 2, false, false, false), ("right", 1, true, false, false),
            ("right", 1, false, true, false),
        ] {
            var binding = target
            if refined { binding["node"] = "replacement" }
            let parameters: [String: Any] = ["button": button, "count": count]
            let intent = try NativeIntent(["kind": "click", "parameters": parameters], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                            clickContract: "v2", release: {}, cancelActive: {})
            defer { _ = operation.finish() }
            let pointer = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: parameters,
                                                  foreground: false, element: true)
            let envelope: [String: Any] = ["kind": "pointer_sequence", "primitiveId": "click",
                                           "target": binding, "foreground": foreground]
            if foreground {
                XCTAssertThrowsError(try NativeUnitCommand(envelope))
                continue
            }
            let command = try NativeUnitCommand(envelope)
            let contract = NativePrimitiveContract(id: "click", node: binding["node"] as? String, within: [],
                                                   actuator: nil, receiver: nil, basis: [], unit: .pointer(.click))
            let plan = NativeClickPlan(target: .element(original), offer: offer, pointer: pointer, command: command,
                                       operation: operation, within: [], step: 1)
            XCTAssertEqual(NativeClickPipeline.addressedContextClickTarget(plan, contract: contract) != nil, expected)
        }
    }

    func testCapturedRightClickMayBorrowOptionalWindowOrderEvidence() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                      "surface": "surface", "node": NSNull(), "capture": "image"]).wire
        let mapping = WindowGeometry.WindowMapping(
            id: windowID, pid: NSRunningApplication.current.processIdentifier,
            frame: CGRect(x: 20, y: 30, width: 100, height: 80), title: nil, width: 100, height: 80)
        let unit = NativePointerUnit(application: .current, window: mapping)
        let offer = NativeClickContract(routeFamily: "windowDirected", delivery: .windowDirected,
                                        admission: .ready, reason: nil, preparationOptions: [])
        for (button, count, foreground, expected) in [
            ("right", 1, false, true), ("left", 1, false, false),
            ("right", 2, false, false), ("right", 1, true, false),
        ] {
            let parameters: [String: Any] = ["x": point.x, "y": point.y, "button": button, "count": count]
            let intent = try NativeIntent(["kind": "click", "parameters": parameters], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                            clickContract: "v2", release: {}, cancelActive: {})
            defer { _ = operation.finish() }
            let pointer = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: parameters,
                                                  foreground: false)
            let envelope: [String: Any] = ["kind": "pointer_sequence", "primitiveId": "click",
                                           "target": target, "foreground": foreground]
            if foreground {
                XCTAssertThrowsError(try NativeUnitCommand(envelope))
                continue
            }
            let command = try NativeUnitCommand(envelope)
            let contract = NativePrimitiveContract(id: "click", node: nil, within: [],
                                                   actuator: nil, receiver: nil, basis: [], unit: .pointer(.click))
            let plan = NativeClickPlan(target: .captured(unit), offer: offer, pointer: pointer, command: command,
                                       operation: operation, within: [], step: 1)
            XCTAssertEqual(NativeClickPipeline.addressedContextClickTarget(plan, contract: contract) != nil, expected)
        }
    }

    private func click(global: Bool = false, count: Int = 1, positionBeforeGesture: Bool = true) throws
        -> NativePointerEvents {
        var parameters: [String: Any] = global ? ["x": point.x, "y": point.y] : [:]
        parameters["count"] = count
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: parameters,
            foreground: false, element: !global, screen: global)
        return try NativePointerEvents(request: request, from: point, to: nil,
            viewport: CGSize(width: 100, height: 80), source: XCTUnwrap(CGEventSource(stateID: .privateState)),
            windowID: global ? nil : windowID, positionBeforeGesture: positionBeforeGesture, doubleClickInterval: 1)
    }

    private func trackingEntry() throws -> CGEvent {
        try XCTUnwrap(NSEvent.enterExitEvent(with: .mouseEntered, location: point, modifierFlags: [], timestamp: 0,
            windowNumber: Int(windowID), context: nil, eventNumber: 0, trackingNumber: 0, userData: nil)?.cgEvent)
    }

    func testDisputedPointerHitCanReselectOnlyBeforeRequestedInput() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        for started in [false, true] {
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target)
            if started { receipt.recordAccepted() }
            BuildNativeClickFailurePass.run(NativeChromiumPointDisputed(), command: command, operation: operation,
                offer: nil, receipt: receipt, evidence: evidence)
            XCTAssertEqual(receipt.retryReason, started ? nil : "routeUnavailable")
        }
    }

    func testPriorOperationEffectsPreventASecondPointerRouteEvenIfTheCurrentStepIsEmpty() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        for inputStarted in [false, true] {
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v3", release: {}, cancelActive: {})
            if inputStarted { operation.recordInputDispatch() } else { operation.recordUnconfirmedCleanup() }
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target)
            BuildNativeClickFailurePass.run(NativeChromiumPointDisputed(), command: command, operation: operation,
                offer: nil, receipt: receipt, evidence: evidence)
            XCTAssertNil(receipt.retryReason)
            let continuation = try XCTUnwrap(evidence.wire["continuation"] as? [String: Any])
            XCTAssertEqual(continuation["kind"] as? String, "stop")
        }
    }

    func testLostOriginalViewportCanRefreshIndependentRoutesBeforeInput() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
            admission: .ready, reason: nil, preparationOptions: [])
        let cases: [(error: Error, dispatch: String, expected: String)] = [
            (NativeClickViewportLost(), "notDispatched", "reselectWithinScope"),
            (DriverError("original frozen point changed", code: .inputUnavailable), "notDispatched", "sameCandidateRefresh"),
            (NativeClickViewportLost(), "unknown", "observe"),
        ]
        for item in cases {
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            receipt.dispatch = item.dispatch
            let evidence = NativeClickEvidence(target: target, family: offer.routeFamily)
            if item.dispatch == "unknown" { evidence.markCall("posted") }
            BuildNativeClickFailurePass.run(item.error, command: command, operation: operation,
                offer: offer, receipt: receipt, evidence: evidence)
            let continuation = try XCTUnwrap(evidence.wire["continuation"] as? [String: Any])
            XCTAssertEqual(continuation["kind"] as? String, item.expected)
        }
    }

    func testExhaustedButtonGeometryCanReinspectForANewPlainClickDelivery() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
            admission: .ready, reason: nil, preparationOptions: [])
        let cases: [(parameters: [String: Any], prepared: Bool, started: Bool, continuation: String)] = [
            ([:], false, false, "reselectWithinScope"),
            (["button": "middle"], false, false, "sameCandidateRefresh"),
            (["count": 2], false, false, "sameCandidateRefresh"),
            (["pointerOnly": true], false, false, "sameCandidateRefresh"),
            ([:], true, false, "sameCandidateRefresh"),
            ([:], false, true, "observe"),
        ]
        for item in cases {
            let intent = try NativeIntent(["kind": "click", "parameters": item.parameters], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target, family: offer.routeFamily)
            if item.prepared { receipt.recordPreparation("original receiver preparation") }
            if item.started { receipt.recordAccepted() }
            BuildNativeClickFailurePass.run(NativeClickPointUnavailable.competingControl,
                command: command, operation: operation, offer: offer, receipt: receipt, evidence: evidence)
            let continuation = try XCTUnwrap(evidence.wire["continuation"] as? [String: Any])
            XCTAssertEqual(continuation["kind"] as? String, item.continuation)
        }
    }

    func testLostFrozenClickPointReinspectsOnlyTheOriginalPlainElementBeforeInput() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
            admission: .ready, reason: nil, preparationOptions: [])
        let cases: [(parameters: [String: Any], changedNode: Bool, prepared: Bool, started: Bool, continuation: String)] = [
            ([:], false, false, false, "reselectWithinScope"),
            (["button": "middle"], false, false, false, "sameCandidateRefresh"),
            (["count": 2], false, false, false, "sameCandidateRefresh"),
            (["pointerOnly": true], false, false, false, "sameCandidateRefresh"),
            (["windowCloseControl": true], false, false, false, "sameCandidateRefresh"),
            ([:], true, false, false, "sameCandidateRefresh"),
            ([:], false, true, false, "sameCandidateRefresh"),
            ([:], false, false, true, "stop"),
        ]
        for item in cases {
            var commandTarget = target
            if item.changedNode { commandTarget["node"] = "different-element" }
            let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
                "target": commandTarget, "foreground": false])
            let intent = try NativeIntent(["kind": "click", "parameters": item.parameters], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: commandTarget, onEffect: {})
            let evidence = NativeClickEvidence(target: commandTarget, family: offer.routeFamily)
            if item.prepared { receipt.recordPreparation("original receiver preparation") }
            if item.started { operation.recordInputDispatch() }
            BuildNativeClickFailurePass.run(NativeClickPointUnavailable.frozenPointChanged, command: command, operation: operation,
                offer: offer, receipt: receipt, evidence: evidence)
            let continuation = try XCTUnwrap(evidence.wire["continuation"] as? [String: Any])
            XCTAssertEqual(continuation["kind"] as? String, item.continuation)
            XCTAssertEqual(receipt.retryReason, item.started ? nil : "preconditionChanged")
        }
    }

    @MainActor func testEncodingAGestureDoesNotReportTransportBeforeItIsEntered() throws {
        let evidence = NativeClickEvidence(target: [:])
        evidence.expectPointerPackets(2)
        func transport() throws -> [String: Any] {
            try XCTUnwrap(evidence.wire["transportEvidence"] as? [String: Any])
        }
        let before = try transport()
        XCTAssertEqual(before["kind"] as? String, "none")
        XCTAssertTrue(before["expected"] is NSNull)
        XCTAssertTrue(before["submitted"] is NSNull)
        evidence.markCall("posted")
        evidence.recordPointerPacket()
        let partial = try transport()
        XCTAssertEqual(partial["expected"] as? Int, 2)
        XCTAssertEqual(partial["submitted"] as? Int, 1)
        evidence.recordPointerPacket()
        evidence.markReturned()
        XCTAssertEqual(try transport()["submitted"] as? Int, 2)
    }

    private func verifyInterruptedClick(cancel: Bool) async throws {
        let sequence = try click(), entry = try trackingEntry()
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
            clickContract: "v2", release: {}, cancelActive: {})
        let receipt = NativeExecutionReceipt(target: target, onEffect: {})
        let evidence = NativeClickEvidence(target: target)
        var events = [CGEventType](), stages = [NativeInputActivity.Stage]()
        let task = Task { @MainActor in
            try await sequence.deliver(entry: entry, check: { _, _ in
                if !cancel, events.count == 2 {
                    throw DriverError("the original receiver changed after positioning", code: .inputUnavailable)
                }
            }, post: { event, _ in
                events.append(event.type)
                stages.append(NativeInputActivity.stage)
                if cancel, events.count == 2 { withUnsafeCurrentTask { $0?.cancel() } }
            }, canRelease: { true }, skipped: { XCTFail("a press was never posted") }, onDispatch: {
                receipt.dispatch = "unknown"
                operation.recordInputDispatch()
                evidence.markCall("posted")
            }, onPosted: {
                receipt.recordAccepted()
                evidence.markReturned()
            }, willPostPointerPreparation: receipt.recordNonRepeatablePreparation,
                onNativePreparation: evidence.record)
        }
        do {
            try await task.value
            XCTFail("the click must stop before pressing the button")
        } catch {
            XCTAssertEqual(error is CancellationError, cancel)
            BuildNativeClickFailurePass.run(error, command: command, operation: operation,
                offer: nil, receipt: receipt, evidence: evidence)
        }
        XCTAssertEqual(events, [entry.type, .mouseMoved])
        XCTAssertEqual(stages, [.preparation, .preparation])
        XCTAssertEqual(receipt.preparation, ["window-directed tracking entry", "window-directed hover"])
        XCTAssertTrue(receipt.nonRepeatablePreparation)
        XCTAssertFalse(operation.inputStarted)
        XCTAssertEqual(receipt.acceptedCount, 0)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertNil(receipt.retryReason)
        XCTAssertFalse(evidence.permitsReselection)
        XCTAssertEqual(evidence.preparation.map(\.dispatch), ["dispatched", "dispatched"])
        XCTAssertEqual(evidence.preparation.map(\.window), [windowID, windowID])
        let continuation = try XCTUnwrap(evidence.wire["continuation"] as? [String: Any])
        XCTAssertEqual(continuation["kind"] as? String, "observe")
        do {
            _ = try await operation.execute(step: 2, payload: Data()) {
                XCTFail("a subsequent step replayed a click after an incomplete preparation")
                return [:]
            }
            XCTFail("the original click must be observed before a new attempt")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .executionUnknown)
        }
    }

    func testReceiverLossAfterEntryAndHoverDoesNotReportClickInput() async throws {
        try await verifyInterruptedClick(cancel: false)
    }

    func testCancellationAfterEntryAndHoverDoesNotReportClickInput() async throws {
        try await verifyInterruptedClick(cancel: true)
    }

    func testReleasedTitlePreparationDoesNotPermitRepeatingTheClick() throws {
        let evidence = NativeClickEvidence(target: [:])
        evidence.record(.init(kind: .focusNotification, phase: .willSend, detail: "original window activity", window: windowID))
        evidence.record(.init(kind: .focusNotification, phase: .returned, detail: "original window activity", window: windowID))
        XCTAssertTrue(evidence.permitsReselection)

        evidence.record(.init(kind: .passiveTitle, phase: .willSend, detail: "passive title", window: windowID))
        XCTAssertFalse(evidence.permitsReselection)
        evidence.record(.init(kind: .passiveTitle, phase: .returned, detail: "passive title", window: windowID))
        evidence.fail(dispatch: "notDispatched", cleanup: "complete", retryReason: "preparationUnavailable")

        XCTAssertFalse(evidence.permitsReselection)
        XCTAssertEqual(evidence.preparation.last?.kind, "windowSelection")
        XCTAssertEqual(evidence.preparation.last?.window, windowID)
        XCTAssertEqual(evidence.preparation.last?.dispatch, "dispatched")
        XCTAssertEqual((evidence.wire["continuation"] as? [String: Any])?["kind"] as? String, "observe")
        XCTAssertEqual((evidence.wire["transportEvidence"] as? [String: Any])?["callEntered"] as? Bool, false)
    }

    func testPositionedClickStillSubmitsExactlyOneButtonPair() async throws {
        let entry = try trackingEntry()
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var events = [CGEventType](), stages = [NativeInputActivity.Stage]()
        try await click().deliver(entry: entry, check: { _, _ in }, post: { event, point in
            XCTAssertEqual(point, self.point)
            events.append(event.type)
            stages.append(NativeInputActivity.stage)
        }, canRelease: { true }, skipped: { XCTFail("missing paired release") },
            onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
            willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
        XCTAssertEqual(events, [entry.type, .mouseMoved, .leftMouseDown, .leftMouseUp])
        XCTAssertEqual(stages, [.preparation, .preparation, .input, .input])
        XCTAssertEqual(receipt.preparation, ["window-directed tracking entry", "window-directed hover"])
        XCTAssertEqual(receipt.acceptedCount, 1)
    }

    func testAddressedClickPositionsAfterActivityChangesItsPointerContext() async throws {
        let sequence = try click()
        var posted = [CGEventType]()
        var receiverPoint = CGPoint.zero
        var pointsAtButtons = [CGPoint]()
        var preparations = 0
        try await sequence.deliver(
            check: { _, _ in },
            post: { event, position in
                posted.append(event.type)
                if event.type == .mouseMoved { receiverPoint = position }
                if event.type == .leftMouseDown || event.type == .leftMouseUp { pointsAtButtons.append(receiverPoint) }
            }, canRelease: { true }, skipped: {}, onDispatch: {}, onPosted: {},
            willPostPointerPreparation: { _ in },
            preparePointerContext: {
                preparations += 1
                receiverPoint = CGPoint(x: 85, y: 76)
            }, sleep: { _ in })

        XCTAssertEqual(preparations, 1)
        XCTAssertEqual(posted, [.mouseMoved, .leftMouseDown, .leftMouseUp])
        XCTAssertEqual(pointsAtButtons, [point, point])
    }

    func testDirectedSingleClickChecksTheReceiverAfterTheLastHover() async throws {
        enum Motion: CaseIterable { case still, beforeQuery, duringQuery, outAndBack }
        for motion in Motion.allCases {
            for attachOnRefresh in [false, true] {
                let sequence = try click()
                var cursor = CGPoint(x: 43, y: 17)
                var hovers = 0, checksAfterRefresh = 0, dispatches = 0
                var serial: UInt32 = 0
                var attached = false, positionRequested = false
                var packets = [CGEventType]()
                do {
                    try await sequence.deliver(check: { _, _ in
                        if hovers == 1 && motion == .duringQuery { cursor.x = 62 }
                        if hovers == 2 {
                            checksAfterRefresh += 1
                            XCTAssertTrue(positionRequested)
                        }
                        positionRequested = false
                        if attached { throw DriverError("sheet attached on refresh", code: .blockedByModal) }
                    }, post: { event, point in
                        if event.type == .mouseMoved {
                            hovers += 1
                            XCTAssertEqual(point, self.point)
                            attached = hovers == 2 && attachOnRefresh
                        } else { packets.append(event.type) }
                    }, canRelease: { true }, skipped: { XCTFail("lost the button release") },
                        onDispatch: { dispatches += 1 }, onPosted: {},
                        willPostPointerPreparation: { _ in },
                        beforeFirstInput: { _, positioned in positionRequested = positioned },
                        physicalPointer: { cursor }, physicalMotion: { serial }, sleep: { _ in
                            if hovers == 1 && motion == .beforeQuery { cursor.x = 62 }
                            if hovers == 1 && motion == .outAndBack { serial &+= 2 }
                        })
                    XCTAssertFalse(attached)
                } catch let error as DriverError {
                    XCTAssertTrue(attached)
                    XCTAssertEqual(error.code, .blockedByModal)
                }
                XCTAssertEqual(hovers, motion == .still ? 1 : 2)
                XCTAssertEqual(checksAfterRefresh, motion == .still ? 0 : 1)
                XCTAssertEqual(dispatches, attached ? 0 : 1)
                XCTAssertEqual(packets, attached ? [] : [.leftMouseDown, .leftMouseUp])
            }
        }
    }

    func testAddressedFirstPressRefreshesPositionOnlyAfterPhysicalMotion() async throws {
        enum Motion { case none, changedPosition, samePosition }
        let cases: [(Motion, Bool)] = [(.none, true), (.changedPosition, true), (.samePosition, true), (.samePosition, false)]
        for (motion, prepareActivity) in cases {
            let sequence = try click(count: 2)
            var physical = CGPoint(x: 40, y: 60)
            var motionCount: UInt32 = 0
            var receiver = CGPoint.zero
            var firstHoverPosted = false
            var types = [CGEventType]()
            let prepare: (() async throws -> Void)? = prepareActivity ? {} : nil
            try await sequence.deliver(check: { _, held in
                if !held && firstHoverPosted && motion != .none && !types.contains(.leftMouseDown) {
                    if motion == .changedPosition { physical = CGPoint(x: 64, y: 83) }
                    if motion == .samePosition { motionCount &+= 2 }
                    receiver = physical
                }
            }, post: { event, position in
                if event.type == .mouseMoved {
                    firstHoverPosted = true
                    receiver = position
                }
                if event.type == .leftMouseDown && !types.contains(.leftMouseDown) {
                    XCTAssertEqual(receiver, self.point)
                }
                types.append(event.type)
            }, canRelease: { true }, skipped: {}, onDispatch: {}, onPosted: {},
                willPostPointerPreparation: { _ in }, preparePointerContext: prepare,
                physicalPointer: { physical }, physicalMotion: { motionCount }, sleep: { _ in })
            let positionCount = motion == .none ? 1 : 2
            XCTAssertEqual(types, Array(repeating: .mouseMoved, count: positionCount)
                + [.leftMouseDown, .leftMouseUp, .leftMouseDown, .leftMouseUp])
        }
    }

    func testCapturedClickRefreshesTheReceiverHoverBeforePress() async throws {
        let request = try NativePointerIntent(
            unit: "pointer_sequence", kind: "click", parameters: ["x": point.x, "y": point.y], foreground: false)
        let size = CGSize(width: 100, height: 80)
        let sequence = try NativePointerEvents(
            request: request, from: point, to: nil, viewport: size, source: Input.source(), windowID: windowID)
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var hovered = CGPoint(x: 6, y: 8)
        var consumed: CGPoint?
        try await sequence.deliver(check: { _, _ in }, post: { event, position in
            if event.type == .mouseMoved { hovered = position }
            if event.type == .leftMouseDown { consumed = hovered }
        }, canRelease: { true }, skipped: { XCTFail("missing paired release") },
            onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
            willPostPointerPreparation: receipt.recordNonRepeatablePreparation,
            beforeFirstInput: { _, positioned in XCTAssertTrue(positioned) })
        XCTAssertEqual(consumed, point)
        XCTAssertEqual(receipt.preparation, ["window-directed hover"])
        XCTAssertEqual(receipt.acceptedCount, 1)
    }

    private final class CancelledPopupClick: NativePopupPointerInput {
        let sequence: NativePointerEvents
        let releaseAvailable: Bool
        private(set) var events = [CGEventType]()

        init(sequence: NativePointerEvents, releaseAvailable: Bool) {
            self.sequence = sequence
            self.releaseAvailable = releaseAvailable
        }

        func deliver(
            _ request: NativePointerIntent, check: @escaping @MainActor () throws -> Void, onDispatch: () throws -> Void,
            onPosted: () -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
            onPairedGestureDelivered: @escaping @MainActor () -> Void
        ) async throws {
            try await sequence.deliver(check: { _, _ in try check() }, post: { event, _ in
                self.events.append(event.type)
                if event.type == .leftMouseDown { withUnsafeCurrentTask { $0?.cancel() } }
            }, canRelease: { self.releaseAvailable }, skipped: onCleanupUnknown, onDispatch: onDispatch,
                onPosted: onPosted, onPairedGestureDelivered: onPairedGestureDelivered)
        }
    }

    func testCancelledPopupClickReportsWhetherItsFinalReleaseWasSubmitted() async throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "popup", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let pointer = try NativePointerIntent(unit: command.kind, kind: "click", parameters: [:],
            foreground: false, element: true)
        let offer = NativeClickContract(routeFamily: "popup", delivery: .windowDirected, admission: .ready,
            reason: nil, preparationOptions: [])
        let execution = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
            cancelForSharingStop: {})
        for releaseAvailable in [true, false] {
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target)
            let popup = try CancelledPopupClick(sequence: click(positionBeforeGesture: false),
                releaseAvailable: releaseAvailable)
            let plan = NativeClickPlan(target: .popupPointer(popup), offer: offer, pointer: pointer,
                command: command, operation: operation, within: [], step: 1)
            let task = Task { @MainActor in
                try await DispatchNativeClickPass.run(
                    plan, boundary: .init(checkConditions: {}, checkSelection: {}, markDispatchCheckingReceiver: { checkEndpoint in
                        try checkEndpoint()
                        receipt.dispatch = "unknown"
                        operation.recordInputDispatch()
                    }, beforeDispatch: {}, checkHeldCapturedDrag: {}),
                    receipt: receipt, evidence: evidence, objects: execution.controlAccess.objects)
            }
            do {
                try await task.value
                XCTFail("the original cancellation must be reported")
            } catch is CancellationError {
                BuildNativeClickFailurePass.run(CancellationError(), command: command, operation: operation,
                    offer: offer, receipt: receipt, evidence: evidence)
            }
            XCTAssertEqual(popup.events, releaseAvailable ? [.leftMouseDown, .leftMouseUp] : [.leftMouseDown])
            XCTAssertEqual(receipt.dispatch, releaseAvailable ? "dispatched" : "partial")
            XCTAssertEqual(receipt.cleanup, releaseAvailable ? "complete" : "unknown")
            XCTAssertFalse(receipt.succeeded)
            XCTAssertNil(receipt.retryReason)
        }
    }

    func testCancelledDirectedClickKeepsSubmittedFinalPairAndOriginalFailure() async throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "element", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
            "target": target, "foreground": false])
        let cases = [(1, 1, true, "dispatched"), (2, 2, true, "dispatched"), (2, 1, true, "partial"),
                     (1, 1, false, "partial")]
        for (count, cancelAfterDown, releaseAvailable, expected) in cases {
            let sequence = try click(count: count)
            let intent = try NativeIntent(["kind": "click", "parameters": ["count": count]], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target)
            let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: {
                receipt.dispatch = "unknown"
                operation.recordInputDispatch()
            }, receipt: receipt, evidence: evidence)
            var downs = [Int64](), ups = [Int64]()
            let task = Task { @MainActor in
                try await sequence.deliver(check: { _, _ in }, post: { event, point in
                    XCTAssertEqual(point, self.point)
                    let state = event.getIntegerValueField(.mouseEventClickState)
                    if event.type == .leftMouseDown {
                        downs.append(state)
                        if downs.count == cancelAfterDown { withUnsafeCurrentTask { $0?.cancel() } }
                    } else if event.type == .leftMouseUp { ups.append(state) }
                }, canRelease: { releaseAvailable }, skipped: receipt.recordCleanupUnknown,
                    onDispatch: callbacks.dispatch, onPosted: callbacks.posted,
                    willPostPointerPreparation: receipt.recordNonRepeatablePreparation,
                    onPairedGestureDelivered: { receipt.dispatch = "dispatched" })
            }
            do {
                try await task.value
                XCTFail("the original cancellation must be reported")
            } catch is CancellationError {
                BuildNativeClickFailurePass.run(CancellationError(), command: command, operation: operation,
                    offer: nil, receipt: receipt, evidence: evidence)
            }
            XCTAssertEqual(downs, (1...cancelAfterDown).map(Int64.init))
            XCTAssertEqual(ups, releaseAvailable ? downs : [])
            XCTAssertEqual(receipt.acceptedCount, cancelAfterDown)
            XCTAssertEqual(receipt.dispatch, expected)
            XCTAssertEqual(receipt.cleanup, releaseAvailable ? "complete" : "unknown")
            XCTAssertTrue(receipt.detail.contains("CancellationError"))
            XCTAssertFalse(receipt.succeeded)
            XCTAssertNil(receipt.retryReason)
            XCTAssertEqual((evidence.wire["continuation"] as? [String: Any])?["kind"] as? String, "observe")
        }
    }

    func testMovedElementCanReacquireOneExactPointOnlyBeforeItsFirstPress() async throws {
        enum Change: CaseIterable { case stable, translated, layout, resize, blocked, hidden, neighbor, replaced, foreign, movedAgain, frozen }
        typealias Geometry = NativeElementPointerUnit.Geometry
        let frame = CGRect(x: 4, y: 6, width: 220, height: 110)
        func geometry(_ change: Change) -> Geometry {
            let translated = [Change.translated, .resize].contains(change)
            var bounds = translated ? frame.offsetBy(dx: 96, dy: 0) : frame
            if change == .resize { bounds.size.width += 40 }
            let window = WindowGeometry.WindowMapping(
                id: change == .replaced ? windowID + 1 : windowID, pid: change == .foreign ? 25 : 24,
                frame: bounds, title: nil, width: Int(bounds.width), height: 110)
            let dx: CGFloat = [.stable, .neighbor].contains(change) ? 0 : 96
            let rect = CGRect(x: 10 + dx, y: 18, width: 45, height: 35)
            return .init(mapping: window, frame: rect, visible: rect,
                         candidate: .init(point: CGPoint(x: point.x + dx, y: point.y), source: .center))
        }
        let original = geometry(.stable)
        for change in Change.allCases {
            var current = original, confirmed = original, refreshes = 0
            var types = [CGEventType](), points = [CGPoint]()
            var failure: Error?
            do {
                try await click().deliver(check: { _, _ in
                    guard !types.isEmpty else { return }
                    confirmed = try original.positionedPoint(canRefresh: change != .frozen, verify: { selected in
                        if change == .blocked { throw DriverError("sheet", code: .blockedByModal) }
                        if change == .neighbor || !selected.same(as: current) {
                            throw NativeClickPointUnavailable.frozenPointChanged
                        }
                        return current
                    }, resample: {
                        refreshes += 1
                        if change == .hidden { return nil }
                        let sample = current
                        if change == .movedAgain { current = original }
                        return sample
                    })
                }, post: { event, _ in
                    types.append(event.type)
                    if event.type == .mouseMoved { current = geometry(change) }
                    else {
                        BackgroundEvents.addressPointerEvent(event, window: confirmed.mapping, point: confirmed.point)
                        points.append(event.location)
                    }
                }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
                   willPostPointerPreparation: { _ in }, sleep: { _ in })
            } catch { failure = error }
            if [.stable, .translated, .layout, .resize].contains(change) {
                XCTAssertNil(failure, "\(change)")
                XCTAssertEqual(types, [.mouseMoved, .leftMouseDown, .leftMouseUp])
                XCTAssertEqual(points, [current.point, current.point])
            } else {
                XCTAssertEqual(types, [.mouseMoved], "\(change)")
                XCTAssertEqual((failure as? ClassifiedFailure)?.code, change == .blocked ? .blockedByModal : .inputUnavailable)
            }
            XCTAssertEqual(refreshes, [.stable, .blocked, .frozen].contains(change) ? 0 : 1, "\(change)")
        }
    }

    func testPositionedElementClickRetainsExactHitWhenOriginalWindowMoves() async throws {
        typealias WindowLocation = @convention(c) (CGEvent) -> CGPoint
        let location = unsafeBitCast(try XCTUnwrap(dlsym(UnsafeMutableRawPointer(bitPattern: -2),
            "CGEventGetWindowLocation")), to: WindowLocation.self)
        let frame = CGRect(x: 4, y: 6, width: 100, height: 80)
        let moved = frame.offsetBy(dx: 3, dy: 8)
        let candidate = NativeElementHitSelection.Candidate(point: point, source: .center)
        func geometry(_ frame: CGRect, id: CGWindowID? = nil, pid: pid_t = 24) -> NativeElementPointerUnit.Geometry {
            let mapping = WindowGeometry.WindowMapping(id: id ?? windowID, pid: pid, frame: frame,
                title: nil, width: 100, height: 80)
            let elementFrame = CGRect(x: 10, y: 18, width: 45, height: 35)
                .offsetBy(dx: frame.minX - 4, dy: frame.minY - 6)
            return .init(mapping: mapping, frame: elementFrame, visible: elementFrame.intersection(frame),
                candidate: candidate)
        }
        let original = geometry(frame), translated = geometry(moved)
        XCTAssertFalse(translated.permitsFrozenDispatch(from: original, basis: .exactHit, preservesFrame: true,
            kind: .click, exactOriginalHit: true, allowWindowTranslation: true))
        XCTAssertFalse(translated.permitsFrozenDispatch(from: original, basis: .ownedControlPart, preservesFrame: false,
            kind: .click, exactOriginalHit: false, allowWindowTranslation: true))
        XCTAssertFalse(translated.permitsFrozenDispatch(from: original, basis: .exactHit, preservesFrame: false,
            kind: .click, exactOriginalHit: false, allowWindowTranslation: true))
        for conflict in [geometry(moved, id: windowID + 1), geometry(moved, pid: 25),
                         geometry(moved.insetBy(dx: -4, dy: -4)), geometry(frame.offsetBy(dx: 100, dy: 0))]
        {
            XCTAssertFalse(conflict.permitsFrozenDispatch(from: original, basis: .exactHit, preservesFrame: false,
                kind: .click, exactOriginalHit: true, allowWindowTranslation: true))
        }
        var latest = original, destination = original.mapping
        var positioned = false
        var accepted = 0
        var posted = [(CGEventType, CGPoint)]()
        let entry = try trackingEntry()
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        try await click().deliver(entry: entry, check: { screen, _ in
            XCTAssertEqual(screen, self.point)
            guard latest.permitsFrozenDispatch(from: original, basis: .exactHit, preservesFrame: false,
                kind: .click, exactOriginalHit: true, allowWindowTranslation: positioned)
            else { throw DriverError("the original element point is unavailable", code: .inputUnavailable) }
            destination = latest.mapping
        }, post: { event, screen in
            BackgroundEvents.addressPointerEvent(event, window: destination, point: screen)
            XCTAssertEqual(event.location, self.point)
            XCTAssertEqual(event.getIntegerValueField(.eventTargetUnixProcessID), 24)
            XCTAssertEqual(event.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(self.windowID))
            posted.append((event.type, location(event)))
            if event.type == .mouseMoved { latest = translated }
        }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {},
            onPosted: { accepted += 1 }, willPostPointerPreparation: receipt.recordNonRepeatablePreparation,
            beforeFirstInput: { _, didPosition in positioned = didPosition })
        XCTAssertEqual(posted.map(\.0), [entry.type, .mouseMoved, .leftMouseDown, .leftMouseUp])
        XCTAssertEqual(posted.map(\.1), [CGPoint(x: 20, y: 30), CGPoint(x: 20, y: 30),
                                         CGPoint(x: 17, y: 22), CGPoint(x: 17, y: 22)])
        XCTAssertEqual(accepted, 1)
    }

    func testCancelledGlobalPointerReportsWhetherItsFinalPairWasSubmitted() async throws {
        let end = CGPoint(x: 92, y: 42)
        let dragRequest = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
            "fromX": point.x, "fromY": point.y, "toX": end.x, "toY": end.y], foreground: false, screen: true)
        let drag = try NativePointerEvents(request: dragRequest, from: point, to: end,
            viewport: CGSize(width: 100, height: 80), source: XCTUnwrap(CGEventSource(stateID: .privateState)))
        let single = try click(global: true)
        let double = try click(global: true, count: 2)
        for (sequence, cancelEvent, cancelPoint, presses, expected) in [
            (single, CGEventType.leftMouseDown, point, 1, "dispatched"),
            (double, .leftMouseDown, point, 1, "partial"),
            (double, .leftMouseDown, point, 2, "dispatched"),
            (drag, .leftMouseDragged, point, 1, "partial"),
            (drag, .leftMouseDragged, end, 1, "dispatched"),
        ] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var downs = [Int64](), ups = [Int64]()
            var acceptedTypes = [CGEventType]()
            let task = Task { @MainActor in
                try await NativeGlobalInputUnit.deliverPointer(sequence, receipt: receipt, check: {},
                    onDispatch: { receipt.dispatch = "unknown" }) { event, at in
                    let state = event.getIntegerValueField(.mouseEventClickState)
                    if event.type == .leftMouseDown { downs.append(state) }
                    if event.type == .leftMouseUp {
                        XCTAssertEqual(at, cancelPoint == end ? end : self.point)
                        ups.append(state)
                    } else {
                        acceptedTypes.append(event.type)
                    }
                    if event.type == cancelEvent, at == cancelPoint, downs.count == presses {
                        withUnsafeCurrentTask { $0?.cancel() }
                    }
                }
            }
            do {
                try await task.value
                XCTFail("the original cancellation must be reported")
            } catch is CancellationError {
                receipt.recordFailure(CancellationError())
            }
            XCTAssertEqual(downs, (1...presses).map(Int64.init))
            XCTAssertEqual(ups, downs)
            XCTAssertEqual(acceptedTypes.first, .mouseMoved)
            XCTAssertEqual(receipt.acceptedCount, acceptedTypes.count)
            XCTAssertEqual(receipt.dispatch, expected)
            XCTAssertEqual(receipt.cleanup, "complete")
            XCTAssertTrue(receipt.detail.contains("CancellationError"))
            XCTAssertFalse(receipt.succeeded)
            XCTAssertNil(receipt.retryReason)
        }
    }

    func testInterruptedGlobalClickRetainsActualMouseMotionAsInput() async throws {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var events = [CGEventType](), stages = [NativeInputActivity.Stage]()
        do {
            try await NativeGlobalInputUnit.deliverPointer(try click(global: true), receipt: receipt, check: {
                if !events.isEmpty { throw DriverError("operation stopped", code: .inputUnavailable) }
            }, onDispatch: { receipt.dispatch = "unknown" }) { event, _ in
                events.append(event.type)
                stages.append(NativeInputActivity.stage)
            }
            XCTFail("the click must stop after its physical move")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .inputUnavailable)
            receipt.recordFailure(error)
        }
        XCTAssertEqual(events, [.mouseMoved])
        XCTAssertEqual(stages, [.input])
        XCTAssertTrue(receipt.preparation.isEmpty)
        XCTAssertEqual(receipt.acceptedCount, 1)
        XCTAssertEqual(receipt.dispatch, "partial")
    }
}
