// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeReceiverWaitTests: XCTestCase {
    private let editor = NativeReceiverFocusProbe.EditorState(
        value: "", selection: .init(count: 0, location: 0, length: 0))

    func testSlowReceiverReadCanPreserveTheFocusWriteButNotTheShorterWait() async throws {
        for missed in [1, 3, 8] {
            var elapsed = 0.0
            var samples = 0
            var checkedAfterMiss = false
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let result = try await wait.poll(
                unchanged: {
                    samples += 1
                    if samples == missed { return nil }
                    if samples == missed + 1 { XCTAssertTrue(checkedAfterMiss) }
                    return true
                }, editorState: { editor },
                verify: {
                    if samples == missed { checkedAfterMiss = true }
                    return false
                })
            XCTAssertTrue(checkedAfterMiss)
            XCTAssertGreaterThan(samples, missed)
            XCTAssertEqual(result.outcome, .unchanged)
            XCTAssertEqual(result.observeUntil, NativeReceiverWait.focusWindow)
        }
    }

    func testHandoffRecoversOneMissingSampleOnlyAfterCheckingTheActualRoute() async throws {
        for missing in [0, 1, 3] {
            var elapsed = 0.0
            var samples = 0
            var verified = false
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let outcome = try await wait.resume(
                until: 0.05,
                unchanged: {
                    defer { samples += 1 }
                    if samples == missing { return nil }
                    if samples == missing + 1 { XCTAssertTrue(verified) }
                    return true
                },
                verify: {
                    if samples == missing + 1 { verified = true }
                    return false
                })
            XCTAssertTrue(verified)
            XCTAssertEqual(outcome, .unchanged)
            XCTAssertEqual(elapsed, 0.05, accuracy: 0.001)
        }
    }

    func testDefiniteChangeOrRepeatedUnknownCannotPassByMatchingLater() async throws {
        for readings: [Bool?] in [[false, true], [nil, false, true], [nil, nil, true]] {
            var samples = 0
            let wait = NativeReceiverWait(now: { 1.5 }, pause: { _ in XCTFail("no time left") })
            let result = try await wait.resume(
                until: 1.0,
                unchanged: {
                    defer { samples += 1 }
                    return readings[samples]
                }, verify: { false })
            XCTAssertEqual(result, .unavailable)
            XCTAssertEqual(samples, readings.count - 1)
        }
    }

    func testUncertainReceiverStillReportsReadinessAndModalChanges() async throws {
        let wait = NativeReceiverWait(now: { 1.5 }, pause: { _ in XCTFail("no time left") })
        var calls = 0
        let outcome = try await wait.resume(
            until: 1.0,
            unchanged: {
                calls += 1
                return nil
            }, verify: { true })
        XCTAssertEqual(outcome, .ready)
        XCTAssertEqual(calls, 1)
        do {
            _ = try await wait.resume(
                until: 1.0,
                unchanged: {
                    calls += 1
                    return nil
                }, verify: { throw DriverError("sheet", code: .blockedByModal) })
            XCTFail("the sheet takes priority over a repeated sample")
        } catch let error as DriverError { XCTAssertEqual(error.code, .blockedByModal) }
        XCTAssertEqual(calls, 2)
    }

    func testResponsiveFocusCountsTheInitialChecksAndDoesNotRepeatTheWaitOnHandoff() async throws {
        for cost in [0.004, 0.040, 0.084] {
            var elapsed = 0.0
            var checks = 0
            var samples = [Int]()
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let result = try await wait.poll(
                unchanged: { true },
                editorState: {
                    samples.append(checks)
                    return editor
                }
            ) {
                checks += 1
                elapsed += cost
                return false
            }
            XCTAssertEqual(samples, [1, 3])
            XCTAssertEqual(result.outcome, .unchanged)
            XCTAssertEqual(result.observeUntil, 0.18, accuracy: 0.001)
            XCTAssertGreaterThanOrEqual(elapsed, result.observeUntil)
            XCTAssertLessThan(elapsed, 0.3)
            let paid = elapsed
            let next = try await wait.resume(until: result.observeUntil, unchanged: { true }, verify: { false })
            XCTAssertEqual(next, .unchanged)
            XCTAssertEqual(elapsed, paid)
        }
    }

    func testOrdinaryPreparationDoesNotShortenTheProtectionForALateEffect() async throws {
        for cost in [0.004, 0.040, 0.065] {
            var elapsed = 0.0
            var validations = 0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let result = try await wait.poll(unchanged: {
                elapsed += 0.001
                return true
            }) {
                validations += 1
                elapsed += cost
                return false
            }
            XCTAssertEqual(result.outcome, .unchanged)
            XCTAssertLessThanOrEqual(validations, 4)
            XCTAssertEqual(result.observeUntil, NativeReceiverWait.focusWindow)
            let late = try await wait.resume(
                until: result.observeUntil, unchanged: { elapsed < 1.20 }, verify: { elapsed >= 1.20 })
            XCTAssertEqual(late, .ready)
        }
    }

    func testShortWaitRechecksFocusAndModalEvenWhenTheOldReceiverLooksUnchanged() async throws {
        for sheet in [false, true] {
            var elapsed = 0.0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            do {
                let result = try await wait.poll(unchanged: { sheet || elapsed < 0.09 }, editorState: { editor }) {
                    if sheet && elapsed >= 0.15 { throw DriverError("sheet", code: .blockedByModal) }
                    return !sheet && elapsed >= 0.09
                }
                XCTAssertFalse(sheet)
                XCTAssertEqual(result.outcome, .ready)
                XCTAssertLessThan(elapsed, 0.18)
            } catch let error as DriverError {
                XCTAssertTrue(sheet)
                XCTAssertEqual(error.code, .blockedByModal)
            }
        }
    }

    func testLosingShortcutEvidenceDuringTheWaitAllowsTheOriginalSetterToFinish() async throws {
        var elapsed = 0.0
        let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
        let result = try await wait.poll(
            unchanged: { elapsed < 0.26 }, editorState: { elapsed < 0.15 ? editor : nil }, verify: { elapsed >= 0.26 })
        XCTAssertEqual(result.outcome, .ready)
        XCTAssertGreaterThanOrEqual(elapsed, 0.26)
    }

    func testSlowOrMissingEvidenceKeepsPollingAndCanRecoverInTheOriginalRoute() async throws {
        for slow in [false, true] {
            var elapsed = 0.0
            var checks = 0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let result = try await wait.poll(
                unchanged: { slow || elapsed < 0.08 },
                editorState: {
                    XCTAssertFalse(slow)
                    return editor
                }
            ) {
                checks += 1
                if checks == 1 && slow { elapsed += 0.11 }
                return elapsed >= 0.26
            }
            XCTAssertEqual(result.outcome, .ready)
            XCTAssertGreaterThan(checks, 2)
        }
    }

    func testSlowFinalCheckDoesNotAdvanceToAnotherEffect() async throws {
        var elapsed = 0.0
        var checks = 0
        let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
        let result = try await wait.poll(unchanged: { elapsed < 0.42 }, editorState: { editor }) {
            checks += 1
            if checks == 3 { elapsed += 0.13 }
            return elapsed >= 0.42
        }
        XCTAssertEqual(result.outcome, .ready)
        XCTAssertGreaterThan(checks, 3)
    }

    func testCancellationInsideShortObservationDoesNotAuthorizeFallback() async throws {
        var elapsed = 0.0
        let wait = NativeReceiverWait(
            now: { elapsed },
            pause: { delay in
                elapsed += delay
                if elapsed >= 0.06 { throw CancellationError() }
            })
        do {
            _ = try await wait.poll(unchanged: { true }, editorState: { editor }, verify: { false })
            XCTFail("a cancelled operation cannot advance to another route")
        } catch is CancellationError {}
    }

    func testPressStillReportsALateSheetAfterAnExpeditedSetter() async throws {
        var elapsed = 0.0
        let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
        let setter = try await wait.poll(unchanged: { true }, editorState: { editor }, verify: { false })
        XCTAssertEqual(setter.outcome, .unchanged)
        let sent = elapsed
        let press = try await wait.poll(unchanged: { true }, verify: { false })
        XCTAssertEqual(press.observeUntil, sent + NativeReceiverWait.focusWindow)
        let initial = try await wait.observeHandoff(until: press.observeUntil, unchanged: { true }, verify: { false })
        XCTAssertEqual(initial, .unchanged)
        do {
            _ = try await wait.resume(
                until: sent + NativeReceiverWait.pressWindow, unchanged: { elapsed < sent + 1.5 },
                verify: {
                    if elapsed >= sent + 1.5 { throw DriverError("sheet", code: .blockedByModal) }
                    return false
                })
            XCTFail("the sheet must be reported before any pointer fallback")
        } catch let error as DriverError { XCTAssertEqual(error.code, .blockedByModal) }
    }

    func testLateFocusDuringSavedValidationTimeRequiresRealReadiness() async throws {
        var elapsed = 0.0
        var events = [String]()
        let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
        let result = try await wait.poll(unchanged: {
            events.append("probe")
            return elapsed < 0.61
        }) {
            events.append("verify")
            elapsed += 0.04
            return elapsed >= 0.61
        }
        XCTAssertEqual(result.outcome, .ready)
        XCTAssertTrue(events.contains("probe"))
        XCTAssertEqual(events.first, "verify")
        XCTAssertEqual(events.last, "verify")
    }

    func testMissingOrChangedFactsRestoreOriginalChecksAndCannotAuthorizeAnotherEffect() async throws {
        var probes = 0
        var checks = 0
        let wait = NativeReceiverWait(pause: { _ in })
        let result = try await wait.poll(unchanged: {
            probes += 1
            return false
        }) {
            checks += 1
            return false
        }
        XCTAssertEqual(result.outcome, .unavailable)
        XCTAssertEqual(checks, 12)
        XCTAssertEqual(probes, 1)
    }

    func testImmediateSuccessNeverPaysForSupplementalReads() async throws {
        let wait = NativeReceiverWait(pause: { _ in XCTFail("already ready") })
        let result = try await wait.poll(unchanged: {
            XCTFail("already ready")
            return true
        }) { true }
        XCTAssertEqual(result.outcome, .ready)
    }

    func testSlowSetterCanStillArriveDuringTheNextRoutesObservationWindow() async throws {
        for arrival in [0.65, 0.9, 1.15, 1.25] {
            var elapsed = 0.0
            var confirmations = 0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let initial = try await wait.poll(unchanged: { elapsed < arrival }) {
                elapsed += 0.012
                return elapsed >= arrival
            }
            XCTAssertEqual(initial.outcome, .unchanged)
            let outcome = try await wait.observeHandoff(
                until: NativeReceiverWait.focusWindow, unchanged: { elapsed < arrival }
            ) {
                confirmations += 1
                return elapsed >= arrival
            }
            XCTAssertEqual(outcome, .ready)
            XCTAssertEqual(confirmations, 1)
            XCTAssertLessThan(elapsed - arrival, 0.026)
        }
    }

    func testNoExtraDelayAfterALongFirstWaitAndNoPressWithInsufficientTime() async throws {
        let uptime = ProcessInfo.processInfo.systemUptime
        let wait = NativeReceiverWait(now: { uptime }, pause: { _ in XCTFail("no spare wait") })
        let settled = try await wait.observeHandoff(until: uptime - 0.75, unchanged: { true }, verify: { false })
        XCTAssertEqual(settled, .unchanged)
        let exhausted = try await RequestDiagnostics.$deadline.withValue(uptime + 0.25) {
            try await wait.observeHandoff(until: uptime + 1.25, unchanged: { true }, verify: { false })
        }
        XCTAssertEqual(exhausted, .unavailable)
    }

    func testProbeCancellationDoesNotAdvanceAnotherRoute() async throws {
        let wait = NativeReceiverWait(pause: { _ in })
        var checks = 0
        do {
            _ = try await wait.poll(unchanged: { throw CancellationError() }) {
                checks += 1
                return false
            }
            XCTFail("a cancelled wait cannot offer another preparation")
        } catch is CancellationError { XCTAssertEqual(checks, 1) }
    }

    func testMidWaitBoundaryFailureSurvivesStableNegativeSignals() async throws {
        var checks = 0
        let wait = NativeReceiverWait(pause: { _ in })
        do {
            _ = try await wait.poll(unchanged: { true }) {
                checks += 1
                if checks == 3 { throw DriverError("a new sheet", code: .blockedByModal) }
                return false
            }
            XCTFail("a modal should interrupt the wait")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .blockedByModal)
            XCTAssertEqual(checks, 3)
        }
    }
}
