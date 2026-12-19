// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor
final class SyntheticTitleActivationTests: XCTestCase {
    func testPostedProcessNotificationDoesNotMaskSubsequentInactivity() async throws {
        for active: Bool? in [nil, true, false] {
            var posts = 0
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .objectWrite, sample: { .init(foregroundPID: 7, reportedActive: active) },
                alreadyPosted: { NativeApplicationContextUnit.reusePost(.process, active: $0) },
                make: { _ in CGEvent(source: nil) }, post: { _, _ in posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
            XCTAssertEqual(posts, active == false ? 1 : 0)
            XCTAssertEqual(outcome, active == nil ? .skipped : active == true ? .activityObserved : .posted)
        }
    }

    func testActivityAddressesOnlyTheCurrentOriginalWindowAndKeepsProcessFallback() {
        for requirement: NativeApplicationContextUnit.Requirement in [.optional, .objectWrite, .activeWhenKnownInactive] {
            for focus: CGWindowID? in [91, 92, nil] {
                let window = NativeApplicationContextUnit.activationWindow(requirement, commandWindow: 91) { focus }
                XCTAssertEqual(window, focus == 91 ? 91 : nil)
            }
            XCTAssertNil(NativeApplicationContextUnit.activationWindow(requirement, commandWindow: nil) { 91 })
            XCTAssertNil(NativeApplicationContextUnit.activationWindow(requirement, commandWindow: 0) { 0 })
        }
        for requirement: NativeApplicationContextUnit.Requirement in [.windowActivation(36), .pointerActivity(36)] {
            XCTAssertEqual(NativeApplicationContextUnit.activationWindow(requirement, commandWindow: 91) {
                XCTFail("explicit window preparation has a separate qualification"); return 91
            }, 36)
        }
    }

    func testDelayedWindowActivityKeepsTheActualAddressAndNeverOrdersASibling() async throws {
        for kind: NativeApplicationContextUnit.Requirement in [.optional, .activeWhenKnownInactive] {
            var now = 0.0, posts = 0, effects = [CGWindowID?]()
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: kind, sample: { .init(foregroundPID: 7, reportedActive: now >= 0.04) },
                alreadyPosted: { _ in false }, beforeInactivePost: { _ in XCTFail("already locally focused"); return false },
                addressedWindow: { 91 }, make: { window in
                    XCTAssertEqual(window, 91)
                    return SyntheticFocusEvents.applicationActivation(window: window)
                }, post: { event, window in
                    XCTAssertEqual(window, 91)
                    XCTAssertEqual(NSEvent(cgEvent: event)?.windowNumber, 91)
                    posts += 1
                }, captureOrder: { XCTFail("no process-wide order change"); return nil },
                check: {}, onPreparation: { _ in }, onNativePreparation: { effects.append($0.window) },
                uptime: { now }, wait: { now += $0 })
            XCTAssertEqual(effects, [91, 91])
            XCTAssertEqual(posts, 1)
            XCTAssertEqual(outcome, .activityObserved)
        }
    }

    func testOnlyTheAddressedLivePopupCanReuseActivityDuringAnUnfinishedTitleStep() {
        let level = Int(CGWindowLevelForKey(.popUpMenuWindow))
        func reusable(id: Int = 81, pid: Int = 42, layer: Int, visible: Bool = true) -> Bool {
            NativeApplicationContextUnit.presentedPopup(81, pid: 42) { _ in
                [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid,
                 kCGWindowLayer as String: layer, kCGWindowIsOnscreen as String: visible]
            }
        }
        XCTAssertTrue(reusable(layer: level))
        XCTAssertFalse(reusable(id: 82, layer: level))
        XCTAssertFalse(reusable(pid: 43, layer: level))
        XCTAssertFalse(reusable(layer: 0))
        XCTAssertFalse(reusable(layer: level, visible: false))
        XCTAssertFalse(NativeApplicationContextUnit.presentedPopup(nil, pid: 42) { _ in XCTFail(); return nil })
    }

    func testMissingActivityDoesNotRepeatAnOrdinaryPostOrBlockAFreshInactiveReport() async throws {
        XCTAssertFalse(NativeApplicationContextUnit.reusePost(.window, active: nil))
        XCTAssertFalse(NativeApplicationContextUnit.reusePost(nil, active: nil))
        XCTAssertTrue(NativeApplicationContextUnit.reusePost(.process, active: nil))
        for kind: NativeApplicationContextUnit.Requirement in [.optional, .objectWrite] {
            for active: Bool? in [nil, false, true] {
                var posts = 0
                let result = try await NativeApplicationContextUnit.prepare(
                    pid: 42, requirement: kind,
                    sample: { .init(foregroundPID: 7, reportedActive: posts == 0 ? active : true) },
                    alreadyPosted: { NativeApplicationContextUnit.reusePost(.focusedWindow, active: $0) },
                    addressedWindow: { 91 }, make: { _ in CGEvent(source: nil) },
                    post: { _, window in XCTAssertEqual(window, 91); posts += 1 }, check: {},
                    onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
                XCTAssertEqual(posts, active == false ? 1 : 0)
                if active == nil { XCTAssertEqual(result, .skipped) }
            }
        }
    }

    func testIndependentWriteUsesProcessEncodingAfterWindowOnlyActivity() async throws {
        for windowOnly in [false, true] {
            var posts = 0
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .objectWrite,
                sample: { .init(foregroundPID: 7, reportedActive: true, needsProcessPost: windowOnly) },
                alreadyPosted: { _ in false }, addressedWindow: { 91 }, make: { _ in CGEvent(source: nil) },
                post: { _, window in XCTAssertNil(window); posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
            XCTAssertEqual(posts, windowOnly ? 1 : 0)
            XCTAssertEqual(outcome, windowOnly ? .posted : .activityObserved)
        }
    }

    func testIndependentObjectWriteSkipsOptionalPostWhenUserStartsTypingDuringProbe() async throws {
        let outcome = try await NativeApplicationContextUnit.prepare(
            pid: 42, requirement: .objectWrite, sample: { .init(foregroundPID: 7, reportedActive: false) },
            alreadyPosted: { _ in false }, allowObjectPost: { false }, make: { _ in CGEvent(source: nil) },
            post: { _, _ in XCTFail("typing changed after the first desktop sample") }, check: {},
            onPreparation: { _ in XCTFail("no preparation was sent") },
            onNativePreparation: { _ in XCTFail("no effect was sent") }, wait: { _ in })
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
                alreadyPosted: { _ in false }, waitForKeyboardGap: { steps.append("gap") },
                allowObjectPost: { steps.append("check"); return quiet }, make: { _ in CGEvent(source: nil) },
                post: { _, _ in steps.append("post") }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
            XCTAssertEqual(steps, quiet ? ["gap", "check", "post"] : ["gap", "check"])
            XCTAssertEqual(outcome, quiet ? .posted : .skipped)
        }
    }

    func testExplicitFocusDoesNotBorrowAndReturnTheDocumentBeforeSelectingIt() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 91, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        for kind: NativeKeyboardIntent.Kind in [.focus, .insert, .replace, .paste, .key] {
            var path = [String]()
            let temporary = NativeKeyboardUnit.needsTemporaryKeyWindow(
                kind, addressed: true, foreground: true, active: true
            ) {
                XCTAssertEqual(kind, .focus)
                return true
            }
            let request = NativeFocusRequest(
                target: target, window: window, element: nil, needsKeyWindow: temporary, check: {},
                onPreparation: { _ in }, onCleanupUnknown: {})
            _ = try await NativeFocusPipeline.run(request, observeOutcome: false, stages: .init(
                begin: { _ in }, applicationContext: { _ in path.append("context") },
                sample: { _ in .init(foreground: true, reportedActive: true, focusedWindow: 90, prepared: false) },
                notify: { _ in XCTFail("already active") },
                selectWindow: { _ in path.append("select B") },
                settle: { _ in path.append("settle") },
                confirm: { _ in path.append("confirm") },
                finishPreparation: { _ in
                    guard path.contains("select B") else { return false }
                    path.append("return A")
                    return true
                }))
            XCTAssertEqual(path, kind == .focus ? ["context", "confirm"]
                : ["context", "select B", "settle", "return A", "confirm"])
        }
        for (addressed, foreground, active): (Bool, Bool, Bool?) in [
            (false, true, true), (true, false, true), (true, true, false), (true, true, nil)
        ] {
            XCTAssertTrue(NativeKeyboardUnit.needsTemporaryKeyWindow(
                .focus, addressed: addressed, foreground: foreground, active: active
            ) { XCTFail("no local document lookup"); return true })
        }
        XCTAssertTrue(NativeKeyboardUnit.needsTemporaryKeyWindow(
            .focus, addressed: true, foreground: true, active: true
        ) { false })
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

    func testOptionalActivityChecksBeforeSamplingAndBeforeEffectOrReturn() async throws {
        for active in [false, true] {
            var trace = [String]()
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, sample: {
                    trace.append("sample")
                    return .init(foregroundPID: 7, reportedActive: active || trace.contains("post"))
                }, alreadyPosted: { _ in false },
                make: { _ in trace.append("make"); return CGEvent(source: nil) },
                post: { _, _ in trace.append("post") },
                check: { trace.append("check") }, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
            XCTAssertEqual(outcome, active ? .skipped : .activityObserved)
            XCTAssertEqual(trace, active
                ? ["check", "sample", "check"]
                : ["check", "sample", "make", "check", "post", "sample", "check"])
        }
    }

    func testOptionalActivityUsesProcessCheckBetweenValidatedEntryAndProviderSample() async throws {
        for active in [false, true] {
            var trace = [String]()
            func scope() { trace.append("scope") }
            scope() // The instance adapter validates the selected scope before entering the restoration context.
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, sample: {
                    trace.append("sample")
                    return .init(foregroundPID: 7, reportedActive: active || trace.contains("post"))
                }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) }, post: { _, _ in trace.append("post") },
                check: scope, checkObservation: { trace.append("process") }, onPreparation: { _ in },
                onNativePreparation: { _ in }, wait: { _ in })
            XCTAssertEqual(outcome, active ? .skipped : .activityObserved)
            XCTAssertEqual(trace, active
                ? ["scope", "process", "sample", "scope"]
                : ["scope", "process", "sample", "scope", "post", "process", "sample", "process", "scope"])
        }
        do {
            _ = try await NativeApplicationContextUnit.prepare(
                pid: 42, sample: { XCTFail("The process ended"); return .init() }, alreadyPosted: { _ in false },
                make: { _ in nil }, post: { _, _ in XCTFail("No notification") }, check: {},
                checkObservation: { throw CancellationError() }, onPreparation: { _ in }, onNativePreparation: { _ in },
                wait: { _ in })
            XCTFail("Cancellation must survive the first sample")
        } catch is CancellationError {}
    }

    func testOptionalActivityKeepsLiveChecksForANewModalAndInterruption() async throws {
        for mode in ["active", "inactive", "cancelled"] {
            var sampled = false
            do {
                _ = try await NativeApplicationContextUnit.prepare(
                    pid: 42, sample: {
                        sampled = true
                        return .init(foregroundPID: 7, reportedActive: mode == "active")
                    }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                    post: { _, _ in XCTFail("new blocker must precede posting") },
                    check: {
                        guard sampled else { return }
                        if mode == "cancelled" { throw CancellationError() }
                        throw DriverError("New sheet.", code: .blockedByModal)
                    }, onPreparation: { _ in XCTFail("no preparation started") },
                    onNativePreparation: { _ in XCTFail("no event sent") }, wait: { _ in })
                XCTFail("expected cancellation or new sheet")
            } catch is CancellationError { XCTAssertEqual(mode, "cancelled") }
            catch let error as DriverError { XCTAssertEqual(error.code, .blockedByModal) }
        }
    }

    func testUnknownOrActiveApplicationDoesNotReorderACommandWindow() async throws {
        for active: Bool? in [nil, true] {
            var posts = 0
            _ = try await NativeApplicationContextUnit.prepare(
                pid: 42, sample: { .init(foregroundPID: 7, reportedActive: active) },
                alreadyPosted: { _ in false }, beforeInactivePost: { _ in XCTFail("no cold application evidence"); return false },
                make: { _ in CGEvent(source: nil) }, post: { _, _ in posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
            XCTAssertEqual(posts, active == true ? 0 : 1)
        }
    }

    func testColdOptionalActivityOrdersOriginalWindowBeforeProcessChoosesItsKeyWindow() async throws {
        var states: [String] = []
        _ = try await NativeApplicationContextUnit.prepare(
            pid: 42, sample: { .init(foregroundPID: 7, reportedActive: false) },
            alreadyPosted: { _ in false }, beforeInactivePost: { front in
                XCTAssertEqual(front, 7)
                states.append("target ordered")
                return true
            }, make: { _ in CGEvent(source: nil) }, post: { _, _ in states.append("activity sent") },
            check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
        XCTAssertEqual(states, ["target ordered", "activity sent"])
    }

    func testWindowOrderingCanEstablishActivityWithoutAnotherNotification() async throws {
        var active = false
        let outcome = try await NativeApplicationContextUnit.prepare(
            pid: 42, sample: { .init(foregroundPID: 7, reportedActive: active) },
            alreadyPosted: { _ in false }, beforeInactivePost: { _ in active = true; return true },
            make: { _ in CGEvent(source: nil) }, post: { _, _ in XCTFail("activity already established") },
            check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
        XCTAssertEqual(outcome, .activityObserved)
    }

    func testAnAddressedRowOnlyPreparesAnObservedInactiveBackgroundApplication() async throws {
        let cases: [(pid_t?, Bool?, NativeApplicationContextUnit.Outcome)] = [
            (7, nil, .skipped), (7, true, .activityObserved), (42, false, .skipped), (nil, false, .skipped)
        ]
        for (front, active, expected) in cases {
            let outcome = try await NativeApplicationContextUnit.prepare(
                pid: 42, requirement: .pointerActivity(91), sample: { .init(foregroundPID: front, reportedActive: active) },
                alreadyPosted: { _ in false }, make: { _ in XCTFail("no cold background row"); return nil },
                post: { _, _ in XCTFail("unsolicited activity") }, check: {}, onPreparation: { _ in },
                onNativePreparation: { _ in }, wait: { _ in })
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
            alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) }, post: { _, _ in posts += 1 },
            check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
            uptime: { Double(elapsedMs) / 1_000 }, wait: { elapsedMs += Int(($0 * 1000).rounded()) })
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
                }, alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) }, post: { _, _ in },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in },
                uptime: { Double(elapsedMs) / 1_000 }, wait: { elapsedMs += Int(($0 * 1000).rounded()) })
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
                alreadyPosted: { _ in false }, make: { _ in CGEvent(source: nil) },
                post: { _, _ in posts += 1; order = [6819, 106] }, captureOrder: {
                    captures += 1
                    XCTAssertEqual(order, [106, 6819])
                    return { XCTAssertEqual(posts, 1) }
                }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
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
            alreadyPosted: { _ in false }, beforeInactivePost: { _ in order = [21, 10, 20]; return true },
            make: { _ in CGEvent(source: nil) }, post: { _, _ in XCTFail("window ordering already established local activity") },
            captureOrder: {
                original = order
                return { armed += 1 }
            }, check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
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
                alreadyPosted: { _ in
                    coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: window)
                }, make: { _ in CGEvent(source: nil) }, post: { _, _ in posts += 1 },
                check: {}, onPreparation: { _ in }, onNativePreparation: { _ in }, wait: { _ in })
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

    func testDirectNumericReplacementCanDiscoverBeforeTheFirstWindowCheck() throws {
        let window = AXUIElementCreateApplication(901), field = AXUIElementCreateApplication(902)
        let unit = NativeKeyboardUnit(
            application: .current, window: window, element: field, originalAddressedElement: true)
        let edit = try NativeKeyboardIntent(
            unit: "prepare_receiver", kind: "replace", parameters: ["text": "LakeP"], foreground: false)
        func first(_ selection: NativeReplacementUnit.Selection, on target: NativeKeyboardUnit) -> Bool {
            target.canDiscoverReceiverFirst(edit, replacement: selection, windowKey: false)
        }
        XCTAssertTrue(first(.range, on: unit))
        XCTAssertTrue(first(.selectedArea, on: unit))
        for other in [NativeReplacementUnit.Selection.markers, .selectAll, .shortcut] {
            XCTAssertFalse(first(other, on: unit))
        }
        let related = NativeKeyboardUnit(application: .current, window: window, element: field)
        XCTAssertFalse(first(.range, on: related))
        var forwarded = unit
        forwarded.receiverRelation = .init(editor: field, related: window, selection: .containedFocus(node: "child"))
        XCTAssertFalse(first(.range, on: forwarded))
        let root = NativeKeyboardUnit(
            application: .current, window: window, element: window, originalAddressedElement: true)
        XCTAssertFalse(first(.range, on: root))
        let key = try NativeKeyboardIntent(
            unit: "prepare_receiver", kind: "key", parameters: ["key": "a"], foreground: false)
        let command = NativeKeyboardUnit(application: .current, window: window, element: nil, windowCommandScope: true)
        XCTAssertTrue(command.canDiscoverReceiverFirst(key, replacement: nil, windowKey: true))
        XCTAssertFalse(unit.canDiscoverReceiverFirst(key, replacement: nil, windowKey: false))
    }

    func testWindowKeyPlanningSamplesActivityOnceAndStillChecksEffectsAndRestoration() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 9008, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        for scenario in ["plain", "blocked", "restored", "no-context", "command", "report"] {
            var samples: [String] = []
            var blocked = false
            let request = NativeFocusRequest(
                target: target, window: window, element: nil, needsKeyWindow: true, check: {
                    if blocked { throw DriverError("new modal", code: .blockedByModal) }
                }, onPreparation: { _ in }, onCleanupUnknown: {},
                preparesApplicationActivity: scenario != "no-context", preparesWindowCommand: scenario == "command")
            let state = NativeFocusSnapshot(
                foreground: false, reportedActive: scenario != "blocked", focusedWindow: window.id, prepared: true)
            let stages = NativeFocusStages(
                begin: { _ in },
                applicationContext: { request in
                    try request.check()
                    samples.append("activity")
                },
                sample: { request in
                    try request.check()
                    samples.append("full")
                    blocked = scenario == "blocked"
                    return state
                },
                notify: { request in
                    try request.check()
                    XCTFail("A new sheet must block the notification")
                },
                selectWindow: { _ in XCTFail("The original window was already selected") },
                settle: { _ in XCTFail("No action to settle") },
                confirm: { request in
                    try request.check()
                    samples.append("confirm")
                },
                finishPreparation: { _ in scenario == "restored" },
                sampleAfterApplicationContext: { _ in
                    samples.append("state")
                    blocked = scenario == "blocked"
                    return state
                })
            do {
                _ = try await NativeFocusPipeline.run(request, observeOutcome: scenario == "report", stages: stages)
                XCTAssertNotEqual(scenario, "blocked")
            } catch {
                XCTAssertEqual(scenario, "blocked")
                XCTAssertEqual((error as? DriverError)?.code, .blockedByModal)
            }
            switch scenario {
            case "blocked": XCTAssertEqual(samples, ["activity", "state"])
            case "restored": XCTAssertEqual(samples, ["activity", "state", "full", "confirm"])
            case "no-context": XCTAssertEqual(samples, ["full", "confirm"])
            case "command": XCTAssertEqual(samples, ["activity", "full", "confirm"])
            case "report": XCTAssertEqual(samples, ["activity", "state", "confirm", "full"])
            default: XCTAssertEqual(samples, ["activity", "state", "confirm"])
            }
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
