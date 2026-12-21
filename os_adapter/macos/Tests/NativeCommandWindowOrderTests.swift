// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeCommandWindowOrderTests: XCTestCase {
    func testIndependentObjectActivityBorrowsOnlyItsOwnRegisteredWindowForOrderRestoration() throws {
        let state = NativeDesktopState()
        let execution = NativeExecution(state: state, session: "activity", cancelActive: {}, cancelForSharingStop: {})
        let scopes = NativeScopeResolver(session: "activity", applications: state.applications, appSelections: state.appSelections,
            sharing: state.sharing, desktop: { state.desktop }, directory: execution.directory, captures: execution.captures,
            pointer: state.pointer)
        // The standalone XCTest process can have an unregistered AppKit PID (-1).
        // Use the same registered owner for the synthetic mapping and its scope.
        let owner = try XCTUnwrap(([NSRunningApplication.current] + NSWorkspace.shared.runningApplications).first {
            !$0.isTerminated && NativeProcessIdentity.read($0.processIdentifier) != nil
        })
        let process = try XCTUnwrap(NativeProcessIdentity.read(owner.processIdentifier))
        for id: CGWindowID in [37, 91] {
            let mapping = WindowGeometry.WindowMapping(id: id, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0)
            let window = NativeWindows.Window(application: owner, process: process, mapping: mapping, onScreen: true)
            let binding = execution.directory.retainDesktopWindow(window, owner: owner)
            let unit = try XCTUnwrap(scopes.retainedWriteActivity(binding) as? NativeApplicationContextUnit)
            XCTAssertEqual(unit.commandWindow, id)
        }
        XCTAssertNil(scopes.retainedWriteActivity(["surface": "expired"]))
    }

    @MainActor private final class Desktop {
        let user = NativeWindowOrder.Window(id: 106, pid: 709, frame: CGRect(x: 0, y: 30, width: 2560, height: 1410))
        let doc = NativeWindowOrder.Window(id: 6819, pid: 32051, frame: CGRect(x: 416, y: 193, width: 1728, height: 1084))
        var windows: [NativeWindowOrder.Window]
        var available = true
        var owned = true
        var confirmsRaise = true
        var events = [String]()

        init() { windows = [user, doc] }

        func capture() -> NativeCommandWindowOrder {
            NativeCommandWindowOrder(user: user.pid, owner: doc.pid, window: doc.id, original: windows,
                sample: { self.available ? self.windows : nil }, owned: { self.owned }, raise: { prefix, _, check, onCall in
                    guard (try? check()) != nil else { return nil }
                    onCall()
                    self.events.append("AXRaise")
                    if self.confirmsRaise { self.windows = prefix }
                    return self.confirmsRaise
                })
        }
    }

    func testUserCopyDuringCommandOrderSampleStopsBeforeTheFirstDown() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        let desktop = Desktop(), owner = NativeForegroundResponsibility(watchActivation: false)
        let intent = try NativeIntent(["kind": "paste", "parameters": ["text": "task"]], mode: "write")
        let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                 foregroundResponsibility: owner, release: {}, cancelActive: {})
        defer { _ = op.finish() }
        owner.commandOrder = NativeCommandWindowOrder(
            user: desktop.user.pid, owner: desktop.doc.pid, window: desktop.doc.id, original: desktop.windows,
            sample: {
                desktop.events.append("sample")
                board.clearContents()
                XCTAssertTrue(board.setString("user", forType: .string))
                return desktop.windows
            }, owned: { true }, raise: { _, _, _, _ in XCTFail("no crossing"); return false })
        XCTAssertThrowsError(try op.recordInputDispatch {
            desktop.events.append("validate")
            try transaction.validateOwnership()
        }) { XCTAssertTrue($0 is PasteboardTransaction.OwnershipChanged) }
        XCTAssertEqual(desktop.events, ["sample", "validate"])
        XCTAssertFalse(op.inputStarted)
        XCTAssertEqual(transaction.restore(), .ownershipLost)
        XCTAssertEqual(board.string(forType: .string), "user")
    }

    func testOrderSampleOccursOnceButTheEndpointIsCheckedForEveryPress() throws {
        for hasOrder in [false, true] {
            let desktop = Desktop(), owner = NativeForegroundResponsibility(watchActivation: false)
            let intent = try NativeIntent(["kind": "key", "parameters": ["key": "super+s"]], mode: "write")
            let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                foregroundResponsibility: hasOrder ? owner : nil, release: {}, cancelActive: {})
            defer { _ = op.finish() }
            if hasOrder {
                owner.commandOrder = NativeCommandWindowOrder(
                    user: desktop.user.pid, owner: desktop.doc.pid, window: desktop.doc.id, original: desktop.windows,
                    sample: { desktop.events.append("sample"); return nil },
                    owned: { true }, raise: { _, _, _, _ in XCTFail(); return false })
            }
            op.recordInputDispatch { desktop.events.append("first") }
            XCTAssertThrowsError(try op.recordInputDispatch {
                desktop.events.append("second")
                throw CancellationError()
            })
            XCTAssertTrue(op.inputStarted)
            XCTAssertEqual(desktop.events, hasOrder ? ["sample", "first", "second"] : ["first", "second"])
        }
    }

    func testRestoringTheUsersOrderRecordsTheRaiseButPreservesTheOtherProcessesPendingFocus() async throws {
        let desktop = Desktop(), owner = NativeForegroundResponsibility(watchActivation: false)
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "x"]], mode: "write")
        let op = NativeOperation(
            timeoutMs: 3000, writable: true, intent: intent, target: [:], foregroundResponsibility: owner, release: {},
            cancelActive: {})
        defer { _ = op.finish() }
        let history = try XCTUnwrap(op.receiverFocus)
        let probe = NativeReceiverFocusProbe(
            root: AXUIElementCreateApplication(desktop.doc.pid), window: AXUIElementCreateApplication(11),
            previous: AXUIElementCreateApplication(12), field: AXUIElementCreateApplication(13))
        let attempt = NativeReceiverFocusHandoff.Attempt(probe: probe, foreground: false, observeUntil: 2)
        func take() -> TimeInterval? {
            history.take(root: probe.root, window: probe.window, field: probe.field, foreground: false)?.observeUntil
        }
        var effects = 0
        let receipt = NativeExecutionReceipt(target: [:], receiverFocus: history) { effects += 1 }
        owner.commandOrder = desktop.capture()
        desktop.windows = [desktop.doc, desktop.user]
        history.retain(attempt)
        await owner.finishCommandWindowOrder(keepForKey: false, deadline: op.deadline, receipt: receipt)
        XCTAssertEqual(desktop.events, ["AXRaise"])
        XCTAssertEqual(receipt.preparation.count, 1)
        XCTAssertEqual(effects, 1)
        XCTAssertEqual(take(), 2)
        history.retain(attempt)
        receipt.recordPreparation("select a different window")
        XCTAssertNil(take())
        XCTAssertEqual(effects, 2)
    }

    func testOnePreparationCrossingIsRestoredAfterTheKeyPairWithoutAProcessActivation() async throws {
        let desktop = Desktop(), owner = NativeForegroundResponsibility(watchActivation: false)
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "super+p"], "globalInput": false], mode: "write")
        let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                 foregroundResponsibility: owner, release: {}, cancelActive: {})
        defer { _ = op.finish() }
        func step(_ number: Int64) async throws -> [String: Any] {
            try await op.execute(step: number, payload: Data([UInt8(number)])) {
                let activity = NativeInputActivity(operation: op.token, step: number,
                    command: number == 1 ? "prepare_receiver" : "key_sequence", intent: "key", target: [:],
                    globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(709)] }, emit: { _ in })
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                return await NativeInputActivity.$current.withValue(activity) {
                    let current = NativeForegroundResponsibility.current
                    if number == 1 {
                        current?.commandOrder = desktop.capture()
                        desktop.events.append("type13")
                        desktop.windows = [desktop.doc, desktop.user]
                    } else {
                        op.recordInputDispatch()
                        XCTAssertEqual(desktop.windows, [desktop.doc, desktop.user])
                        desktop.events += ["P down", "P up"]
                        receipt.dispatch = "dispatched"
                    }
                    await current?.finishCommandWindowOrder(keepForKey: number == 1, deadline: op.deadline, receipt: receipt)
                    receipt.impact = activity.finish(dispatch: receipt.dispatch, cleanup: receipt.cleanup)
                    return receipt.wire
                }
            }
        }
        let prepared = try await step(1)
        XCTAssertEqual((prepared["impact"] as? [String: Any])?["foregroundRestoration"] as? String, "retained")
        XCTAssertEqual(desktop.events, ["type13"])
        let completed = try await step(2)
        _ = try await step(2)
        XCTAssertEqual(desktop.events, ["type13", "P down", "P up", "AXRaise"])
        XCTAssertEqual(desktop.windows, [desktop.user, desktop.doc])
        let impact = try XCTUnwrap(completed["impact"] as? [String: Any])
        XCTAssertEqual(impact["foregroundChanged"] as? String, "no")
        XCTAssertEqual(impact["foregroundRestoration"] as? String, "restored")
        XCTAssertEqual(completed["dispatch"] as? String, "dispatched")
    }

    func testUserActivityDuringTheNativeWillCallObservationPreventsTheRaise() {
        var owns = true, invokes = 0
        var records = [[String: Any]]()
        let activity = NativeInputActivity(operation: "original", step: 2, command: "key_sequence", intent: "key",
            target: [:], globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(709)] },
            emit: { record in
                if record["phase"] as? String == "willCall" { owns = false }
                records.append(record)
            })
        let proxy = AXUIElementCreateApplication(709)
        let status = NativeInputActivity.$current.withValue(activity) {
            NativeInputActivity.accessibility(proxy, mechanism: "AXRaise", focus: true, window: 106, allowCall: { owns }) {
                invokes += 1
                return .success
            }
        }
        XCTAssertEqual(status, .cannotComplete)
        XCTAssertEqual(invokes, 0)
        XCTAssertEqual(records.last?["nativeInvoked"] as? Bool, false)
    }

    func testUnconfirmedWindowOrderDoesNotInvalidateACompletedInputPair() async throws {
        let desktop = Desktop(), owner = NativeForegroundResponsibility(watchActivation: false)
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "super+p"], "globalInput": false], mode: "write")
        let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                 foregroundResponsibility: owner, release: {}, cancelActive: {})
        owner.commandOrder = desktop.capture()
        desktop.windows = [desktop.doc, desktop.user]
        desktop.confirmsRaise = false

        let completed = try await op.execute(step: 1, payload: Data([1])) {
            let activity = NativeInputActivity(operation: op.token, step: 1,
                command: "key_sequence", intent: "key", target: [:], globalInputAllowed: false,
                snapshot: { ["foregroundPID": desktop.user.pid] }, emit: { _ in })
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            return await NativeInputActivity.$current.withValue(activity) {
                op.recordInputDispatch()
                desktop.events += ["P down", "P up"]
                receipt.dispatch = "dispatched"
                await owner.finishCommandWindowOrder(keepForKey: false, deadline: op.deadline, receipt: receipt)
                receipt.impact = activity.finish(dispatch: receipt.dispatch, cleanup: receipt.cleanup)
                return receipt.wire
            }
        }

        XCTAssertEqual(completed["dispatch"] as? String, "dispatched")
        XCTAssertEqual(completed["cleanup"] as? String, "complete")
        XCTAssertEqual((completed["impact"] as? [String: Any])?["foregroundRestoration"] as? String, "unknown")
        XCTAssertEqual(desktop.events, ["P down", "P up", "AXRaise"])
        XCTAssertEqual(op.finish(), "complete")
    }

    func testMissingPreKeySampleDoesNotEraseWitnessedInterference() async {
        let desktop = Desktop(), order = desktop.capture()
        desktop.windows = [desktop.doc, desktop.user]
        XCTAssertTrue(order.observeBeforeInput())
        desktop.available = false
        XCTAssertFalse(order.observeBeforeInput())
        desktop.available = true
        let result = await order.finish(deadline: .infinity, check: {}, onCall: {})
        XCTAssertEqual(result, .unknown)
        XCTAssertTrue(desktop.events.isEmpty)
    }

    func testFinishingOrStoppingBetweenPreparationAndDispatchAccountsForTheOwnedCrossing() async throws {
        for reason in ["finished", "cancelled", "connection_closed", "deadline_exceeded", "sharing_stopped"] {
            let desktop = Desktop(), owner = NativeForegroundResponsibility(watchActivation: false)
            let intent = try NativeIntent(["kind": "key", "parameters": ["key": "super+p"], "globalInput": false], mode: "write")
            let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                     foregroundResponsibility: owner, release: {}, cancelActive: {})
            owner.commandOrder = desktop.capture()
            desktop.windows = [desktop.doc, desktop.user]
            await owner.finishCommandWindowOrder(keepForKey: true, deadline: op.deadline,
                                                receipt: .init(target: [:], onEffect: {}))
            if reason == "finished" {
                var effects = 0
                await op.finishPreparedCommandWindow { effects += 1 }
                XCTAssertEqual(effects, 1)
            } else { op.stop(reason) }
            XCTAssertEqual(op.finish(), reason == "finished" ? "complete" : "unknown", reason)
            XCTAssertEqual(desktop.events, reason == "finished" ? ["AXRaise"] : [], reason)
            XCTAssertNil(owner.commandOrder, reason)
        }
    }

    func testOnlyTheStillOwnedPreKeyCrossingCanBeRestored() async {
        for scenario in ["user input", "user switched back", "key opened window", "already returned", "only after key"] {
            let desktop = Desktop(), order = desktop.capture()
            if scenario != "only after key" { desktop.windows = [desktop.doc, desktop.user] }
            _ = order.observeBeforeInput()
            switch scenario {
            case "user input": desktop.owned = false
            case "user switched back": order.observeActivation(88); order.observeActivation(desktop.user.pid)
            case "key opened window":
                desktop.windows.insert(.init(id: 8000, pid: desktop.doc.pid, frame: desktop.doc.frame), at: 0)
            case "already returned": desktop.windows = [desktop.user, desktop.doc]
            default: desktop.windows = [desktop.doc, desktop.user]
            }
            let result = await order.finish(deadline: .infinity, check: {}, onCall: {})
            let expected: NativeForegroundRestorationScope.Outcome =
                scenario.hasPrefix("user ") ? .ownershipLost : scenario == "key opened window" ? .retained : .notNeeded
            XCTAssertEqual(result, expected, scenario)
            XCTAssertTrue(desktop.events.isEmpty, scenario)
        }
    }
}
