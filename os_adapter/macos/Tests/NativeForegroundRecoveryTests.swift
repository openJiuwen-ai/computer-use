// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeForegroundRecoveryTests: XCTestCase {
    func testHandbackReceiptUsesActualInputProgressInsideAnInputScope() {
        var progress: NativeForegroundRestorationScope.InputState = .notDispatched
        let scope = NativeForegroundRestorationScope(target: nil, onPreparation: { _ in }, onCleanupUnknown: {},
            afterInput: true, inputState: { progress }, presentation: { .absent })
        XCTAssertEqual(scope.restorationDetail, "return original foreground before background input")
        progress = .completed
        XCTAssertEqual(scope.restorationDetail, "return original foreground after requested input")
    }

    func testEOFAfterLocalSelectionReturnsOnlyAnIdleUndispatchedLoan() async throws {
        let app = NativeProcessIdentity(pid: 100, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let previous = NativeForegroundWindow(element: AXUIElementCreateApplication(101), id: 1)
        let selected = NativeForegroundWindow(element: AXUIElementCreateApplication(102), id: 2)
        let third = NativeForegroundWindow(element: AXUIElementCreateApplication(103), id: 3)
        for mode in ["idle", "unconfirmed", "cancel", "unknown", "posted", "other", "activity", "lateActivity", "lateWindow"] {
            let lifetime = RequestLifetime()
            var focused = previous
            var activity: UInt32 = 0
            var interrupted = false
            let owner = NativeForegroundResponsibility(
                snapshot: { .init(foregroundPID: app.pid, activity: [activity]) },
                process: { $0 == app.pid ? app : nil }, window: { _ in focused },
                check: { if interrupted { throw CancellationError() } }, watchActivation: false)
            defer { owner.stop() }
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(
                    target: app, onPreparation: { _ in }, onCleanupUnknown: { XCTFail() }, afterInput: true,
                    inputState: { mode == "unknown" ? .uncertain : mode == "posted" ? .completed : .notDispatched },
                    presentation: { .absent })
                try scope.claimLocalWindowSelection(previous: previous, selected: selected)
                scope.record(.init(kind: .windowSelection, phase: .willSend, detail: "loan", window: selected.id))
                if mode != "unconfirmed" {
                    scope.record(.init(kind: .windowSelection, phase: .returned, detail: "loan", window: selected.id))
                }
                focused = mode == "other" ? third : selected
                if mode == "activity" { activity += 1 }
                interrupted = true
                if mode != "cancel" { lifetime.inputClosed {} }
                var calls = 0
                let returned = try await RequestDiagnostics.$lifetime.withValue(lifetime) {
                    try await scope.finish { original, owns, invoked in
                        if mode == "lateActivity" { activity += 1 }
                        if mode == "lateWindow" { focused = third }
                        guard owns() else { return .cannotComplete }
                        XCTAssertTrue(original.matches(previous))
                        invoked()
                        calls += 1
                        focused = original
                        return .success
                    }
                }
                XCTAssertEqual(calls, mode == "idle" ? 1 : 0, mode)
                XCTAssertEqual(returned, mode == "idle", mode)
            }
        }
    }

    func testLocalWindowSelectionChecksAndReturnsOnlyItsOwnWindow() async throws {
        let app = NativeProcessIdentity(pid: 100, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let windows = [1, 2, 3].map { NativeForegroundWindow(element: AXUIElementCreateApplication(pid_t($0)), id: UInt32($0)) }
        let previous = windows[0], selected = windows[1], third = windows[2]
        var focused = previous
        let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: app.pid, activity: [0]) },
            process: { $0 == app.pid ? app : nil }, window: { _ in focused }, watchActivation: false)
        try await NativeForegroundResponsibility.$current.withValue(owner) {
            let scope = NativeForegroundRestorationScope(target: app, onPreparation: { _ in XCTFail() },
                onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .notDispatched }, presentation: { .absent })
            try scope.claimLocalWindowSelection(previous: previous, selected: selected)
            XCTAssertThrowsError(try scope.validateLocalWindowSelection(requireSelected: true))
            focused = selected
            XCTAssertNoThrow(try scope.validateLocalWindowSelection(requireSelected: true))
            focused = third
            XCTAssertThrowsError(try scope.validateLocalWindowSelection())
            let restored = try await scope.finish()
            XCTAssertFalse(restored)
        }
    }

    func testReleasedModifierAfterClipboardConflictCanReturnOnlyItsOwnIdleDocument() async throws {
        let app = NativeProcessIdentity(pid: 100, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let previous = NativeForegroundWindow(element: AXUIElementCreateApplication(101), id: 1)
        let selected = NativeForegroundWindow(element: AXUIElementCreateApplication(102), id: 2)
        for mode in ["released", "posted", "unknownRelease", "menu", "unknown", "active", "pending", "other", "same"] {
            var focused = previous
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: app.pid, activity: [0]) },
                process: { $0 == app.pid ? app : nil }, window: { _ in focused }, watchActivation: false)
            defer { owner.stop() }
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: app, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .uncertain }, presentation: { .absent })
                if mode != "other" {
                    try scope.claimLocalWindowSelection(previous: previous, selected: selected)
                    focused = selected
                    try scope.validateLocalWindowSelection(requireSelected: true)
                }
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                receipt.dispatch = "unknown"
                receipt.recordAccepted()
                let mainKeyPosted = mode == "posted"
                if mainKeyPosted { receipt.recordAccepted() }
                let restoration: PasteboardTransaction.RestoreResult = mode == "same" ? .restored : .ownershipLost
                receipt.recordClipboardRestore(restoration, mainKeyPosted: mainKeyPosted)
                scope.observeLocalPaste(receipt, restoration: restoration, mainKeyPosted: mainKeyPosted)
                if mode == "unknownRelease" { receipt.recordCleanupUnknown() }
                var returns = 0
                let result = await NativeForegroundRestorationScope.finishPhase(
                    input: scope.restorationInput,
                    activity: mode == "active" ? .userActivity : mode == "pending" ? .ownInputPending : .settled,
                    inspect: { mode == "menu" ? .transientResult : mode == "unknown" ? .unknownResult : .noTransientResult },
                    restore: { returns += 1; return true }, retain: { _ in })
                XCTAssertEqual(result, mode == "released", mode)
                XCTAssertEqual(returns, mode == "released" ? 1 : 0, mode)
                receipt.recordFailure(DriverError("paste interrupted", code: .inputUnavailable))
                XCTAssertEqual(receipt.dispatch, "partial")
                XCTAssertNil(receipt.retryReason)
            }
        }
    }

    func testDisconnectedPasteReturnsOnlyAReleasedModifierOrAnObservedEditToItsOriginalWindow() async throws {
        let app = NativeProcessIdentity(pid: 100, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let previous = NativeForegroundWindow(element: AXUIElementCreateApplication(101), id: 1)
        let selected = NativeForegroundWindow(element: AXUIElementCreateApplication(102), id: 2)
        let other = NativeForegroundWindow(element: AXUIElementCreateApplication(103), id: 3)
        let observed = ["observed", "observedRange", "partialObserved", "observedLateMenu", "observedActive",
                        "observedOther", "observedUnknownRelease", "observedLost", "observedLateActivity"]
        for mode in observed + ["released", "lostClipboard", "active", "other", "unknownRelease", "posted", "unconfirmed",
                     "menu", "missing", "unknown", "lateActivity", "lateMenu", "noPaste", "failed", "regular"] {
            let expected = ["released", "lostClipboard", "observed", "observedRange", "partialObserved"].contains(mode)
            let posted = mode == "posted" || observed.contains(mode)
            let completed = posted && mode != "partialObserved"
            var focused = previous
            var activity: UInt32 = 0
            var stopped = false
            var windows: Set<CGWindowID> = [1, 2]
            let lifetime = RequestLifetime()
            let owner = NativeForegroundResponsibility(
                snapshot: { .init(foregroundPID: app.pid, activity: [activity]) },
                process: { $0 == app.pid ? app : nil }, window: { _ in focused },
                check: { if stopped { throw CancellationError() } }, watchActivation: false)
            defer { owner.stop() }
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                let scope = NativeForegroundRestorationScope(target: app, onPreparation: { _ in },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { completed ? .completed : .uncertain },
                    presentation: { .absent }, visibleWindows: { _, _ in
                        if mode == "missing" || (mode == "unknown" && stopped) { return nil }
                        return windows
                    })
                try scope.claimLocalWindowSelection(previous: previous, selected: selected)
                scope.record(.init(kind: .windowSelection, phase: .willSend, detail: "loan", window: selected.id))
                if mode != "unconfirmed" {
                    scope.record(.init(kind: .windowSelection, phase: .returned, detail: "loan", window: selected.id))
                }
                focused = selected
                scope.willDispatchInput()
                receipt.dispatch = completed ? "dispatched" : "unknown"
                receipt.recordAccepted()
                if posted { receipt.recordAccepted() }
                let result: PasteboardTransaction.RestoreResult = mode == "lostClipboard" || mode == "observedLost" ? .ownershipLost
                    : mode == "noPaste" ? .notUsed : mode == "failed" ? .failed : .restored
                let evidence: NativeTextPasteObservation.Evidence? = !observed.contains(mode) ? nil
                    : mode == "observedRange" ? .editedRange : .wholeValue
                receipt.recordClipboardRestore(result, observed: evidence, mainKeyPosted: posted)
                scope.observeLocalPaste(receipt, restoration: result, mainKeyPosted: posted)
                if mode == "unknownRelease" || mode == "observedUnknownRelease" { receipt.recordCleanupUnknown() }
                stopped = true
                if mode != "regular" { lifetime.inputClosed {} }
                if mode == "active" || mode == "observedActive" { activity += 1 }
                if mode == "other" || mode == "observedOther" { focused = other }
                if mode == "menu" { windows.insert(3) }
                var calls = 0
                let returned = try await RequestDiagnostics.$lifetime.withValue(lifetime) {
                    try await scope.finish { original, owns, invoked in
                        if mode == "lateActivity" || mode == "observedLateActivity" { activity += 1 }
                        if mode == "lateMenu" || mode == "observedLateMenu" { windows.insert(3) }
                        guard owns() else { return .cannotComplete }
                        XCTAssertTrue(original.matches(previous))
                        invoked()
                        calls += 1
                        focused = previous
                        return .success
                    }
                }
                XCTAssertEqual(calls, expected ? 1 : 0, mode)
                XCTAssertEqual(returned, expected, mode)
                receipt.recordFailure(CancellationError())
                XCTAssertEqual(receipt.dispatch, completed ? "dispatched" : "partial", mode)
                XCTAssertNil(receipt.retryReason)
            }
        }
    }

    func testAUserKeystrokeWhileBorrowingAWindowCannotBecomeANewPasteReceiver() throws {
        let app = NativeProcessIdentity(pid: 100, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let previous = NativeForegroundWindow(element: AXUIElementCreateApplication(101), id: 1)
        let selected = NativeForegroundWindow(element: AXUIElementCreateApplication(102), id: 2)
        var focused = previous
        var activity: UInt32 = 0
        let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: app.pid, activity: [activity]) },
            process: { $0 == app.pid ? app : nil }, window: { _ in focused }, watchActivation: false)
        defer { owner.stop() }
        try NativeForegroundResponsibility.$current.withValue(owner) {
            let scope = NativeForegroundRestorationScope(target: app, onPreparation: { _ in XCTFail() },
                onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .notDispatched }, presentation: { .absent })
            try scope.claimLocalWindowSelection(previous: previous, selected: selected)
            focused = selected
            activity += 1
            let paste = try NativeIntent(["kind": "paste", "parameters": ["text": "payload"]], mode: "write")
            let op = NativeOperation(timeoutMs: 1500, writable: true, intent: paste, target: [:], release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            XCTAssertThrowsError(try scope.validateLocalWindowSelection(requireSelected: true)) { error in
                BuildNativeFailureReceiptPass.run(
                    error, kind: "clipboard_paste", foreground: false, id: "paste", op: op, receipt: receipt)
            }
            XCTAssertEqual(receipt.errorCode, .inputUnavailable)
            XCTAssertNil(receipt.retryReason)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
        }
    }

    func testLocalWindowSelectionSupportsKeysAndLiteralInsertion() {
        XCTAssertTrue(NativeKeyboardWindowHandoff.supportsInput(.key))
        XCTAssertTrue(NativeKeyboardWindowHandoff.supportsInput(.insert))
        XCTAssertFalse(NativeKeyboardWindowHandoff.supportsInput(.focus))
        XCTAssertFalse(NativeKeyboardWindowHandoff.supportsInput(.paste))
        XCTAssertFalse(NativeKeyboardWindowHandoff.supportsInput(.replace))
    }

    func testDelayedActivationAfterNestedBackgroundPreparationIsObservedBeforeInput() {
        let identities = [101, 202].map { NativeProcessIdentity(
            pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        let user = identities[0], host = identities[1]
        var front = user.pid
        let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front, activity: [0]) },
            process: { pid in identities.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
        defer { owner.stop() }
        NativeForegroundResponsibility.$current.withValue(owner) {
            let input = NativeForegroundRestorationScope(target: host, onPreparation: { _ in },
                onCleanupUnknown: {}, afterInput: true, inputState: { .notDispatched }, presentation: { .absent },
                visibleWindows: { _, _ in [] })
            let preparation = NativeForegroundRestorationScope(target: host, onPreparation: { _ in },
                onCleanupUnknown: {}, afterInput: false, inputState: { .notDispatched }, presentation: { .absent })
            preparation.record(.init(kind: .focusNotification, phase: .willSend, detail: "local activity", window: nil))
            XCTAssertFalse(owner.hasForegroundObligation)
            front = host.pid
            input.willDispatchInput()
            XCTAssertTrue(owner.hasForegroundObligation)
            XCTAssertEqual(owner.original, user)
        }
    }

    func testUnpreparedDirectedClickKeepsTheOriginalUserThroughObservation() async throws {
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
        for userPressedKey in [false, true] {
            var front = user, keys: UInt32 = 0
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front.pid, activity: [keys]) },
                process: { $0 == user.pid ? user : target }, window: { _ in nil }, watchActivation: false)
            defer { owner.stop() }
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: target, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .completed },
                    presentation: { .absent }, visibleWindows: { _, _ in [] })
                scope.willDispatchInput(directed: .click())
                owner.recordRequestedInput()
                let immediate = try await scope.finish()
                XCTAssertFalse(immediate)
                XCTAssertEqual(owner.original, user)
                XCTAssertTrue(scope.canFinishAfterObservation)
                // The target raises itself after the dispatch receipt, during the caller's read.
                front = target
                if userPressedKey { keys += 1 }
                let current = owner.state(target: target)
                XCTAssertTrue(owner.hasForegroundObligation)
                XCTAssertEqual(current.externalActivation, userPressedKey)
                XCTAssertEqual(NativeForegroundRestorationScope.ownsForeground(
                    current, targetPID: target.pid, initialActivity: [0]), !userPressedKey)
            }
        }
    }

    func testForegroundTakenAfterExecuteIsHandledBeforeTheReadAndReportedOnce() async throws {
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        for scenario in ["takeover", "return", "unknownCleanup"] {
            let interrupted = scenario == "takeover"
            var front = user, keys: UInt32 = 0, inspections = 0, releases = 0
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front.pid, activity: [keys]) },
                process: { $0 == user.pid ? user : target }, window: { _ in nil }, watchActivation: false)
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: [:],
                                     foregroundResponsibility: owner, release: { releases += 1 }, cancelActive: {})
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: target, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .completed },
                    presentation: {
                        inspections += 1
                        if scenario == "unknownCleanup" { op.recordUnconfirmedCleanup() }
                        front = user // Simulate spontaneous return during the final presentation check.
                        return .absent
                    }, visibleWindows: { _, _ in [] })
                scope.willDispatchInput(directed: .click())
                op.clickForegroundScope = scope
                op.recordInputDispatch()
                try await scope.finish()
                front = target
                if interrupted { keys += 1 }
                let params: [String: Any] = ["operation": op.token, "afterObservation": true]
                for _ in 0..<2 {
                    let pending = try await NativeResourceScope.finish(params, operation: { _ in op }, onEffect: { XCTFail() })
                    if scenario == "unknownCleanup" {
                        XCTAssertEqual(pending["cleanup"] as? String, "unknown")
                        XCTAssertNil(pending["foregroundPending"])
                        XCTAssertEqual(op.state, .closed)
                        return
                    }
                    XCTAssertEqual(pending["foregroundPending"] as? Bool, true)
                    XCTAssertEqual(inspections, interrupted ? 0 : 1)
                    XCTAssertEqual(releases, 0)
                }
                let result = try await op.finishForegroundReturn(onEffect: { XCTFail() })
                XCTAssertEqual(result["cleanup"] as? String, "complete")
                XCTAssertEqual(inspections, interrupted ? 0 : 1)
                XCTAssertEqual(releases, 1)
            }
        }
    }

    func testSwitchDuringPostwriteReadBelongsOnlyToTheCompletedClick() async throws {
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        for scenario in ["late", "takeover", "cancel", "join"] {
            var front = user, keys: UInt32 = 0, inspections = 0, releases = 0
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front.pid, activity: [keys]) },
                process: { $0 == user.pid ? user : target }, window: { _ in nil }, watchActivation: false)
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: [:],
                                     foregroundResponsibility: owner, release: { releases += 1 }, cancelActive: { XCTFail() })
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: target, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .completed },
                    presentation: {
                        inspections += 1
                        front = user
                        return .absent
                    }, visibleWindows: { _, _ in [] })
                scope.willDispatchInput(directed: .click())
                op.clickForegroundScope = scope
                op.recordInputDispatch()
                try await scope.finish()
                let params: [String: Any] = ["operation": op.token, "afterObservation": true]
                _ = try await NativeResourceScope.finish(params, operation: { _ in op }, onEffect: { XCTFail() })
                XCTAssertEqual(inspections, 0)
                front = target
                owner.recordActivation(target)
                owner.recordActivation(target)
                if scenario == "cancel" { op.stop("cancelled") }
                if scenario == "takeover" { keys += 1 }
                if scenario != "join" {
                    for _ in 0..<24 where inspections == 0 { await Task.yield() }
                    XCTAssertEqual(inspections, scenario == "late" ? 1 : 0, scenario)
                }
                if scenario != "cancel" {
                    XCTAssertEqual(releases, 0)
                    let result = try await op.finishForegroundReturn(onEffect: { XCTFail() })
                    XCTAssertEqual(result["cleanup"] as? String, "complete")
                    XCTAssertEqual(inspections, scenario == "takeover" ? 0 : 1)
                }
                XCTAssertEqual(releases, 1)
                XCTAssertEqual(op.state, .closed)
            }
        }
    }

    func testObservedClickExcludesOtherWritersAndReleasesOnlyItsOwnLease() async throws {
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        for cancelled in [true, false] {
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: user.pid, activity: [0]) },
                process: { $0 == user.pid ? user : target }, window: { _ in nil }, watchActivation: false)
            let execution = NativeExecution(state: NativeDesktopState(), session: "owned", cancelActive: {},
                                           cancelForSharingStop: {})
            var releases = 0
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
                                     foregroundResponsibility: owner, release: { releases += 1 }, cancelActive: {})
            execution.current = op
            execution.retained[op.token] = op
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: target, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .completed },
                    presentation: { .absent }, visibleWindows: { _, _ in [] })
                scope.willDispatchInput(directed: .click())
                op.clickForegroundScope = scope
                op.recordInputDispatch()
                let pending = try await NativeResourceScope.finish(["operation": op.token, "afterObservation": true],
                    operation: execution.operation, onEffect: { XCTFail() })
                XCTAssertEqual(pending["foregroundPending"] as? Bool, true)
                XCTAssertFalse(execution.resourceAccess.blocksNewOperation("read"))
                XCTAssertTrue(execution.resourceAccess.blocksNewOperation("write"))
                XCTAssertThrowsError(try op.check(write: true))
                XCTAssertEqual(releases, 0)
                if cancelled { execution.cancel() } else {
                    let result = try await op.finishForegroundReturn(onEffect: { XCTFail() })
                    XCTAssertEqual(result["cleanup"] as? String, "complete")
                    XCTAssertEqual((result["impact"] as? [String: Any])?["foregroundRestoration"] as? String, "notNeeded")
                }
                XCTAssertEqual(releases, 1)
                XCTAssertEqual(op.state, .closed)
                XCTAssertFalse(execution.hasUnfinishedOperation)
                do {
                    _ = try await op.finishForegroundReturn(onEffect: { XCTFail() })
                    XCTFail("a released return cannot act again")
                } catch { XCTAssertEqual((error as? DriverError)?.code, .staleTarget) }
            }
        }
    }

    func testOnlyAnOwnedColdExcursionIsReturnedBeforeBackgroundInput() async throws {
        let identities = [101, 202, 303].map { NativeProcessIdentity(
            pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        let user = identities[0], target = identities[1], other = identities[2]
        let phases: [(Bool, CGWindowID?)] = [(false, nil), (false, 91), (true, nil), (true, 91)]
        for (afterInput, window) in phases {
            for (next, keys, shouldReturn) in [(target, 0, true), (target, 1, false), (other, 0, false)] {
                var samples = 0
                let owner = NativeForegroundResponsibility(snapshot: {
                    samples += 1
                    return .init(foregroundPID: samples <= 2 ? user.pid : next.pid,
                                 activity: [samples <= 2 ? 0 : UInt32(keys)])
                }, process: { pid in identities.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
                defer { owner.stop() }
                try await NativeForegroundResponsibility.$current.withValue(owner) {
                    let input = NativeForegroundRestorationScope(target: target, onPreparation: { _ in },
                        onCleanupUnknown: {}, afterInput: afterInput, inputState: { .notDispatched }, presentation: { .absent })
                    input.record(.init(kind: .focusNotification, phase: .willSend, detail: "local activity", window: window))
                    let needsReturn = try await input.localPostNeedsReturnBeforeInput()
                    XCTAssertEqual(needsReturn, shouldReturn)
                    XCTAssertEqual(owner.original, user)
                }
            }
        }
    }

    func testColdPostRetainsPreInputWindowsIfForegroundChangesAfterBusinessDown() {
        let identities = [101, 202].map { NativeProcessIdentity(
            pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        let user = identities[0], target = identities[1]
        var front = user.pid, samples = [pid_t]()
        let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front, activity: [0]) },
            process: { pid in identities.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
        defer { owner.stop() }
        NativeForegroundResponsibility.$current.withValue(owner) {
            let input = NativeForegroundRestorationScope(target: target, onPreparation: { _ in },
                onCleanupUnknown: {}, afterInput: true, inputState: { .completed }, presentation: { .absent },
                visibleWindows: { _, _ in samples.append(front); return [203] })
            input.record(.init(kind: .focusNotification, phase: .willSend, detail: "local activity", window: nil))
            input.willDispatchInput()
            XCTAssertFalse(owner.hasForegroundObligation)
            front = target.pid
            owner.observeForeground(front)
            XCTAssertEqual(input.resultDecision(target.pid), .noTransientResult)
            XCTAssertEqual(samples, [user.pid, target.pid])
        }
    }

    func testUnknownResultAloneDoesNotKeepTheUsersForegroundAfterCompletedInput() async {
        for (result, shouldRestore) in [(NativeForegroundResult.Decision.unknownResult, true),
                                       (.transientResult, false), (.persistentResult, true)] {
            var restores = 0
            let restored = await NativeForegroundRestorationScope.finishPhase(
                input: .completed, activity: .settled, inspect: { result },
                restore: { restores += 1; return true }, retain: { _ in })
            XCTAssertEqual(restored, shouldRestore)
            XCTAssertEqual(restores, shouldRestore ? 1 : 0)
        }
    }

    func testCompletedOptionalActivityAloneAllowsLateLocalTransportRefusal() throws {
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "A"]], mode: "write")
        let local = NativePreparationEffect(kind: .focusNotification, phase: .returned, detail: "posted", window: nil)
        for (returned, other) in [(true, false), (false, false), (true, true)] {
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
                                     release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordPreparation("local activity")
            if returned { receipt.recordOptionalActivity(local) }
            if other { receipt.recordPreparation("window preparation") }
            BuildNativeFailureReceiptPass.run(DriverError("transport refused", code: .permissionRequired),
                kind: "key_sequence", foreground: false, id: "key", op: op, receipt: receipt)
            XCTAssertEqual(receipt.retryReason, returned && !other ? "routeUnavailable" : nil)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertFalse(receipt.preparation.isEmpty)
        }
    }

    func testPreparedServiceClickHasPresentationEvidenceIfHostActivatesOnMouseDown() {
        let process = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let service: pid_t = 202
        let user = NativeProcessIdentity(pid: 303, parent: 1, seconds: 2, microseconds: 0, executable: "/original")
        for (prepared, presentation, expected) in [
            (true, NativeForegroundResult.Presentation.absent, NativeForegroundResult.Decision.noTransientResult),
            (true, .present, .transientResult), (true, .unknown, .unknownResult),
            (false, .absent, .unknownResult)
        ] {
            var foreground = user.pid, samples = [pid_t]()
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: foreground, activity: [0]) },
                process: { $0 == user.pid ? user : process }, window: { _ in nil }, watchActivation: false)
            defer { owner.stop() }
            NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: process, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .completed },
                    presentation: { presentation }, visibleWindows: { host, recipient in
                        XCTAssertEqual(host, process.pid)
                        XCTAssertEqual(recipient, service)
                        samples.append(foreground)
                        return [11, 22]
                    })
                owner.recordPotentialForegroundEffect(target: process)
                scope.willDispatchInput(preparedServicePID: prepared ? service : nil)
                XCTAssertFalse(owner.hasForegroundObligation)
                foreground = process.pid
                owner.observeForeground(foreground)
                XCTAssertEqual(scope.resultDecision(process.pid), expected)
                let expectedSamples = prepared ? (presentation == .absent ? [user.pid, process.pid] : [user.pid]) : []
                XCTAssertEqual(samples, expectedSamples)
            }
        }
    }

    func testUserTakeoverAfterObservedReturnDoesNotLeaveAnActivationPending() async throws {
        let identities = [101, 202, 303].map { NativeProcessIdentity(
            pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        let user = identities[0], host = identities[1], other = identities[2]
        for observation in ["notification", "sample", "previousOnly", "pending"] {
            var front = user.pid, pending = false, activations = 0
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front, activity: [0]) },
                process: { pid in identities.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
            defer { owner.stop() }
            owner.recordPotentialForegroundEffect(target: host)
            if observation == "previousOnly" { owner.recordActivation(user) }
            front = host.pid
            let outcome = await NativeForegroundRestorationScope.restore(
                originalPID: user.pid, targetPID: host.pid, touched: true, initialActivity: [0],
                sample: { owner.state(target: host) }, check: {}, activate: {
                    activations += 1
                    if observation == "notification" { owner.recordActivation(user) }
                    if observation == "sample" { front = user.pid; _ = owner.state(target: host) }
                    front = other.pid
                    owner.recordActivation(other)
                    return true
                }, wait: { XCTFail("the new foreground belongs to the user") }, onUnsettled: { pending = true })
            XCTAssertEqual(activations, 1)
            XCTAssertEqual(outcome, .ownershipLost)
            XCTAssertEqual(front, other.pid)
            if observation == "notification" || observation == "sample" {
                XCTAssertNoThrow(try NativeForegroundRestorationScope.requireSettledActivation(pending), observation)
            } else { XCTAssertTrue(pending, observation) }
        }
    }

    func testUnconfirmedLocalReturnDoesNotBlockInputOrReissueForTheSameExcursion() async throws {
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let host = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/host")
        var front = user, activations = 0, inputs = 0
        let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front.pid, activity: [0]) },
            process: { $0 == user.pid ? user : host }, window: { _ in nil }, watchActivation: false)
        try await NativeForegroundResponsibility.$current.withValue(owner) {
            @MainActor func phase(after: Bool) -> NativeForegroundRestorationScope {
                NativeForegroundRestorationScope(target: host, onPreparation: { _ in }, onCleanupUnknown: { XCTFail() },
                    afterInput: after, inputState: { after ? .completed : .notDispatched }, presentation: { .absent })
            }
            let prepare = phase(after: false)
            prepare.record(.init(kind: .focusNotification, phase: .willSend, detail: "local activation", window: nil))
            front = host
            // If there is only room for business input, the enclosing phase
            // can still handle the excursion after the actual dispatch.
            let short = ProcessInfo.processInfo.systemUptime + 0.1
            let early = try await RequestDiagnostics.$deadline.withValue(short) {
                try await prepare.settleReturn(user, host, activate: { XCTFail("spent the input reserve"); return false },
                                              wait: { XCTFail("no pending request") })
            }
            XCTAssertFalse(early)
            // A temporary original foreground can remain alive but cease
            // accepting activation. Even an accepted request may never settle.
            let settled = try await prepare.settleReturn(user, host, activate: { activations += 1; return true }, wait: {})
            XCTAssertFalse(settled)
            let dispatch = phase(after: true)
            dispatch.willDispatchInput(directed: .write)
            owner.recordRequestedInput()
            inputs += 1
            let repeated = try await dispatch.settleReturn(user, host, activate: { activations += 1; return true }, wait: {})
            XCTAssertFalse(repeated)
            XCTAssertEqual(inputs, 1)
            XCTAssertEqual(activations, 1)
            // Seeing the user app actually return distinguishes a later,
            // independent application switch from a retry.
            front = user
            _ = owner.state(target: host)
            front = host
            let next = try await phase(after: true).settleReturn(user, host, activate: {
                activations += 1
                front = user
                return true
            }, wait: {})
            XCTAssertTrue(next)
            XCTAssertEqual(activations, 2)
        }
    }

    func testUserSwitchBetweenLocalPreparationAndBusinessDownRelinquishesAutomaticHandback() {
        let identities = [101, 202, 303].map { NativeProcessIdentity(
            pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        let user = identities[0], other = identities[1], host = identities[2]
        for viaNotification in [true, false] {
            var front = user.pid
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front, activity: [0]) },
                process: { pid in identities.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
            owner.recordPotentialForegroundEffect(target: host)
            front = other.pid
            if viaNotification { owner.recordActivation(other) } else { owner.observeForeground(front) }
            XCTAssertFalse(owner.hasForegroundObligation)
            front = host.pid
            owner.observeForeground(front)
            XCTAssertTrue(owner.hasForegroundObligation)
            XCTAssertTrue(owner.state(target: host).externalActivation)
            owner.stop()
        }
    }

    func testOnlyBusyOriginalServiceRoleGetsOneOptionalReadAfterTheClick() {
        for (first, retries) in [(AXRead<CFTypeRef>.unavailable(.cannotComplete), 1), (.unsupported, 0),
                                 (.unavailable(.noValue), 0), (.invalid, 0), (.value(kAXRowRole as CFString), 0)] {
            var calls = 0
            let role = NativeForegroundResult.serviceRole(initial: first) {
                calls += 1
                return .value(kAXRowRole as CFString)
            }
            XCTAssertEqual(calls, retries)
            if retries == 1 { XCTAssertEqual(role.value as? String, kAXRowRole) }
        }
        var calls = 0
        let stillBusy = NativeForegroundResult.serviceRole(initial: .unavailable(.cannotComplete)) {
            calls += 1
            return nil
        }
        XCTAssertEqual(calls, 1)
        guard case .unavailable(.cannotComplete) = stillBusy else { return XCTFail("Lost the original AX failure") }
    }

    private func inspect(
        _ op: NativeOperation, previous: [NativePrimitiveContract] = [], node: String = "receiver",
        supported: Bool = true, readiness: NativeReadiness
    ) throws -> NativePrimitiveContract {
        let query = NativeInputQueryScope(
            binding: .init(wire: [:], blocked: [], node: node),
            selection: NativeSelectionBasis(access: NativeApplicationAccess()), scope: "window")
        let declarations = NativePrimitiveDeclarations(
            previous: previous, op: op, query: query, within: ["original"], actuator: nil, receiver: nil, basis: [])
        declarations.declare(.keyboard(.key), supported: supported, enabled: true) { _ in readiness }
        return try XCTUnwrap(declarations.current.first)
    }

    func testReinspectionKeepsOnlyLocalPreparationOnTheOriginalReceiver() throws {
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "A"]], mode: "write")
        let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: [:],
                                 release: {}, cancelActive: {})
        let pending = NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
        let initial = try inspect(op, readiness: pending)
        try ConfirmNativePreparationPass.run(op, id: initial.id)
        let same = try inspect(op, previous: [initial], readiness: pending)
        let replacement = try inspect(op, previous: [initial], node: "replacement", readiness: pending)
        XCTAssertEqual(same.id, initial.id)
        XCTAssertEqual(same.preparationOptions, [.background])
        XCTAssertTrue(op.preparationConfirmed(same.id))
        XCTAssertFalse(op.preparationConfirmed(replacement.id))
    }

    func testReturnedWindowActivationWithoutTitlePressCanExhaustOnlyBackgroundPreparation() throws {
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "super+a"]], mode: "write")
        let failure = NativePreparationUnavailable(
            description: "the original window's local activation is unconfirmed",
            windowActivationNotificationOnly: true)
        for (cleanupComplete, notificationOnly) in [(true, true), (false, true), (true, false)] {
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: [:],
                                     release: {}, cancelActive: {})
            let pending = NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
            let original = try inspect(op, readiness: pending)
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordNonRepeatablePreparation("process-local application activation notification")
            if !cleanupComplete {
                receipt.recordCleanupUnknown()
                op.recordUnconfirmedCleanup()
            }
            if !notificationOnly {
                receipt.recordNonRepeatablePreparation("window-directed passive title press")
            }
            BuildNativeFailureReceiptPass.run(
                notificationOnly ? failure : NativePreparationUnavailable(description: "the passive title changed"),
                kind: "prepare_receiver", foreground: false, id: original.id, op: op, receipt: receipt)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertEqual(receipt.errorCode, .inputUnavailable)
            XCTAssertEqual(receipt.preparation.first, "process-local application activation notification")
            XCTAssertTrue(receipt.nonRepeatablePreparation)
            if cleanupComplete && notificationOnly {
                XCTAssertEqual(receipt.retryReason, "preparationUnavailable")
            } else {
                XCTAssertNil(receipt.retryReason)
            }
        }
    }

    func testUnavailableDocumentLoanLeavesAFreshChoiceBeforeAnyInput() async throws {
        for command in ["key", "paste"] {
            let params = command == "key" ? ["key": "super+s"] : ["text": "Parcel"]
            let intent = try NativeIntent(["kind": command, "parameters": params], mode: "write")
            let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                     release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: { XCTFail("No lease or input expected") })
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 10.28, check: {}, activity: { nil },
                    now: { 10 }, idle: { 4 }, wait: { _ in XCTFail("Observation cannot fit") })
                XCTFail("A new observer cannot prove earlier silence")
            } catch {
                BuildNativeFailureReceiptPass.run(
                    error, kind: command == "key" ? "key_sequence" : "clipboard_paste",
                    foreground: false, id: command, op: op, receipt: receipt)
            }
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertEqual(receipt.cleanup, "complete")
            XCTAssertEqual(receipt.retryReason, "preconditionChanged")
            XCTAssertFalse(op.inputStarted)
            XCTAssertFalse(op.clipboardInterrupted)
        }
    }
}
