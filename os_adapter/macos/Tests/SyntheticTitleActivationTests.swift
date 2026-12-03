// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor
final class SyntheticTitleActivationTests: XCTestCase {
    func testIndependentWriteUsesProcessEncodingAfterWindowOnlyActivity() async throws {
        for windowOnly in [false, true] {
            var posts = 0
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .objectWrite,
                sample: { .init(foregroundPID: 7, reportedActive: true, needsProcessPost: windowOnly) },
                alreadyPosted: { false }, make: { CGEvent(source: nil) }, post: { _ in posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
            XCTAssertEqual(posts, windowOnly ? 1 : 0)
            XCTAssertEqual(outcome, windowOnly ? .posted : .activityObserved)
        }
    }

    func testIndependentObjectWriteSkipsOptionalPostWhenUserStartsTypingDuringProbe() async throws {
        let outcome = try await NativeApplicationContextUnit.prepare(
            pid: 42, requirement: .objectWrite, sample: { .init(foregroundPID: 7, reportedActive: false) },
            alreadyPosted: { false }, allowObjectPost: { false }, make: { CGEvent(source: nil) },
            post: { _ in XCTFail("typing changed after the first desktop sample") }, check: {},
            onPreparation: { _ in XCTFail("no preparation was sent") },
            onNativePreparation: { _ in XCTFail("no effect was sent") }, wait: {})
        XCTAssertEqual(outcome, .skipped)
    }

    func testIndependentWriteRechecksKeyboardAndOriginalDesktopAfterOneGap() async throws {
        let wait = try XCTUnwrap(NativeApplicationContextUnit.keyboardGapWait(idle: 0.05, remaining: 1))
        XCTAssertEqual(wait, 0.1, accuracy: 0.0001)
        XCTAssertNil(NativeApplicationContextUnit.keyboardGapWait(idle: 0.2, remaining: 1))
        XCTAssertNil(NativeApplicationContextUnit.keyboardGapWait(idle: 0.05, remaining: 0.2))
        for quiet in [true, false] {
            var steps = [String]()
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .objectWrite, sample: { .init(foregroundPID: 7, reportedActive: false) },
                alreadyPosted: { false }, waitForKeyboardGap: { steps.append("gap") },
                allowObjectPost: { steps.append("check"); return quiet }, make: { CGEvent(source: nil) },
                post: { _ in steps.append("post") }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
            XCTAssertEqual(steps, quiet ? ["gap", "check", "post"] : ["gap", "check"])
            XCTAssertEqual(outcome, quiet ? .posted : .skipped)
        }
    }

    func testActiveWindowCommandCanPrepareItsDocumentDespiteMatchingWindowAndReceipt() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 91, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        for command in [true, false] {
            let request = NativeFocusRequest(
                target: target, window: window, element: nil, needsKeyWindow: true, check: {},
                onPreparation: { _ in }, onCleanupUnknown: {}, preparesWindowCommand: command)
            var visited = [String]()
            _ = try await NativeFocusPipeline.run(request, observeOutcome: false, stages: .init(
                begin: { _ in }, applicationContext: { _ in },
                sample: { _ in .init(foreground: false, reportedActive: true, focusedWindow: 91, prepared: true) },
                notify: { _ in XCTFail("Application already active") },
                selectWindow: { _ in XCTFail("Original window already selected") },
                settle: { _ in XCTFail("No application or window selection was posted") },
                confirm: { _ in visited.append("confirm") },
                restoreCommandResponder: { _ in visited.append("document") }))
            XCTAssertEqual(visited, command ? ["document", "confirm"] : ["confirm"])
        }
    }

    func testOnlyCoveredCompetingSiblingNeedsColdWindowOrdering() {
        let frame = CGRect(x: 0, y: 0, width: 500, height: 400)
        let original = NativeWindowOrder.Window(id: 80, pid: 7, frame: frame)
        let target = NativeWindowOrder.Window(id: 82, pid: 42, frame: frame.insetBy(dx: 100, dy: 100))
        let peer = NativeWindowOrder.Window(id: 81, pid: 42, frame: frame.insetBy(dx: 25, dy: 25))
        let exposed = NativeWindowOrder.Window(id: 81, pid: 42, frame: frame.offsetBy(dx: 200, dy: 100))
        func sibling(_ order: [NativeWindowOrder.Window]?) -> CGWindowID? {
            PrepareFocusApplicationContextPass.precedingSibling(order, pid: 42, target: 82, foreground: 7)
        }
        XCTAssertEqual(sibling([original, peer, target]), peer.id)
        XCTAssertNil(sibling([original, target]))
        XCTAssertNil(sibling([original, target, peer]))
        XCTAssertNil(sibling([peer, original, target]))
        XCTAssertNil(sibling([original, exposed, target]))
        XCTAssertNil(sibling([original, peer]))
        XCTAssertNil(sibling(nil))
    }

    func testUnknownOrActiveApplicationDoesNotReorderACommandWindow() async throws {
        for active: Bool? in [nil, true] {
            var posts = 0
            _ = try await NativeApplicationContextUnit.prepare(
                pid: 42, sample: { .init(foregroundPID: 7, reportedActive: active) },
                alreadyPosted: { false }, beforeInactivePost: { _ in XCTFail("no cold application evidence"); return false },
                make: { CGEvent(source: nil) }, post: { _ in posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
            XCTAssertEqual(posts, active == true ? 0 : 1)
        }
    }

    func testColdOptionalActivityOrdersOriginalWindowBeforeProcessChoosesItsKeyWindow() async throws {
        var states: [String] = []
        _ = try await NativeApplicationContextUnit.prepare(
            pid: 42, sample: { .init(foregroundPID: 7, reportedActive: false) },
            alreadyPosted: { false }, beforeInactivePost: { front in
                XCTAssertEqual(front, 7)
                states.append("target ordered")
                return true
            }, make: { CGEvent(source: nil) }, post: { _ in states.append("activity sent") },
            check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
        XCTAssertEqual(states, ["target ordered", "activity sent"])
    }

    func testWindowOrderingCanEstablishActivityWithoutAnotherNotification() async throws {
        var active = false
        let outcome = try await NativeApplicationContextUnit.prepare(
            pid: 42, sample: { .init(foregroundPID: 7, reportedActive: active) },
            alreadyPosted: { false }, beforeInactivePost: { _ in active = true; return true },
            make: { CGEvent(source: nil) }, post: { _ in XCTFail("activity already established") },
            check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
        XCTAssertEqual(outcome, .activityObserved)
    }

    func testAnAddressedRowOnlyPreparesAnObservedInactiveBackgroundApplication() async throws {
        let cases: [(pid_t?, Bool?, NativeApplicationContextUnit.Outcome)] = [
            (7, nil, .skipped), (7, true, .activityObserved), (42, false, .skipped), (nil, false, .skipped)
        ]
        for (front, active, expected) in cases {
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .pointerActivity(91), sample: { .init(foregroundPID: front, reportedActive: active) },
                alreadyPosted: { false }, make: { XCTFail("no cold background row"); return nil },
                post: { _ in XCTFail("unsolicited activity") }, check: {}, onPreparation: { _ in },
                onNativePreparation: { _ in }, wait: {})
            XCTAssertEqual(outcome, expected)
        }
    }

    func testWindowActivationObservesDelayedActivityAfterTemporaryNoValue() async throws {
        var elapsedMs = 0
        var posts = 0
        let outcome = try await NativeApplicationContextUnit.prepare(
            pid: 42, requirement: .windowActivation(91), sample: {
                .init(foregroundPID: 7, reportedActive: false)
            }, sampleWindowActivity: { _ in
                if elapsedMs < 15 { return .init(foregroundPID: 7, reportedActive: nil, activityPending: true) }
                return .init(foregroundPID: 7, reportedActive: elapsedMs >= 100)
            },
            alreadyPosted: { false }, make: { CGEvent(source: nil) }, post: { _ in posts += 1 },
            check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
            uptime: { Double(elapsedMs) / 1_000 }, wait: { elapsedMs += 5 })
        XCTAssertEqual(outcome, .activityObserved)
        XCTAssertEqual(elapsedMs, 100)
        XCTAssertEqual(posts, 1)
    }

    func testWindowActivationCapsItsPollsAtRemainingRequestDeadline() async throws {
        var elapsedMs = 0
        var remaining = [TimeInterval]()
        let outcome = try await RequestDiagnostics.$deadline.withValue(0.031) {
            try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .windowActivation(91), sample: {
                    .init(foregroundPID: 7, reportedActive: false)
                }, sampleWindowActivity: { budget in
                    remaining.append(budget)
                    return .init(foregroundPID: 7, reportedActive: false)
                }, alreadyPosted: { false }, make: { CGEvent(source: nil) }, post: { _ in },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                uptime: { Double(elapsedMs) / 1_000 }, wait: { elapsedMs += 5 })
        }
        XCTAssertEqual(outcome, .posted)
        XCTAssertEqual(elapsedMs, 30)
        XCTAssertEqual(try XCTUnwrap(remaining.first), 0.031, accuracy: 0.000_1)
        XCTAssertEqual(try XCTUnwrap(remaining.last), 0.001, accuracy: 0.000_1)
    }

    func testProcessOrderCapturePrecedesActualActivationAndNeverRaisesDuringPreparation() async throws {
        for alreadyActive in [false, true] {
            var order = [106, 6819]
            var posts = 0, captures = 0
            _ = try await NativeApplicationContextUnit.prepare(
                pid: 32051, sample: { .init(foregroundPID: 709, reportedActive: alreadyActive || posts > 0) },
                alreadyPosted: { false }, make: { CGEvent(source: nil) },
                post: { _ in posts += 1; order = [6819, 106] }, captureOrder: {
                    captures += 1
                    XCTAssertEqual(order, [106, 6819])
                    return { XCTAssertEqual(posts, 1) }
                }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
            XCTAssertEqual(order, alreadyActive ? [106, 6819] : [6819, 106])
            XCTAssertEqual(posts, alreadyActive ? 0 : 1)
            XCTAssertEqual(captures, posts)
        }
    }

    func testColdOwnedWindowOrderIsCapturedBeforeAXRaiseCanSatisfyActivity() async throws {
        var order = [10, 20, 21]
        var original: [Int]?
        var armed = 0
        let outcome = try await NativeApplicationContextUnit.prepare(
            pid: 30, sample: { .init(foregroundPID: 40, reportedActive: order.first == 21) },
            alreadyPosted: { false }, beforeInactivePost: { _ in order = [21, 10, 20]; return true },
            make: { CGEvent(source: nil) }, post: { _ in XCTFail("window ordering already established local activity") },
            captureOrder: {
                original = order
                return { armed += 1 }
            }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
        XCTAssertEqual(outcome, .activityObserved)
        XCTAssertEqual(original, [10, 20, 21])
        XCTAssertEqual(armed, 1)
    }

    func testResumeOriginalWindowTitleAfterItsActivationArrivesBetweenCalls() async throws {
        let coordinator = SyntheticFocusCoordinator()
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        coordinator.awaitTitleActivation(process: process, window: 91)
        for (window, expectedPosts) in [(CGWindowID(91), 0), (CGWindowID(92), 1)] {
            var posts = 0
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: process.pid, requirement: .windowActivation(window),
                sample: { .init(foregroundPID: 7, reportedActive: true) },
                alreadyPosted: {
                    coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: window)
                }, make: { CGEvent(source: nil) }, post: { _ in posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: {})
            XCTAssertEqual(outcome, .activityObserved)
            XCTAssertEqual(posts, expectedPosts)
        }
    }

    func testActivationNotificationEncodesWindowAndModifiersOnlyForAddressedForm() throws {
        let window: CGWindowID = 9008
        let addressed = try XCTUnwrap(SyntheticFocusEvents.applicationActivation(window: window))
        let windowless = try XCTUnwrap(SyntheticFocusEvents.applicationActivation())

        for (event, expectedWindow, flags) in [
            (addressed, Int(window), NSEvent.ModifierFlags([.control, .option])),
            (windowless, 0, NSEvent.ModifierFlags()),
        ] {
            let notification = try XCTUnwrap(NSEvent(cgEvent: event))
            XCTAssertEqual(notification.type, .appKitDefined)
            XCTAssertEqual(notification.subtype, .applicationActivated)
            XCTAssertEqual(notification.windowNumber, expectedWindow)
            XCTAssertEqual(notification.modifierFlags, flags)
        }
    }

    func testPendingTitleActivationBelongsToProcessIncarnationAndEndsWhenWindowIsPrepared() throws {
        _ = NSApplication.shared
        let target = BackgroundTarget(.current)
        let process = try XCTUnwrap(target.capturedProcessIdentity)
        let otherIncarnation = NativeProcessIdentity(
            pid: process.pid, parent: process.parent, seconds: process.seconds,
            microseconds: process.microseconds ^ 1, executable: process.executable)
        let window = WindowGeometry.WindowMapping(
            id: 9008, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0)
        let coordinator = SyntheticFocusCoordinator()

        coordinator.awaitTitleActivation(process: otherIncarnation, window: window.id)
        XCTAssertFalse(coordinator.isAwaitingTitleActivation(target, window: window.id))

        coordinator.awaitTitleActivation(process: process, window: window.id)
        XCTAssertTrue(coordinator.isAwaitingTitleActivation(target, window: window.id))
        XCTAssertFalse(coordinator.isCurrent(target, window: window, needsKeyWindow: true))

        try coordinator.remember(target, window: window, needsKeyWindow: true)
        XCTAssertTrue(coordinator.isCurrent(target, window: window, needsKeyWindow: true))
        XCTAssertFalse(coordinator.isAwaitingTitleActivation(target, window: window.id))

        coordinator.awaitTitleActivation(process: otherIncarnation, window: window.id)
        XCTAssertTrue(coordinator.isCurrent(target, window: window, needsKeyWindow: true),
                      "a late receipt for the previous incarnation must preserve the live window preparation")
    }

    func testPreparationCannotBeRecordedForAnotherLiveProcessWindow() throws {
        _ = NSApplication.shared
        let target = BackgroundTarget(.current)
        let process = try XCTUnwrap(target.capturedProcessIdentity)
        let other = Process()
        other.executableURL = URL(fileURLWithPath: "/bin/cat")
        let input = Pipe()
        other.standardInput = input
        try other.run()
        defer {
            try? input.fileHandleForWriting.close()
            other.waitUntilExit()
        }
        let foreignProcess = try XCTUnwrap(NativeProcessIdentity.read(other.processIdentifier))
        let coordinator = SyntheticFocusCoordinator()
        let foreign = WindowGeometry.WindowMapping(
            id: 9008, pid: foreignProcess.pid, frame: .zero, title: nil, width: 0, height: 0)
        XCTAssertThrowsError(try coordinator.remember(target, window: foreign, needsKeyWindow: true))

        let own = WindowGeometry.WindowMapping(
            id: foreign.id, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0)
        try coordinator.remember(target, window: own, needsKeyWindow: true)
        try coordinator.remember(target, window: own, needsKeyWindow: false)
        XCTAssertTrue(coordinator.isCurrent(target, window: own, needsKeyWindow: true))
    }

    func testPendingTitleDoesNotPrepareAnotherWindowWithAConfirmedWarmReceiver() throws {
        let application = NSRunningApplication.current
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let windowA: CGWindowID = 9008, windowB: CGWindowID = 9009
        let coordinator = SyntheticFocusCoordinator()
        coordinator.awaitTitleActivation(process: process, window: windowA)

        func readiness(windowID: CGWindowID, focusID: pid_t, active: Bool) throws -> NativeReadiness {
            // Opaque handles preserve distinct window and focus identities without a live AX query.
            let window = AXUIElementCreateApplication(pid_t(windowID))
            let focus = AXUIElementCreateApplication(focusID)
            let unit = NativeKeyboardUnit(application: application, window: window, element: nil)
            let state = NativeReceiverSnapshot(
                windowRoute: "yes", focus: focus, ancestors: [], foreground: false, window: window,
                localReceiverWindowID: windowID, localApplicationActive: active)
            return try unit.readiness(
                kind: .key, key: "super+a", state: state, includeDelivery: false,
                use: .receiver, titleActivationPending: {
                    coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: $0)
                })
        }

        XCTAssertTrue(try readiness(windowID: windowB, focusID: 9011, active: true).ready)
        XCTAssertFalse(try readiness(windowID: windowA, focusID: 9010, active: true).ready)
        XCTAssertFalse(try readiness(windowID: windowB, focusID: 9011, active: false).ready)
    }

    func testColdListKeyRequiresPreparationEvenWithExactReportedFocusAndPriorReceipt() throws {
        let window = AXUIElementCreateApplication(901)
        let list = AXUIElementCreateApplication(902)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: list)
        unit.originalAddressedElement = true
        let state = NativeReceiverSnapshot(
            windowRoute: "yes", focus: list, ancestors: [], foreground: false, window: window, surface: window,
            localReceiverWindowID: 901, localApplicationActive: false)
        let initial = try unit.readiness(
            kind: .key, key: "down", state: state, includeDelivery: false, coldListKeyPending: { true })
        XCTAssertFalse(initial.ready)
        XCTAssertEqual(initial.preparationOptions, [.background])
        let final = try unit.readiness(
            kind: .key, key: "down", prepared: true, state: state, includeDelivery: false, use: .receiver,
            coldListKeyPending: { true })
        XCTAssertFalse(final.ready)
        var active = state
        active.localApplicationActive = true
        let healthy = try unit.readiness(
            kind: .key, key: "down", state: active, includeDelivery: false, coldListKeyPending: { false })
        XCTAssertTrue(healthy.ready)
    }

    func testPreparedListNeedsTargetMainAndExactReceiverInTheSameSample() async throws {
        let target: CGWindowID = 901, sibling: CGWindowID = 902
        var facts: [(CGWindowID?, Bool)] = [(sibling, true), (target, false), (target, true)]
        var samples = 0
        try await NativeKeyboardUnit.awaitColdListKey(
            target: target, sibling: sibling, check: {},
            sample: { samples += 1; return facts.removeFirst() }, settle: {})
        XCTAssertEqual(samples, 3)

        for mainID in [sibling, 903] {
            samples = 0
            do {
                try await NativeKeyboardUnit.awaitColdListKey(
                    target: target, sibling: sibling, check: {},
                    sample: { samples += 1; return (mainID, true) }, settle: {})
                XCTFail("No prepared key context should be confirmed on a different main window")
            } catch is NativePreparationUnavailable {}
            XCTAssertEqual(samples, mainID == sibling ? 4 : 1)
        }
    }

    func testSkippingOptionalApplicationActivationRetainsWindowKeyFocusPreparation() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 9008, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        for preparesApplicationActivity in [true, false] {
            let request = NativeFocusRequest(
                target: target, window: window, element: nil, needsKeyWindow: true, check: {},
                onPreparation: { _ in }, onCleanupUnknown: {},
                preparesApplicationActivity: preparesApplicationActivity)
            var stages = [String]()
            _ = try await NativeFocusPipeline.run(request, observeOutcome: false, stages: .init(
                begin: { _ in stages.append("begin") },
                applicationContext: { _ in stages.append("application activity") },
                sample: { _ in .init(foreground: false, reportedActive: false, focusedWindow: window.id, prepared: false) },
                notify: { _ in stages.append("key focus") },
                selectWindow: { _ in XCTFail("The window was already selected") },
                settle: { _ in stages.append("settle") },
                confirm: { _ in stages.append("confirm") }))
            let applicationActivity = preparesApplicationActivity ? ["application activity"] : []
            XCTAssertEqual(stages, ["begin"] + applicationActivity + ["key focus", "settle", "confirm"])
        }
    }
}
