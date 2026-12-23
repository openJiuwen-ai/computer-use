// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeActivityContinuityTests: XCTestCase {
    private typealias Context = NativeApplicationContextUnit
    private typealias Input = NativeForegroundRestorationScope.InputState

    func testActivationNotificationOnlyResolvesAContradictionDuringTheSamePost() {
        var observation = NativeLocalActivationObservation.idle
        observation.didActivate()
        XCTAssertEqual(observation.activity(false, afterPost: true, hasPost: true), false)
        observation = .awaitingNotification
        XCTAssertEqual(observation.activity(false, afterPost: true, hasPost: true), false)
        observation.didActivate()
        XCTAssertEqual(observation.activity(false, afterPost: false, hasPost: true), false)
        XCTAssertEqual(observation.activity(false, afterPost: true, hasPost: true), true)
        XCTAssertEqual(observation.activity(false, afterPost: false, hasPost: true), true)
        XCTAssertEqual(observation.activity(false, afterPost: false, hasPost: false), false)
        XCTAssertEqual(observation, .idle)
        observation = .notified
        XCTAssertEqual(observation.activity(true, afterPost: true, hasPost: true), true)
        XCTAssertEqual(observation.activity(false, afterPost: false, hasPost: true), false)
    }

    func testOptionalWindowPreparationCannotVetoAnIndependentClickOrHidePossibleEffects() {
        XCTAssertTrue(Context.optionalPreparationUnavailable(NativePreparationUnavailable(description: "title changed")))
        XCTAssertTrue(Context.optionalPreparationUnavailable(DriverError("no host", code: .staleTarget)))
        XCTAssertFalse(Context.optionalPreparationUnavailable(
            DriverError("unconfirmed handback", code: .inputUnavailable, effect: .possible)))
        XCTAssertFalse(Context.optionalPreparationUnavailable(DriverError("operation ended", code: .executionFailed)))
    }

    func testColdWriteWaitsForTheOnePostWithoutTurningAnUnansweredPostIntoARefusal() async throws {
        for window: CGWindowID? in [nil, 42] {
            for outcome in ["delayed", "unknown", "inactive", "takeover"] {
                var now = 0.0, posts = 0
                let result = try await Context.prepare(
                    pid: 202, requirement: .objectWrite, sample: {
                        .init(foregroundPID: 101, reportedActive: false)
                    }, sampleWindowActivity: { _ in
                        .init(foregroundPID: outcome == "takeover" ? 303 : 101,
                              reportedActive: outcome == "unknown" ? nil : outcome == "delayed" && now >= 0.24)
                    }, alreadyPosted: { _ in false }, addressedWindow: { window }, make: { _ in CGEvent(source: nil) },
                    post: { _, _ in posts += 1 }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                    uptime: { now }, wait: { now += $0 })
                XCTAssertEqual(posts, 1)
                XCTAssertEqual(result, outcome == "delayed" ? .activityObserved : .posted, outcome)
                if outcome == "unknown" || outcome == "takeover" { XCTAssertEqual(now, 0) }
                if outcome == "inactive" { XCTAssertEqual(now, 6, accuracy: 0.01) }
                else { XCTAssertLessThanOrEqual(now, 0.31) }
            }
        }
    }

    func testColdObservationReservesTheBusinessInputBudget() async throws {
        for requirement: Context.Requirement in [.optional, .objectWrite, .pointerActivity(42)] {
            var now = 0.0, posts = 0
            let start = ProcessInfo.processInfo.systemUptime + 1
            let result = try await RequestDiagnostics.$deadline.withValue(start + 0.176) {
                try await Context.prepare(
                    pid: 202, requirement: requirement, sample: {
                        .init(foregroundPID: 101, reportedActive: false)
                    }, sampleWindowActivity: { budget in
                        XCTAssertLessThanOrEqual(budget + now, 0.027)
                        return .init(foregroundPID: 101, reportedActive: false)
                    }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                    post: { _, _ in posts += 1 }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                    uptime: { start + now }, wait: { now += $0 })
            }
            XCTAssertEqual(result, .posted)
            XCTAssertEqual(posts, 1)
            XCTAssertLessThanOrEqual(now, 0.026)
        }
    }

    func testBusyStartupDoesNotConsumeTheOnlyOpportunityToObserveActivation() async throws {
        for busyUntil in [0.43, 5] {
            var now = 0.0, posts = 0, transitions = 0
            let result = try await Context.prepare(
                pid: 202, requirement: .objectWrite,
                sample: { .init(foregroundPID: 101, reportedActive: false) },
                sampleWindowActivity: { remaining in
                    let blocked = min(0.1, remaining, max(0, busyUntil - now))
                    now += blocked
                    return now >= busyUntil
                        ? .init(foregroundPID: 101, reportedActive: true)
                        : .init(foregroundPID: 101, activityPending: true)
                }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                post: { _, _ in posts += 1 }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                onColdActivation: { transitions += 1 }, uptime: { now }, wait: { now += $0 })
            XCTAssertEqual(posts, 1)
            XCTAssertEqual(result, busyUntil < 1 ? .activityObserved : .posted)
            XCTAssertEqual(transitions, busyUntil < 1 ? 1 : 0)
            XCTAssertLessThanOrEqual(now, 0.81)
        }
    }

    func testResponsiveApplicationCanDeferActivationBeyondTheFirstFewPolls() async throws {
        for requirement: Context.Requirement in [.objectWrite, .optional, .pointerActivity(42), .windowActivation(42)] {
            var now = 0.0, posts = 0, queries = 0
            let start = ProcessInfo.processInfo.systemUptime
            let result = try await RequestDiagnostics.$deadline.withValue(start + 30) {
                try await Context.prepare(
                    pid: 202, requirement: requirement,
                    sample: { .init(foregroundPID: 101, reportedActive: false) },
                    sampleWindowActivity: { _ in
                        queries += 1
                        return .init(foregroundPID: 101, reportedActive: now >= 0.86)
                    }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                    post: { _, _ in posts += 1 }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                    uptime: { start + now }, wait: { now += $0 })
            }
            XCTAssertEqual(result, .activityObserved)
            XCTAssertEqual(posts, 1)
            XCTAssertLessThanOrEqual(queries, 64)
            XCTAssertLessThan(now, 1.1)
        }
    }

    func testWindowPostOnlyExtendsSettlingForAnObservedColdTransition() async throws {
        for initial: Bool? in [true, nil, false] {
            var posts = 0, transitions = 0
            let result = try await Context.prepare(
                pid: 202, requirement: .windowActivation(42), sample: {
                    .init(foregroundPID: 101, reportedActive: initial)
                }, sampleWindowActivity: { _ in
                    .init(foregroundPID: 101, reportedActive: true)
                }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                post: { _, _ in posts += 1 }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                onColdActivation: { transitions += 1 }, wait: { _ in XCTFail("already active") })
            XCTAssertEqual(result, .activityObserved)
            XCTAssertEqual(posts, 1)
            XCTAssertEqual(transitions, initial == false ? 1 : 0)
        }
    }

    func testSlowActivationDoesNotDisqualifyAnOtherwiseReadyWindowOrPopup() async throws {
        for requirement: Context.Requirement in [.activeWhenKnownInactive, .pointerActivity(42), .windowActivation(42)] {
            var now = 0.0, posts = 0
            let result = try await Context.prepare(
                pid: 202, requirement: requirement, sample: {
                    .init(foregroundPID: 101, reportedActive: now >= 0.24)
                }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                post: { _, _ in posts += 1 }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                uptime: { now }, wait: { now += $0 })
            XCTAssertEqual(posts, 1)
            XCTAssertEqual(result, .activityObserved, "\(requirement)")
        }
    }

    func testFirstPointerPressAndKeylessStandardWindowHaveDifferentNeedsFromQt() {
        for (pointer, standard, focused, expected): (Bool, Bool, Bool?, Bool) in [
            (true, false, nil, true), (false, true, false, true),
            (false, true, nil, false), (false, true, true, false), (false, false, false, false)
        ] {
            var probes = 0
            for qt in [false, true] {
                let process = Context.needsProcessActivation(
                    immediatePointer: pointer, standardWindow: standard, locallyFocused: focused,
                    qt: { probes += 1; return qt })
                XCTAssertEqual(process, expected && !qt)
            }
            XCTAssertEqual(probes, expected ? 2 : 0)
        }
    }

    func testDialogButtonNeverBorrowsItsDuplicateParentDocument() throws {
        let child = AXUIElementCreateApplication(202)
        var facts = NativeElementControl.ActionFacts(
            role: kAXButtonRole, actions: [.init(name: kAXPressAction, description: nil)],
            enabled: true, applicationMenuContext: false, foreground: false)
        facts.dialogContext = Context(application: .current, commandWindow: 41, use: .dialog(child))
        facts.observeDocument(AXUIElementCreateApplication(101), application: .current) {
            XCTFail("The parent disclosure cannot own the modal action")
            return false
        }
        let resolved = try facts.resolvingDocument { XCTFail("unexpected parent selection"); return nil }
        XCTAssertNil(resolved.document)
        XCTAssertEqual(resolved.dialogContext?.commandWindow, 41)
        XCTAssertEqual(resolved.dialogContext?.use.allowsProcessPost, false)
        XCTAssertTrue(Context.Use.addressedPointer.allowsProcessPost)
        XCTAssertFalse(try resolved.documentPreparation(kAXPressAction).windowSelectionRequired)
    }

    func testOnlyOurActualReturnCanKeepActivityIncludingColdKeyboardPreparation() {
        let identities = [101, 202, 303].map {
            NativeProcessIdentity(pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        }
        let user = identities[0], target = identities[1], other = identities[2]
        func owner(_ input: Input, local: Bool = true) -> NativeForegroundResponsibility {
            let result = NativeForegroundResponsibility(
                snapshot: { .init(foregroundPID: user.pid, activity: [0]) },
                process: { pid in identities.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
            result.recordPotentialForegroundEffect(target: target)
            if local { result.recordLocalFocusPost(to: target) }
            if input != .notDispatched { result.recordRequestedInput() }
            return result
        }
        for input: Input in [.notDispatched, .completed, .uncertain, .releasedPasteModifier] {
            let scope = owner(input)
            scope.recordActivation(target)
            XCTAssertNil(scope.activityForReturn(for: other, input: input))
            XCTAssertEqual(scope.activityForReturn(for: target, input: input)?.borrower == target,
                           input == .notDispatched || input == .completed)
            scope.recordRestoration(.restored)
            XCTAssertNil(scope.activityForReturn(for: target, input: input))
        }
        let untouched = owner(.completed)
        XCTAssertNil(untouched.activityForReturn(for: target, input: .completed))
        let unrelated = owner(.notDispatched, local: false)
        unrelated.recordActivation(target)
        XCTAssertNil(unrelated.activityForReturn(for: target, input: .notDispatched))
        let interrupted = owner(.completed)
        interrupted.recordActivation(target)
        interrupted.recordActivation(other)
        XCTAssertNil(interrupted.activityForReturn(for: target, input: .completed))
        let menu = owner(.completed)
        menu.recordActivation(target)
        menu.retainPresentation { .absent }
        XCTAssertNil(menu.activityForReturn(for: target, input: .completed))
    }

    func testTitleAndReceiverChangesCanBorrowTheForegroundWithoutAColdNotification() async throws {
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
        for kind in [NativePreparationEffect.Kind.passiveTitle, .receiverFocus, .windowSelection, .viewport] {
            try await checkLocalPreparation(kind, user: user, target: target)
        }
    }

    private func checkLocalPreparation(
        _ kind: NativePreparationEffect.Kind, user: NativeProcessIdentity, target: NativeProcessIdentity
    ) async throws {
        var front = user.pid
        let owner = NativeForegroundResponsibility(
            snapshot: { .init(foregroundPID: front, activity: [0]) },
            process: { $0 == user.pid ? user : target }, window: { _ in nil }, watchActivation: false)
        try await NativeForegroundResponsibility.$current.withValue(owner) {
            let scope = NativeForegroundRestorationScope(
                target: target, onPreparation: { _ in }, onCleanupUnknown: {},
                afterInput: false, inputState: { .notDispatched }, presentation: { .absent })
            scope.record(.init(kind: kind, phase: .willSend, detail: "select document", window: 91))
            front = target.pid
            let beforeInput = try await scope.localPostNeedsReturnBeforeInput()
            XCTAssertEqual(beforeInput, kind != .viewport, "\(kind)")
            XCTAssertEqual(owner.activityForReturn(for: target, input: .notDispatched)?.borrower,
                           kind == .viewport ? nil : target, "\(kind)")
        }
    }

    func testOnlyAWithdrawnWindowWaitsForDelayedActivationWithinTheClick() async throws {
        for (visible, expected): (Set<CGWindowID>?, Bool) in [(nil, false), ([21], false), ([], true)] {
            var now = 0.23
            try await NativeMenuPresentationSettlement.afterWithdrawal(
                window: 21, released: 0, deadline: 2, visible: { visible },
                stillOriginal: { now < 0.44 }, check: {}, now: { now }, pause: { now += $0 })
            XCTAssertEqual(now >= 0.44, expected)
            XCTAssertLessThanOrEqual(now, 0.5)
        }
        for (start, deadline, owned) in [(0.6, 2.0, true), (0.2, 0.3, true), (0.2, 2.0, false)] {
            try await NativeMenuPresentationSettlement.afterWithdrawal(
                window: 21, released: 0, deadline: deadline, visible: { [] },
                stillOriginal: { owned }, check: {}, now: { start }, pause: { _ in throw CancellationError() })
        }
    }

    func testWarmWritesHaveAnOwnerAndOnlyCompletedDialogPressesSettleImmediately() async throws {
        typealias Scope = NativeForegroundRestorationScope
        let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
        let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
        for (input, progress, early, tail): (Scope.DirectedInput, Input, Bool, Bool) in [
            (.write, .completed, false, false), (.click(window: 55), .completed, false, true),
            (.dialogPress(55), .completed, true, true), (.dialogPress(55), .uncertain, false, false)
        ] {
            var front = user, keys: UInt32 = 0
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front.pid, activity: [keys]) },
                process: { $0 == user.pid ? user : target }, window: { _ in nil }, check: {
                    // A real key during the next turn must end our return right.
                    front = target
                    keys += 1
                }, watchActivation: false)
            defer { owner.stop() }
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = Scope(target: target, onPreparation: { _ in XCTFail() }, onCleanupUnknown: { XCTFail() },
                                  afterInput: true, inputState: { progress }, presentation: { .absent },
                                  visibleWindows: { _, _ in [55] })
                scope.willDispatchInput(directed: input)
                XCTAssertEqual(owner.original, user)
                XCTAssertNil(owner.localFocusPost)
                XCTAssertTrue(scope.shouldInspectBackgroundResult)
                owner.recordRequestedInput()
                let returned = try await scope.finish()
                XCTAssertFalse(returned)
                XCTAssertEqual(scope.canFinishAfterObservation, tail)
                XCTAssertEqual(front == target, early)
                XCTAssertEqual(owner.state(target: target).externalActivation, early)
            }
        }
    }
}
