// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeKeyboardWindowHandoffTests: XCTestCase {
    func testDispatchWaitsForTheAddressedDocumentWithoutSelectingItTwice() async throws {
        var selections = 0, reads = 0
        let receiver = try await NativeKeyboardWindowHandoff.prepareForDispatch(
            maxSamples: 3, check: {}, select: { selections += 1 }, receiver: {
                reads += 1
                return reads >= 2 ? "first document" : nil
            })
        XCTAssertEqual(receiver, "first document")
        XCTAssertEqual(selections, 1)
        XCTAssertEqual(reads, 2)
    }

    func testUserWindowChangeAfterSelectionStopsBeforeAnInputReceiverIsAccepted() async {
        var selections = 0, reads = 0
        do {
            _ = try await NativeKeyboardWindowHandoff.prepareForDispatch(maxSamples: 3, check: {
                if selections > 0 { throw CancellationError() }
            }, select: { selections += 1 }, receiver: { reads += 1; return true })
            XCTFail("a changed window must end preparation")
        } catch is CancellationError {
            XCTAssertEqual(selections, 1)
            XCTAssertEqual(reads, 0)
        } catch { XCTFail(String(describing: error)) }
    }

    func testRecentTypingInASingleLineFieldBorrowsNoWindowUntilTheUsualPause() {
        let receiver = AXUIElementCreateApplication(101)
        for role in [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole, kAXButtonRole] {
            let timing = [(0.05, true), (0.4, true), (0.55, false), (0.6, false)]
            for (idle, active) in timing {
                var reads = 0
                let candidate = NativeKeyboardWindowHandoff.recentTypingReceiver(
                    idle: idle,
                    focus: {
                        reads += 1
                        return receiver
                    }, control: { element in
                        XCTAssertTrue(CFEqual(element, receiver))
                        return NativeKeyboardTextEntry.typingControl(
                            role: role, enabled: .value(kCFBooleanTrue)
                        ) { key in
                            XCTAssertNotEqual(key, kAXValueAttribute)
                            return .unsupported
                        }
                    })
                XCTAssertEqual(reads, active ? 1 : 0)
                XCTAssertEqual(candidate != nil, active && [kAXTextAreaRole, kAXTextFieldRole].contains(role), role)
            }
        }
    }

    func testActiveSecureFieldRetainsItsKeyboardWithoutBecomingAnInputTarget() {
        let receiver = AXUIElementCreateApplication(101)
        func field(_ name: String) -> AXRead<CFTypeRef> {
            switch name {
            case kAXSubroleAttribute: return .value(kAXSecureTextFieldSubrole as CFString)
            case "AXReadOnly", "AXEditable": return .unsupported
            default: XCTFail("Do not query the user's text or selection"); return .unsupported
            }
        }
        let candidate = NativeKeyboardWindowHandoff.recentTypingReceiver(
            idle: 0.05, focus: { receiver }, control: { _ in
                NativeKeyboardTextEntry.typingControl(
                    role: kAXTextFieldRole, enabled: .value(kCFBooleanTrue), field: field)
            })
        XCTAssertTrue(candidate.map { CFEqual($0.element, receiver) } == true)
        XCTAssertEqual(candidate?.control, .secure)
        XCTAssertNil(NativeKeyboardTextEntry.typingControl(
            role: kAXTextFieldRole, enabled: .value(kCFBooleanFalse), field: field))
        XCTAssertNil(NativeKeyboardTextEntry.read(
            role: kAXTextFieldRole, enabled: .value(kCFBooleanTrue), field: field))
    }

    func testMaskedClockOnlyExtendsTheCheckForAnActualProtectedSibling() {
        let receiver = AXUIElementCreateApplication(101)
        for control: NativeKeyboardTextEntry.TypingControl? in [.ordinary, .secure, nil] {
            let candidate = NativeKeyboardWindowHandoff.recentTypingReceiver(
                idle: 0.847, protectedInput: true, focus: { receiver }, control: { _ in control })
            XCTAssertEqual(candidate?.control, control == .secure ? .secure : nil)
        }
        XCTAssertNil(NativeKeyboardWindowHandoff.recentTypingReceiver(
            idle: 0.847, protectedInput: false, focus: {
                XCTFail("A normal idle desktop needs no additional AX query")
                return receiver
            }, control: { _ in .secure }))
    }

    func testOccupiedProtectedSiblingBlocksSelectionDespiteStaleKeyboardClock() async throws {
        var t: TimeInterval = 10
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: {}, activity: { t > 10 ? t : nil }, now: { t },
                idle: { 0.847 }, wait: { t += $0 })
            XCTFail("Borrowing the key window would redirect a live edit to the other document")
        } catch is NativePreparationUnavailable {
            XCTAssertGreaterThan(t, 10)
            XCTAssertLessThanOrEqual(t, 10.75)
        }
    }

    func testProtectedSiblingCanStillHandOffWhenQuietOrNotificationsAreUnavailable() async throws {
        for changed in [true, false] {
            var t: TimeInterval = 10, pending = changed
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: {}, activity: {
                    if t <= 10 || !pending { return nil }
                    pending = false
                    return 10.12
                }, now: { t }, idle: { 4 }, wait: { t += $0 })
            XCTAssertFalse(pending)
            if changed { XCTAssertGreaterThanOrEqual(t, 10.55) }
            XCTAssertLessThanOrEqual(t, 10.75)
        }
        try await NativeKeyboardWindowHandoff.waitForTypingPause(
            deadline: 12, check: {}, now: { 10 }, idle: { 4 },
            wait: { _ in XCTFail("Unsupported notifications must not impose a delay") })
    }

    func testProtectedClockCanHideAWholeBurstBeforeItsFirstReport() async throws {
        // The last visible HID packet was dated -737 ms. At +633 ms
        // it still said idle, even though the protected editor received
        // digits at +287 and +487 ms, then again at +788 ms.
        for mode in ["pause", "continuous", "quiet", "idle", "notices"] {
            var now = 0.064, borrowed = false
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            let edits = [0.287, 0.487, 0.788, 0.982]
            func idle() -> TimeInterval {
                if mode == "idle" { return now + 4 }
                if now < 0.763 || mode == "quiet" { return now + 0.737 }
                let packet = 0.263 + 0.5 * floor((now - 0.763) / 0.5)
                return now - (mode == "continuous" ? packet : min(packet, 0.763))
            }
            for turn in 0...1 {
                if turn > 0 { now += 0.055 }
                do {
                    try await NativeKeyboardWindowHandoff.waitForTypingPause(
                        deadline: 4, budget: budget, check: {}, observingSince: 0.064,
                        activity: { mode == "notices" ? edits.last(where: { $0 <= now }) : nil },
                        now: { now }, idle: idle, wait: { now += $0 })
                    borrowed = true
                    break
                } catch is NativePreparationUnavailable {}
            }
            XCTAssertEqual(borrowed, mode != "continuous")
            switch mode {
            case "idle": XCTAssertEqual(now, 0.614, accuracy: 0.001)
            case "quiet": XCTAssertLessThanOrEqual(now, 1.164)
            case "pause", "notices": XCTAssertGreaterThanOrEqual(now, 0.982 + 0.55)
            default: break
            }
            XCTAssertLessThanOrEqual(now, 2.169)
        }
    }

    func testLateProtectedClockReportCanResolveAfterTypingStops() async throws {
        // Same user stop at different phases of a 500 ms masked HID report.
        // A report at 1.093 s can describe a key anywhere from 593 to 1,093 ms.
        // Its uncertainty cannot consume the user's entire second observation.
        for (phase, stop) in [(0.093, 0.757), (0.049, 0.771), (0.479, 0.982), (0.083, 1.003)] {
            for mode in ["stopped", "typing", "deadline", "cancel"] {
                var now = 0.067
                let start = now
                let budget = NativeKeyboardWindowHandoff.PauseBudget()
                let deadline = mode == "deadline" ? 1.72 : 4
                var borrowed = false, cancelled = false
                func clock() -> TimeInterval {
                    let last = mode == "typing" ? now : min(now, stop)
                    let packet = min(floor((last - phase) / 0.5), floor((now - phase) / 0.5) - 1)
                    return now - (phase + packet * 0.5)
                }
                for turn in 0...1 {
                    if turn > 0 { now += 0.057 }
                    do {
                        try await NativeKeyboardWindowHandoff.waitForTypingPause(
                            deadline: deadline, budget: budget,
                            check: { if mode == "cancel", now >= 1.60 { throw CancellationError() } },
                            observingSince: start, activity: { nil }, now: { now }, idle: clock, wait: { now += $0 })
                        borrowed = true
                        break
                    } catch is NativePreparationUnavailable {
                    } catch is CancellationError {
                        cancelled = true
                        break
                    }
                }
                XCTAssertEqual(borrowed, mode == "stopped", "phase \(phase), \(mode)")
                XCTAssertEqual(cancelled, mode == "cancel", "phase \(phase), \(mode)")
                if borrowed { XCTAssertGreaterThanOrEqual(now - stop, 0.55) }
                XCTAssertLessThanOrEqual(now, min(deadline - 0.15, start + 0.057 + 1.50 + 0.55))
            }
        }
    }

    func testSilentSubscriptionStillUsesTheMaskedClockWhenKeysAreVisible() async throws {
        // The subscription was accepted. The provider delivered no notice,
        // or missed an edit after delivering an earlier one. The delayed HID
        // report now reveals that the protected field is still occupied.
        for first: TimeInterval? in [nil, 10.02] {
            var t: TimeInterval = 10
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 12, check: {}, observingSince: 10, activity: { t > 10 ? first : nil },
                    now: { t }, idle: { t < 10.5 ? 4 : 0.67 }, wait: { t += $0 + 0.15 })
                XCTFail("A successful registration is not evidence that every edit was reported")
            } catch let error as NativePreparationUnavailable {
                XCTAssertTrue(error.description.contains("keyboard activity"))
                XCTAssertGreaterThanOrEqual(t, 10.55)
                XCTAssertLessThanOrEqual(t, 10.75)
            }
        }
    }

    func testUnavailableProtectedNotificationStillChecksForMaskedTyping() async throws {
        for mode in ["idle", "typing", "justStopped"] {
            var now = 10.0
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            var ready = false
            for _ in 0..<2 {
                do {
                    try await NativeKeyboardWindowHandoff.waitForTypingPause(
                        deadline: 13, budget: budget, check: {}, observingSince: 10, now: { now }, idle: {
                            // The protected field receives a key at 10. The HID clock
                            // shows the preceding key until roughly half a second later.
                            if mode == "idle" || now < 10.5 { return 4 }
                            return mode == "typing" ? 0.67 : now - 10
                        }, wait: { now += $0 })
                    ready = true
                    break
                } catch is NativePreparationUnavailable {}
            }
            XCTAssertEqual(ready, mode != "typing", mode)
            XCTAssertGreaterThanOrEqual(now, mode == "justStopped" ? 11.0 : 10.55, mode)
            XCTAssertLessThanOrEqual(now, mode == "typing" ? 12.05 : 11.5, mode)
        }
    }

    func testProtectedLoanDoesNotMissTheNextEditAfterAStaleClockOrAShortBurstGap() async throws {
        for gap in [0.18, 0.215, 0.245, 0.4] {
            var t: TimeInterval = 10, next = 10 + gap
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 12, check: {}, activity: {
                        guard next <= t else { return nil }
                        while next <= t { next += 0.2 }
                        return next - 0.2
                    }, now: { t }, idle: { 0.847 }, wait: { t += $0 })
                XCTFail("The protected field was still editing after a \(gap) second pause")
            } catch is NativePreparationUnavailable {
                XCTAssertGreaterThanOrEqual(t, 10 + gap)
                XCTAssertLessThanOrEqual(t, 10.75)
            }
        }
    }

    func testProtectedLoanDoesNotUseAnAbbreviatedSampleOrIgnoreAResumption() async throws {
        var t: TimeInterval = 10
        for budget in [0.12, 0.24, 0.55] {
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 10 + budget, check: {}, activity: { nil }, now: { t },
                    idle: { 4 }, wait: { t += $0 })
                XCTFail("A short remainder cannot establish a complete protected-window observation")
            } catch is NativePreparationUnavailable { XCTAssertLessThanOrEqual(t, 10 + budget) }
            t = 10
        }

        var resumed = false
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: {}, sameReceiver: { resumed = true; return true },
                activity: { resumed ? t : nil }, now: { t }, idle: { 4 }, wait: { t += $0 })
            XCTFail("An edit during the final focus read still belongs to the previous field")
        } catch is NativePreparationUnavailable {
            XCTAssertTrue(resumed)
            XCTAssertLessThanOrEqual(t, 10.75)
        }
    }

    func testAProtectedWindowObservationStillHonorsCancellationAndReceiverChanges() async throws {
        var t: TimeInterval = 10
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: { if t > 10 { throw CancellationError() } }, activity: { nil },
                now: { t }, idle: { 4 }, wait: { t += $0 })
            XCTFail("Cancellation must stop the window loan")
        } catch is CancellationError {}
        t = 10
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: {}, sameReceiver: { false }, activity: { nil },
                now: { t }, idle: { 4 }, wait: { t += $0 })
            XCTFail("Changed receiver")
        } catch is NativePreparationUnavailable {
            XCTAssertGreaterThanOrEqual(t, 10.55)
            XCTAssertLessThanOrEqual(t, 10.75)
        }
    }

    func testAnotherProtectedCheckPreservesTheOpportunityToStopEditing() async throws {
        for lastChange: TimeInterval? in [nil, 10.62, 10.66] {
            var t: TimeInterval = 10
            var changes = [10.1, 10.24, 10.39, 10.51] + (lastChange.map { [$0] } ?? [])
            func check() async throws {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 12, check: {}, activity: {
                        guard let next = changes.last(where: { $0 <= t }) else { return nil }
                        changes.removeAll { $0 <= t }
                        return next
                    }, now: { t }, idle: { 2 }, wait: { t += $0 })
            }
            do {
                try await check()
                XCTFail("The first observation is still active")
            } catch is NativePreparationUnavailable {}
            XCTAssertEqual(t, 10.55, accuracy: 0.001)
            try await check()
            XCTAssertTrue(changes.isEmpty)
            XCTAssertGreaterThanOrEqual(t, (lastChange ?? 10.55) + 0.55)
            XCTAssertLessThanOrEqual(t, 11.30)
        }
    }

    func testAnEditBeforeWakeupStillPreventsProtectedSelection() async throws {
        var t: TimeInterval = 10
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: {}, activity: { t >= 10.44 ? 10.44 : nil },
                now: { t }, idle: { 2 }, wait: { t += $0 })
            XCTFail("The earlier observation cannot prove continued silence")
        } catch is NativePreparationUnavailable {
            XCTAssertEqual(t, 10.55, accuracy: 0.001)
        }
    }

    func testShortProtectedObservationStillPrioritizesCancellation() async throws {
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 10.1, check: { throw CancellationError() }, activity: { nil },
                now: { 10 }, idle: { 4 }, wait: { _ in XCTFail("Unexpected wait") })
            XCTFail("A cancelled loan must not continue")
        } catch is CancellationError {}
    }

    func testAClockChangeDuringFocusConfirmationRequiresTheRemainingQuietTime() async throws {
        for masked in [false, true] {
            var t: TimeInterval = 10, published = false
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            func prepare() async throws {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 12, budget: budget, check: {}, sameReceiver: { published = true; return true },
                    observingSince: masked ? 10 : nil,
                    now: { t }, idle: { published ? t - 10.04 : t - 10 }, wait: { t += $0 })
            }
            do { try await prepare() } catch is NativePreparationUnavailable {
                // A masked clock displaying 510 ms may be reporting a key
                // just released. A fresh preparation can finish this wait.
                XCTAssertTrue(masked)
                try await prepare()
            }
            XCTAssertTrue(published)
            XCTAssertEqual(t, masked ? 11.14 : 10.59, accuracy: 0.001)
        }
    }

    func testAKeyboardHandoffWaitsForTheSiblingDocumentToStopReceivingInput() async throws {
        for lastKey in [100.16, 100.24] {
            var now: TimeInterval = 100, pauses = 0
            let interval: TimeInterval = 0.08
            func prepare() async throws {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 103, check: {}, now: { now },
                    idle: { now - min(lastKey, 100 + floor((now - 100) / interval) * interval) },
                    wait: {
                        now += $0
                        pauses += 1
                    })
            }
            do { try await prepare() } catch is NativePreparationUnavailable {
                // If the user stopped after 240 ms the first 750 ms
                // preparation cannot see a complete stable interval. The
                // same call's receiver refresh must still finish this input.
                XCTAssertEqual(lastKey, 100.24)
                XCTAssertLessThanOrEqual(now, 100.75)
                try await prepare()
            }
            XCTAssertGreaterThanOrEqual(pauses, 2)
            XCTAssertGreaterThanOrEqual(now - lastKey, 0.549)
            XCTAssertLessThan(now, 101)
        }
    }

    func testAnInterruptionBetweenBurstsDoesNotBorrowTheUsersWindow() async throws {
        // Reproduce the recorded two bursts. The user resumes in the
        // interval the receiver would need for selection and dispatch.
        var now: TimeInterval = 100
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 103, check: {}, now: { now },
                idle: {
                    let elapsed = now - 100
                    if elapsed < 0.231 { return elapsed.truncatingRemainder(dividingBy: 0.077) }
                    if elapsed < 0.631 { return elapsed - 0.231 }
                    return (elapsed - 0.631).truncatingRemainder(dividingBy: 0.077)
                }, wait: { now += $0 })
            XCTFail("the short break between two bursts was mistaken for a free receiver")
        } catch is NativePreparationUnavailable { XCTAssertLessThanOrEqual(now, 100.75) }
    }

    func testALatePauseCannotTruncateTheStabilityObservationToFitTheBudget() async throws {
        // The gap is still 400 ms but now begins toward the end of the
        // preparation budget. A short remainder must not count as proof.
        var now: TimeInterval = 100
        for _ in 0..<2 {
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 104, check: {}, now: { now },
                    idle: {
                        let elapsed = now - 100
                        if elapsed < 0.462 { return elapsed.truncatingRemainder(dividingBy: 0.077) }
                        if elapsed < 0.862 { return elapsed - 0.462 }
                        return (elapsed - 0.862).truncatingRemainder(dividingBy: 0.077)
                    }, wait: { now += $0 })
                XCTFail("a short final sample is not a free receiver")
            } catch is NativePreparationUnavailable {}
        }
        XCTAssertLessThanOrEqual(now, 101.5)
    }

    func testReadinessRefreshOnlyNeedsTheRemainingQuietInterval() async throws {
        // The user stopped while the first preparation was waiting.
        // Reinspection of this same operation has already seen 470 ms.
        var now: TimeInterval = 100.932
        try await NativeKeyboardWindowHandoff.waitForTypingPause(
            deadline: 104, check: {}, now: { now }, idle: { now - 100.462 }, wait: { now += $0 })
        XCTAssertGreaterThanOrEqual(now, 101.011)
        XCTAssertLessThan(now, 101.015)
    }

    func testSustainedTypingThatThenStopsCanStillCompleteDuringReinspection() async throws {
        // Waiting a full stability interval on every poll used the second
        // attempt too early, even when the user really had stopped.
        var now: TimeInterval = 100.07
        let stopped = 100.924
        let budget = NativeKeyboardWindowHandoff.PauseBudget()
        func prepare() async throws {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 104, budget: budget, check: {}, now: { now },
                idle: {
                    if now >= stopped { return now - stopped }
                    return (now - 100).truncatingRemainder(dividingBy: 0.077)
                }, wait: { now += $0 })
        }
        do {
            try await prepare()
            XCTFail("initial preparation overlapped active input")
        } catch is NativePreparationUnavailable {
            XCTAssertLessThanOrEqual(now, 100.82)
        }
        now += 0.08
        try await prepare()
        XCTAssertGreaterThanOrEqual(now - stopped, 0.549)
        XCTAssertLessThan(now, 101.48)
    }

    func testASettledKeystrokeDoesNotPayForAnActiveStream() async throws {
        var now: TimeInterval = 100
        try await NativeKeyboardWindowHandoff.waitForTypingPause(
            deadline: 103, check: {}, now: { now }, idle: { now - 99.4 }, wait: { now += $0 })
        XCTAssertEqual(now, 100)
    }

    func testAChangedReceiverDuringTheOverlappingOperationIsReinspected() async throws {
        var now: TimeInterval = 100
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 103, check: {}, sameReceiver: { false }, now: { now }, idle: { now - 99.8 },
                wait: { now += $0 })
            XCTFail("another editor took the original keyboard")
        } catch is NativePreparationUnavailable { XCTAssertLessThanOrEqual(now, 100.75) }
    }

    func testNoWindowSelectionWhenSiblingTypingOutlastsTheBudget() async throws {
        for interval: TimeInterval in [0.08, 0.18] {
            var now: TimeInterval = 100, checks = 0
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 102, check: { checks += 1 }, now: { now },
                    idle: { (now - 100).truncatingRemainder(dividingBy: interval) }, wait: { now += $0 })
                XCTFail("continued typing must not hand the user's key window to the agent")
            } catch is NativePreparationUnavailable {
                XCTAssertGreaterThan(checks, 0)
                XCTAssertLessThan(now, 101)
            }
        }
    }

    func testQuietWindowDoesNotWaitAndCancellationIsPreserved() async throws {
        try await NativeKeyboardWindowHandoff.waitForTypingPause(
            deadline: 100.1, check: {}, now: { 100 }, idle: { 20 }, wait: { _ in XCTFail("idle") })
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 102, check: {}, now: { 100 }, idle: { 0 }, wait: { _ in throw CancellationError() })
            XCTFail("expected cancellation")
        } catch is CancellationError {}
    }

    func testRefreshCanFinishObservingAnOrdinaryPauseBeforeTheDispatchReserve() async throws {
        for (lastKey, deadline) in [(1.0, 8.0), (1.25, 8.0), (1.0, 1.6)] {
            var time = 0.0
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            var completed = false
            for _ in 0..<2 {
                do {
                    try await NativeKeyboardWindowHandoff.waitForTypingPause(
                        deadline: deadline, budget: budget, check: {}, now: { time },
                        idle: { time - min(time, lastKey) }, wait: { time += $0 })
                    completed = true
                    break
                } catch is NativePreparationUnavailable {}
            }
            XCTAssertEqual(completed, deadline == 8)
            if completed { XCTAssertEqual(time, lastKey + 0.55, accuracy: 0.001) }
            XCTAssertLessThanOrEqual(time, deadline - 0.15)
        }
    }

    func testRefreshCanUseUnspentPauseTimeOnceTypingHasReallyStopped() async throws {
        // Both checks share one operation. A full final stability interval
        // fits in their combined wait but not in the second slice alone.
        for (period, last) in [(0.279, 100.950), (0.081, 101.050)] {
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            var t = 100.070
            func check() async throws {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 104, budget: budget, check: {}, now: { t },
                    idle: { t - max(99.936, last - ceil(max(last - t, 0) / period) * period) }, wait: { t += $0 })
            }
            do {
                try await check()
                XCTFail("The first check overlaps typing")
            } catch is NativePreparationUnavailable {
                XCTAssertLessThanOrEqual(t, 100.82)
            }
            t += 0.067
            do { try await check() } catch is NativePreparationUnavailable {
                XCTFail("Only the first check's unused wait is needed for period \(period)")
                continue
            }
            XCTAssertGreaterThanOrEqual(t, last + 0.55)
            XCTAssertLessThanOrEqual(t, 100.070 + 1.5 + 0.067)
        }
    }

    func testRefreshNeverBorrowsDuringSustainedTypingOrSpendsTheDispatchReserve() async throws {
        for stop in [false, true] {
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            var t = 100.070
            for turn in 0...1 {
                do {
                    try await NativeKeyboardWindowHandoff.waitForTypingPause(
                        deadline: stop ? 101.58 : 104, budget: budget, check: {}, now: { t },
                        idle: {
                            let last = stop ? min(t, 100.95) : t
                            return t - max(99.936, 100.95 - ceil((100.95 - last) / 0.279) * 0.279)
                        }, wait: { t += $0 })
                    XCTFail("Insufficient silence for a switch")
                } catch is NativePreparationUnavailable {
                    // One last quiet interval may complete on the refresh.
                    // Even continuous typing cannot move this deadline.
                    let end = 100.070 + 1.5 + 0.067 + 0.55
                    XCTAssertLessThanOrEqual(t, turn == 0 ? 100.82 : end)
                }
                if turn == 0 { t += 0.067 }
            }
            if stop { XCTAssertLessThanOrEqual(t, 101.43) }
        }
    }

    func testPauseCreditDoesNotAuthorizeAChangedReceiverOrHideCancellation() async throws {
        for cancelled in [false, true] {
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            var t = 100.070
            func check() async throws {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 104, budget: budget, check: {
                        if cancelled && t >= 101.5 { throw CancellationError() }
                    }, sameReceiver: { false }, now: { t },
                    idle: { t - max(99.936, 100.95 - ceil(max(100.95 - t, 0) / 0.279) * 0.279) }, wait: { t += $0 })
            }
            do { try await check(); XCTFail("Ongoing typing") } catch is NativePreparationUnavailable {}
            t += 0.067
            do {
                try await check()
                XCTFail("A previous refusal cannot prove an editor is ready")
            } catch is NativePreparationUnavailable {
                XCTAssertFalse(cancelled)
            } catch is CancellationError {
                XCTAssertTrue(cancelled)
            }
            XCTAssertGreaterThanOrEqual(t, 101.5)
            XCTAssertLessThanOrEqual(t, 101.637)
        }
    }

    func testAProtectedEditBeforeTheSecondPollDoesNotNeedASecondQuietPeriod() async throws {
        for last in [10.73, 10.89] {
            var edits = [10.24, 10.44, last]
            var t: TimeInterval = 10
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            func check() async throws {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 13, budget: budget, check: {},
                    activity: {
                        guard let last = edits.last(where: { $0 <= t }) else { return nil }
                        edits.removeAll { $0 <= t }
                        return last
                    }, now: { t }, idle: { 4 }, wait: { t += $0 })
            }
            do { try await check(); XCTFail("An edit occurred in the first observation") }
            catch is NativePreparationUnavailable {}
            do { try await check() } catch is NativePreparationUnavailable {
                XCTFail("The last edit at \(last) has time for a full quiet interval")
                continue
            }
            XCTAssertTrue(edits.isEmpty)
            XCTAssertGreaterThanOrEqual(t, last + 0.55)
            XCTAssertLessThanOrEqual(t, 11.5)
        }
    }

    func testProtectedRefreshRejectsRenewedEditingAndCannotSpendTheDispatchReserve() async throws {
        for (last, deadline) in [(10.98, 13.0), (11.30, 13.0), (10.89, 11.52)] {
            var edits = [10.24, 10.44, 10.78, last]
            var t: TimeInterval = 10
            let budget = NativeKeyboardWindowHandoff.PauseBudget()
            for _ in 0..<2 {
                do {
                    try await NativeKeyboardWindowHandoff.waitForTypingPause(
                        deadline: deadline, budget: budget, check: {}, activity: {
                            guard let last = edits.last(where: { $0 <= t }) else { return nil }
                            edits.removeAll { $0 <= t }
                            return last
                        }, now: { t }, idle: { 4 }, wait: { t += $0 })
                    XCTFail("Not enough quiet time after the last protected edit")
                } catch is NativePreparationUnavailable {}
            }
            XCTAssertTrue(edits.isEmpty)
            XCTAssertLessThanOrEqual(t, min(deadline - 0.15, 11.5))
        }
    }

    func testAProtectedCallbackBetweenPollsCanStillSettleInTheOriginalSlice() async throws {
        for last in [10.151, 10.175, 10.198, 10.202] {
            var t: TimeInterval = 10, reported = false
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 12, check: {}, activity: {
                        guard !reported && last <= t else { return nil }
                        reported = true
                        return last
                    }, now: { t }, idle: { 3 }, wait: { t += $0 })
                XCTAssertLessThan(last, 10.2)
                XCTAssertGreaterThanOrEqual(t, last + 0.55)
            } catch is NativePreparationUnavailable {
                XCTAssertGreaterThan(last, 10.2)
            }
            XCTAssertTrue(reported)
            XCTAssertLessThanOrEqual(t, 10.75)
        }
    }

    func testARefreshCanFinishTheSameLiveProtectedObservationInsideAShortRemainder() async throws {
        var t: TimeInterval = 10.38
        // The observer on this exact field has been active since 10.05.
        // A refreshed attempt still has enough time for the remaining
        // 220 ms, but not to start a second 550 ms observation.
        try await NativeKeyboardWindowHandoff.waitForTypingPause(
            deadline: 10.89, check: {}, observingSince: 10.05, activity: { nil },
            now: { t },
            idle: { 4 }, wait: { t += $0 })
        XCTAssertGreaterThanOrEqual(t, 10.60)
        XCTAssertLessThanOrEqual(t, 10.61)
    }

    func testShortRemainderDoesNotOverrideALaterCallbackOrAChangedReceiver() async throws {
        for mode in ["new", "edit", "receiver", "cancel"] {
            var t: TimeInterval = 10.38
            do {
                try await NativeKeyboardWindowHandoff.waitForTypingPause(
                    deadline: 10.89, check: {
                        if mode == "cancel", t >= 10.6 { throw CancellationError() }
                    }, sameReceiver: { mode != "receiver" },
                    observingSince: mode == "new" ? t : 10.05,
                    activity: { mode == "edit" && t > 10.38 ? 10.41 : nil },
                    now: { t }, idle: { 4 }, wait: { t += $0 })
                XCTFail("The original observation no longer supports this handoff")
            } catch is NativePreparationUnavailable {
                XCTAssertNotEqual(mode, "cancel")
            } catch is CancellationError {
                XCTAssertEqual(mode, "cancel")
            }
            XCTAssertLessThanOrEqual(t, 10.74)
        }
    }

    func testFinishingOrCancellingTheOperationRetiresTheWindowWait() throws {
        let intent = try NativeIntent(["kind": "paste", "parameters": ["text": "Parcel"]], mode: "write")
        for cancelled in [true, false] {
            let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                     release: {}, cancelActive: {})
            op.keyboardPause = .init()
            XCTAssertNotNil(op.keyboardPause)
            if cancelled { op.stop("cancelled") } else { _ = op.finish() }
            XCTAssertNil(op.keyboardPause)
        }
    }

    func testCancellationDuringTheLastReceiverReadWinsBeforeTheLoan() async throws {
        var t: TimeInterval = 10
        var cancelled = false
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 12, check: { if cancelled { throw CancellationError() } },
                sameReceiver: { cancelled = true; return true }, activity: { nil },
                now: { t }, idle: { 3 }, wait: { t += $0 })
            XCTFail("The final receiver read observed cancellation")
        } catch is CancellationError {}
    }

    func testAKeyShortlyBeforeTheOperationCanStillBePartOfActiveEditing() async throws {
        // In the guest pair, the user typed 171 ms before the call and
        // again 259 ms into it. At 125 ms the old handoff had selected B.
        let editor = AXUIElementCreateApplication(101)
        var t: TimeInterval = 100.125
        let entry = NativeKeyboardWindowHandoff.recentTypingReceiver(
            idle: t - 99.829, focus: { editor }, control: { _ in .ordinary })
        XCTAssertNotNil(entry)
        do {
            try await NativeKeyboardWindowHandoff.waitForTypingPause(
                deadline: 104, check: {}, now: { t },
                idle: { t < 100.259 ? t - 99.829 : (t - 100.259).truncatingRemainder(dividingBy: 0.279) },
                wait: { t += $0 })
            XCTFail("The next digit is still going to A")
        } catch is NativePreparationUnavailable {
            XCTAssertGreaterThanOrEqual(t, 100.259)
            XCTAssertLessThanOrEqual(t, 100.875)
        }
    }

    func testARecentIsolatedStrokePaysOnlyForTheRemainingQuietInterval() async throws {
        var t: TimeInterval = 100
        try await NativeKeyboardWindowHandoff.waitForTypingPause(
            deadline: 103, check: {}, now: { t }, idle: { t - 99.8 }, wait: { t += $0 })
        XCTAssertEqual(t, 100.35, accuracy: 0.001)
    }
}
