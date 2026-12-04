// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

@MainActor
private final class TestSharingStream: WindowSharingStream {
    private var startWaiter: CheckedContinuation<Void, Never>?
    private var startedWaiter: CheckedContinuation<Void, Never>?
    private var stopWaiter: CheckedContinuation<Void, Never>?
    private var stoppingWaiter: CheckedContinuation<Void, Never>?
    private(set) var isStarting = false
    var holdStart = false
    var holdStop = false
    var startError: Error?
    var stopError: Error?
    var requireUncancelledStop = false
    var onStop: (@MainActor () async -> Void)?
    private(set) var stopCalls = 0
    private(set) var running = false

    func startCapture() async throws {
        isStarting = true
        if holdStart {
            await withCheckedContinuation { continuation in
                startWaiter = continuation
                startedWaiter?.resume()
                startedWaiter = nil
            }
        }
        isStarting = false
        if let startError { throw startError }
        running = true
    }

    func waitUntilStartSuspends() async {
        if startWaiter != nil { return }
        await withCheckedContinuation { startedWaiter = $0 }
    }

    func completeStart() {
        let continuation = startWaiter
        startWaiter = nil
        continuation?.resume()
    }

    func stopCapture() async throws {
        stopCalls += 1
        if requireUncancelledStop { try Task.checkCancellation() }
        if holdStop {
            await withCheckedContinuation { continuation in
                stopWaiter = continuation
                stoppingWaiter?.resume()
                stoppingWaiter = nil
            }
        }
        await onStop?()
        if let stopError { throw stopError }
        if isStarting {
            throw NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.attemptToStopStreamState.rawValue)
        }
        running = false
    }

    func waitUntilStopSuspends() async {
        if stopWaiter != nil { return }
        await withCheckedContinuation { stoppingWaiter = $0 }
    }

    func completeStop() {
        let continuation = stopWaiter
        stopWaiter = nil
        continuation?.resume()
    }
}

final class WindowSharingTests: XCTestCase {
    private static var userStopped: NSError {
        NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
    }

    private static var interrupted: NSError {
        NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.failedApplicationConnectionInterrupted.rawValue)
    }

    private enum CaptureFailure: Error { case pixels, finalValidation, stop }

    @MainActor func testFirstImageFailureDrainsSharingStartedByThatCall() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        let (started, ready) = AsyncStream<Void>.makeStream()

        do {
            let _: Int = try await sharing.withCapture {
                try await WindowCaptureJoin.run(check: {}, include: {
                    try await sharing.start(stream, in: 501, owner: .current)
                    ready.yield(())
                    ready.finish()
                }, pixels: {
                    for await _ in started { break }
                    throw CaptureFailure.pixels
                })
            }
            XCTFail("the pixel error must remain the capture result")
        } catch CaptureFailure.pixels {}
        XCTAssertFalse(stream.running)
        XCTAssertEqual(stream.stopCalls, 1)
    }

    @MainActor func testFinalCaptureValidationFailureDrainsOnlyNewSharing() async throws {
        let sharing = WindowSharing()
        let healthy = TestSharingStream(), failed = TestSharingStream()
        try await sharing.withCapture {
            try await sharing.start(healthy, in: 501, owner: .current)
        }

        do {
            try await sharing.withCapture {
                try await sharing.start(failed, in: 502, owner: .current)
                throw CaptureFailure.finalValidation
            }
            XCTFail("the validation error must remain the capture result")
        } catch CaptureFailure.finalValidation {}
        XCTAssertTrue(healthy.running)
        XCTAssertEqual(healthy.stopCalls, 0)
        XCTAssertFalse(failed.running)
        XCTAssertEqual(failed.stopCalls, 1)
        await sharing.stop()
    }

    @MainActor func testInterruptedCaptureStreamRepeatsOnlyTheOriginalWindowCapture() async throws {
        let sharing = WindowSharing()
        let first = TestSharingStream(), replacement = TestSharingStream(), unrelated = TestSharingStream()
        try await sharing.start(unrelated, in: 502, owner: .current)
        var attempts = 0
        var scopeRechecks = 0
        let pixels = try await sharing.withCapture {
            try await WindowCaptureRetry.run(
                maximumAttempts: 2,
                check: sharing.checkAvailable,
                validateOriginalScope: { scopeRechecks += 1 },
                permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
            ) {
                attempts += 1
                let interrupted = attempts == 1
                let stream = interrupted ? first : replacement
                let (started, ready) = AsyncStream<Void>.makeStream()
                let pixels = try await WindowCaptureJoin.run(check: sharing.checkAvailable, include: {
                    try await sharing.start(stream, in: 501, owner: .current)
                    ready.yield(())
                    ready.finish()
                }, pixels: {
                    for await _ in started { break }
                    if interrupted { await sharing.streamStopped(stream, with: Self.interrupted) }
                    return interrupted ? "first image" : "fresh image"
                })
                try sharing.validateCaptureStream(for: 501)
                return pixels
            }
        }
        XCTAssertEqual(pixels, "fresh image")
        XCTAssertEqual(attempts, 2)
        XCTAssertEqual(scopeRechecks, 1)
        XCTAssertTrue(replacement.running)
        XCTAssertTrue(unrelated.running)
        XCTAssertEqual(first.stopCalls, 0)
        await sharing.stop()
    }

    @MainActor func testTransientStartCompletionRevalidatesTheOriginalWindowAndCapturesFreshPixels() async throws {
        let sharing = WindowSharing()
        let first = TestSharingStream(), replacement = TestSharingStream(), unrelated = TestSharingStream()
        first.holdStart = true
        first.startError = Self.interrupted
        try await sharing.start(unrelated, in: 502, owner: .current)
        var attempts = 0
        var scopeRechecks = 0
        let pixels = try await sharing.withCapture {
            try await WindowCaptureRetry.run(
                maximumAttempts: 2,
                check: sharing.checkAvailable,
                validateOriginalScope: { scopeRechecks += 1 },
                permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
            ) {
                attempts += 1
                let initial = attempts == 1
                let stream = initial ? first : replacement
                let pixels = try await WindowCaptureJoin.run(check: sharing.checkAvailable, include: {
                    try await sharing.start(stream, in: 501, owner: .current)
                }, pixels: {
                    if initial {
                        await first.waitUntilStartSuspends()
                        first.completeStart()
                    }
                    return initial ? "first image" : "fresh image"
                })
                try sharing.validateCaptureStream(for: 501)
                return pixels
            }
        }
        XCTAssertEqual(pixels, "fresh image")
        XCTAssertEqual(attempts, 2)
        XCTAssertEqual(scopeRechecks, 1)
        XCTAssertFalse(first.running)
        XCTAssertEqual(first.stopCalls, 0)
        XCTAssertTrue(replacement.running)
        XCTAssertTrue(unrelated.running)
        XCTAssertEqual(unrelated.stopCalls, 0)
        await sharing.stop()
        XCTAssertEqual(replacement.stopCalls, 1)
        XCTAssertEqual(unrelated.stopCalls, 1)
    }

    @MainActor func testStartCompletionDoesNotRepeatWithoutOriginalScopeAfterRefusalOrAfterUserStop() async throws {
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        let cases: [(NSError, Bool, FailureCode)] = [
            (Self.interrupted, false, .observationIncomplete),
            (denied, true, .desktopUnavailable),
            (Self.userStopped, true, .desktopUnavailable)
        ]
        for (startError, originalKnown, expected) in cases {
            let sharing = WindowSharing()
            let stream = TestSharingStream()
            stream.startError = startError
            var notices = 0
            sharing.onUserStop = { notices += 1 }
            var attempts = 0
            do {
                try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: sharing.checkAvailable,
                    validateOriginalScope: { XCTFail("this startup failure cannot refresh the original scope") },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: originalKnown) }
                ) {
                    attempts += 1
                    try await sharing.start(stream, in: 501, owner: .current)
                }
                XCTFail("the capture started despite its terminal startup result")
            } catch {
                XCTAssertEqual((error as? ClassifiedFailure)?.code, expected)
            }
            XCTAssertEqual(attempts, 1)
            XCTAssertEqual(notices, startError == Self.userStopped ? 1 : 0)
            XCTAssertFalse(stream.running)
            XCTAssertEqual(stream.stopCalls, 0)
            await sharing.stop()
        }
    }

    @MainActor func testNativeRefusalIsPreservedWhenOnlyTheImageBudgetExpires() async throws {
        enum Cutoff: CaseIterable { case collection, deadline, cancelled, transient }
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        for cutoff in Cutoff.allCases {
            var attempts = 0
            do {
                try await WindowCaptureRetry.run(
                    maximumAttempts: 2,
                    check: {
                        guard attempts > 0 else { return }
                        switch cutoff {
                        case .collection, .transient: throw ObservationBudgetExceeded()
                        case .deadline: throw RequestDeadlineExceeded()
                        case .cancelled: throw CancellationError()
                        }
                    },
                    validateOriginalScope: { XCTFail("a native refusal cannot refresh the original scope") },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
                ) {
                    attempts += 1
                    if cutoff == .transient { throw Self.interrupted }
                    throw denied
                }
                XCTFail("a refused capture cannot deliver an image")
            } catch {
                switch cutoff {
                case .collection:
                    XCTAssertEqual((error as? WindowCaptureRefused)?.code, .desktopUnavailable)
                    XCTAssertEqual((error as? WindowCaptureRefused)?.description, denied.localizedDescription)
                case .deadline: XCTAssertTrue(error is RequestDeadlineExceeded)
                case .cancelled: XCTAssertTrue(error is CancellationError)
                case .transient: XCTAssertTrue(error is ObservationBudgetExceeded)
                }
            }
            XCTAssertEqual(attempts, 1)
        }
    }

    @MainActor func testPairedCapturePrefersRefusalOverAnImageCutoffOnly() async throws {
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        let siblings: [Error] = [ObservationBudgetExceeded(), RequestDeadlineExceeded(), CancellationError(), CaptureFailure.pixels]
        for sibling in siblings {
            let pending = TestSharingStream()
            pending.holdStart = true
            pending.startError = denied
            do {
                let _: String = try await WindowCaptureJoin.run(check: {}, include: {
                    try await withTaskCancellationHandler {
                        try await pending.startCapture()
                    } onCancel: {
                        Task { @MainActor in pending.completeStart() }
                    }
                }, pixels: {
                    await pending.waitUntilStartSuspends()
                    throw sibling
                })
                XCTFail("the attempt cannot publish after a sibling failure")
            } catch {
                if sibling is ObservationBudgetExceeded {
                    XCTAssertEqual(WindowCaptureRefused.systemResponse(error)?.description, denied.localizedDescription)
                } else {
                    XCTAssertEqual(String(describing: error), String(describing: sibling))
                }
            }
            XCTAssertFalse(pending.running)
        }
    }

    @MainActor func testPairedCaptureDoesNotStartReplacementAfterRefusalDuringRetirement() async throws {
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        for refusesPixels in [true, false] {
            let sharing = WindowSharing()
            let previous = TestSharingStream(), replacement = TestSharingStream()
            try await previous.startCapture()
            previous.holdStop = true
            do {
                let image = try await WindowCaptureRetry.run(
                    maximumAttempts: 1, check: RequestDiagnostics.checkObservationBudget,
                    validateOriginalScope: {}, permits: { _ in false }, sharing: sharing
                ) {
                    try await WindowCaptureJoin.run(check: RequestDiagnostics.checkObservationBudget, include: {
                        // The native stop can finish normally after the attempt is cancelled.
                        try await withTaskCancellationHandler {
                            try await previous.stopCapture()
                        } onCancel: {
                            Task { @MainActor in previous.completeStop() }
                        }
                        try await sharing.start(replacement, in: 501, owner: .current)
                    }, pixels: {
                        await previous.waitUntilStopSuspends()
                        if refusesPixels { throw denied }
                        previous.completeStop()
                        return "pixels"
                    })
                }
                XCTAssertFalse(refusesPixels, "a refused capture cannot return pixels")
                XCTAssertEqual(image, "pixels")
            } catch {
                guard refusesPixels else { throw error }
                let refusal = error as? WindowCaptureRefused
                XCTAssertEqual(refusal?.code, .desktopUnavailable)
                XCTAssertEqual(refusal?.description, denied.localizedDescription)
            }
            XCTAssertFalse(previous.running)
            XCTAssertEqual(previous.stopCalls, 1)
            XCTAssertEqual(replacement.running, !refusesPixels)
            XCTAssertEqual(replacement.stopCalls, 0, "refusal must not start a stream that then needs rollback")
            await sharing.stop()
        }
    }

    @MainActor func testDelegateRefusalRemainsTerminalWhenStartCompletionArrivesLater() async throws {
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        for completionError in [Self.interrupted, nil] {
            let sharing = WindowSharing()
            let pending = TestSharingStream(), replacement = TestSharingStream()
            pending.holdStart = true
            pending.startError = completionError
            var attempts = 0
            var scopeRechecks = 0
            do {
                let _: String = try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: sharing.checkAvailable,
                    validateOriginalScope: { scopeRechecks += 1 },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) },
                    sharing: sharing
                ) {
                    attempts += 1
                    let original = attempts == 1
                    return try await WindowCaptureJoin.run(check: sharing.checkAvailable, include: {
                        try await sharing.start(original ? pending : replacement, in: 501, owner: .current)
                    }, pixels: {
                        if original {
                            await pending.waitUntilStartSuspends()
                            await sharing.streamStopped(pending, with: denied)
                            pending.completeStart()
                        }
                        return original ? "first pixels" : "replacement pixels"
                    })
                }
                XCTFail("a delegate refusal must prevent both delivery and retry")
            } catch {
                let failure = error as? WindowCaptureRefused
                XCTAssertEqual(failure?.code, .desktopUnavailable)
                XCTAssertEqual(failure?.description, denied.localizedDescription)
            }
            XCTAssertEqual(attempts, 1)
            XCTAssertEqual(scopeRechecks, 0)
            XCTAssertFalse(replacement.running)
            XCTAssertFalse(pending.running)
            XCTAssertEqual(pending.stopCalls, completionError == nil ? 1 : 0)
            XCTAssertNoThrow(try sharing.checkAvailable())
            await sharing.stop()
        }
    }

    @MainActor func testFailedStartupReceivesItsOwnDelegateOnlyUntilTheCaptureAttemptDrains() async throws {
        enum Scenario: CaseIterable { case refused, stopped, interrupted, staleStop }
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        for scenario in Scenario.allCases {
            let sharing = WindowSharing()
            let original = TestSharingStream(), pixelRequest = TestSharingStream(), replacement = TestSharingStream()
            original.startError = Self.interrupted
            pixelRequest.holdStart = true
            let response = scenario == .refused ? denied : scenario == .interrupted ? Self.interrupted : Self.userStopped
            var attempts = 0
            var rechecks = 0
            var userStops = 0
            sharing.onUserStop = { userStops += 1 }
            let shouldRetry = scenario == .interrupted || scenario == .staleStop
            do {
                let pixels = try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: sharing.checkAvailable,
                    validateOriginalScope: { rechecks += 1 },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) },
                    sharing: sharing
                ) {
                    attempts += 1
                    if attempts == 2 {
                        if scenario == .staleStop { await sharing.streamStopped(original, with: response) }
                        try await sharing.start(replacement, in: 501, owner: .current)
                        return "replacement pixels"
                    }
                    return try await WindowCaptureJoin.run(check: sharing.checkAvailable, include: {
                        await pixelRequest.waitUntilStartSuspends()
                        try await sharing.start(original, in: 501, owner: .current)
                    }, pixels: {
                        try await withTaskCancellationHandler {
                            try await pixelRequest.startCapture()
                        } onCancel: {
                            Task { @MainActor in
                                if scenario != .staleStop { await sharing.streamStopped(original, with: response) }
                                pixelRequest.completeStart()
                            }
                        }
                        return "first pixels"
                    })
                }
                XCTAssertTrue(shouldRetry, "must not deliver pixels after \(scenario)")
                XCTAssertEqual(pixels, "replacement pixels")
            } catch {
                if shouldRetry { XCTFail("failed startup should still retry: \(error)") }
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .desktopUnavailable)
                if scenario == .refused { XCTAssertEqual((error as? WindowCaptureRefused)?.description, denied.localizedDescription) }
            }
            XCTAssertEqual(attempts, shouldRetry ? 2 : 1)
            XCTAssertEqual(rechecks, shouldRetry ? 1 : 0)
            XCTAssertEqual(userStops, scenario == .stopped ? 1 : 0)
            XCTAssertEqual(original.stopCalls, 0)
            XCTAssertEqual(replacement.running, shouldRetry)
            await sharing.stop()
        }
    }

    @MainActor func testRefusalDuringRollbackIsPreservedOverCollectionFailure() async throws {
        enum Scenario: CaseIterable {
            case refused, imageCutoff, interrupted, unrelatedRefusal, terminal, cancelled
        }
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        for scenario in Scenario.allCases {
            let sharing = WindowSharing()
            let original = TestSharingStream(), unrelated = TestSharingStream(), replacement = TestSharingStream()
            try await sharing.start(unrelated, in: 502, owner: .current)
            original.onStop = { [weak sharing, weak original, weak unrelated] in
                guard let sharing, let stream = scenario == .unrelatedRefusal ? unrelated : original else { return }
                let response = scenario == .interrupted ? Self.interrupted : denied
                await sharing.streamStopped(stream, with: response)
            }
            var attempts = 0
            var scopeRechecks = 0
            let capture = Task { @MainActor in
                try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: {
                        try Task.checkCancellation()
                        try sharing.checkAvailable()
                    }, validateOriginalScope: { scopeRechecks += 1 },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) },
                    sharing: sharing
                ) {
                    attempts += 1
                    if attempts == 2 {
                        try await sharing.start(replacement, in: 501, owner: .current)
                        return "replacement pixels"
                    }
                    try await sharing.start(original, in: 501, owner: .current)
                    if scenario == .imageCutoff { throw ObservationBudgetExceeded() }
                    if scenario == .terminal { throw CaptureFailure.pixels }
                    if scenario == .cancelled { withUnsafeCurrentTask { $0?.cancel() } }
                    throw Self.interrupted
                }
            }
            let shouldRetry = scenario == .interrupted || scenario == .unrelatedRefusal
            do {
                let pixels = try await capture.value
                XCTAssertTrue(shouldRetry, "must not deliver a new frame after \(scenario)")
                XCTAssertEqual(pixels, "replacement pixels")
            } catch {
                switch scenario {
                case .refused, .imageCutoff:
                    let refusal = error as? WindowCaptureRefused
                    XCTAssertEqual(refusal?.code, .desktopUnavailable)
                    XCTAssertEqual(refusal?.description, denied.localizedDescription)
                case .interrupted, .unrelatedRefusal:
                    XCTFail("the original transient error must still be eligible to retry: \(error)")
                case .terminal:
                    XCTAssertEqual(error as? CaptureFailure, .pixels)
                case .cancelled:
                    XCTAssertTrue(error is CancellationError)
                }
            }
            XCTAssertEqual(attempts, shouldRetry ? 2 : 1)
            XCTAssertEqual(scopeRechecks, shouldRetry ? 1 : 0)
            XCTAssertEqual(original.stopCalls, 1)
            XCTAssertEqual(replacement.running, shouldRetry)
            await sharing.stop()
        }
    }

    @MainActor func testPairedCaptureDrainsAndKeepsAnExplicitRefusalAfterTheFirstTransientFailure() async throws {
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        for refusalFromSharing in [true, false] {
            let sharing = WindowSharing()
            let refusal = TestSharingStream(), interrupted = TestSharingStream(), replacement = TestSharingStream()
            refusal.holdStart = true
            refusal.startError = denied
            interrupted.startError = Self.interrupted
            var attempts = 0
            var rechecks = 0
            do {
                let _: String = try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: sharing.checkAvailable,
                    validateOriginalScope: { rechecks += 1 },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) },
                    sharing: sharing
                ) {
                    attempts += 1
                    let firstAttempt = attempts == 1
                    return try await WindowCaptureJoin.run(check: sharing.checkAvailable, include: {
                        if !firstAttempt {
                            try await sharing.start(replacement, in: 501, owner: .current)
                        } else if refusalFromSharing {
                            try await withTaskCancellationHandler {
                                try await sharing.start(refusal, in: 501, owner: .current)
                            } onCancel: {
                                Task { @MainActor in refusal.completeStart() }
                            }
                        } else {
                            await refusal.waitUntilStartSuspends()
                            try await sharing.start(interrupted, in: 501, owner: .current)
                        }
                    }, pixels: {
                        if !firstAttempt { return "replacement image" }
                        if refusalFromSharing {
                            await refusal.waitUntilStartSuspends()
                            throw Self.interrupted
                        }
                        try await withTaskCancellationHandler {
                            try await refusal.startCapture()
                        } onCancel: {
                            Task { @MainActor in refusal.completeStart() }
                        }
                        return "original image"
                    })
                }
                XCTFail("a declined capture must not be requested again")
            } catch {
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .desktopUnavailable)
            }
            XCTAssertEqual(attempts, 1)
            XCTAssertEqual(rechecks, 0)
            XCTAssertFalse(refusal.running)
            XCTAssertFalse(replacement.running)
            XCTAssertNoThrow(try sharing.checkAvailable())
            await sharing.stop()
        }
    }

    @MainActor func testPairedTransientCaptureStillRetriesAfterItsSiblingCancels() async throws {
        let pending = TestSharingStream()
        pending.holdStart = true
        pending.startError = CancellationError()
        var attempts = 0
        var rechecks = 0
        let image = try await WindowCaptureRetry.run(
            maximumAttempts: 2, check: { try Task.checkCancellation() },
            validateOriginalScope: { rechecks += 1 },
            permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
        ) {
            attempts += 1
            if attempts == 2 { return "fresh image" }
            return try await WindowCaptureJoin.run(check: {}, include: {
                try await withTaskCancellationHandler {
                    try await pending.startCapture()
                } onCancel: {
                    Task { @MainActor in pending.completeStart() }
                }
            }, pixels: {
                await pending.waitUntilStartSuspends()
                throw Self.interrupted
            })
        }
        XCTAssertEqual(image, "fresh image")
        XCTAssertEqual(attempts, 2)
        XCTAssertEqual(rechecks, 1)
        XCTAssertFalse(pending.running)
    }

    @MainActor func testCaptureStreamProofIsLocalToAClaimedWindowAndIncludesReusedStreams() async throws {
        let sharing = WindowSharing()
        let original = TestSharingStream(), unrelated = TestSharingStream()
        let owner = try XCTUnwrap(([NSRunningApplication.current] + NSWorkspace.shared.runningApplications).first {
            $0.processIdentifier > 0 && !$0.isTerminated
        })
        try await sharing.withCapture {
            try await sharing.start(original, in: 501, owner: owner)
        }
        try await sharing.start(unrelated, in: 502, owner: owner)

        do {
            try await sharing.withCapture {
                XCTAssertTrue(try sharing.reuseStartedStream(in: 501, owner: owner))
                await sharing.streamStopped(unrelated, with: Self.interrupted)
                try sharing.validateCaptureStream(for: 501)
                let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
                await sharing.streamStopped(original, with: denied)
                try sharing.validateCaptureStream(for: 501)
            }
            XCTFail("a gone shared stream cannot fulfill this window's capture")
        } catch {
            XCTAssertEqual((error as? WindowCaptureRefused)?.code, .desktopUnavailable)
            XCTAssertFalse(WindowCaptureRetry.permits(error, originalWindowKnown: true))
        }

        // The independent screenshot diagnostic does not start or reuse a stream.
        try await sharing.withCapture { try sharing.validateCaptureStream(for: 501) }
        XCTAssertEqual(original.stopCalls, 0)
        XCTAssertEqual(unrelated.stopCalls, 0)
    }

    @MainActor func testCaptureCommitRechecksTheStreamAfterTheAttemptReturnsItsPixels() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        do {
            let _: String = try await sharing.withCapture {
                try await sharing.start(stream, in: 501, owner: .current)
                try sharing.validateCaptureStream(for: 501)
                await sharing.streamStopped(stream, with: Self.interrupted)
                return "settled pixels"
            }
            XCTFail("late stream loss must prevent image delivery")
        } catch {
            XCTAssertEqual((error as? WindowCapturePending)?.code, .observationIncomplete)
        }
        XCTAssertEqual(stream.stopCalls, 0)
    }

    @MainActor func testLateTransientSharingFailureReacquiresOnlyTheOriginalWindowBeforeDelivery() async throws {
        enum Scenario: CaseIterable { case transient, unknownWindow, endedWindow, refused, stopped }
        for scenario in Scenario.allCases {
            let sharing = WindowSharing()
            let first = TestSharingStream(), replacement = TestSharingStream(), unrelated = TestSharingStream()
            let id: CGWindowID = 501
            let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
            let stopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
            try await sharing.start(unrelated, in: 502, owner: .current)
            var attempts = [CGWindowID](), originalChecks = [CGWindowID](), delivered = [String]()
            do {
                let image = try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: sharing.checkAvailable,
                    validateOriginalScope: {
                        originalChecks.append(id)
                        if scenario == .endedWindow { throw ObservationChanged("the exact window ended") }
                    }, permits: { WindowCaptureRetry.permits($0, originalWindowKnown: scenario != .unknownWindow) },
                    sharing: sharing
                ) {
                    attempts.append(id)
                    let stream = attempts.count == 1 ? first : replacement
                    let frame = try await WindowCaptureJoin.run(check: sharing.checkAvailable, include: {
                        try await sharing.start(stream, in: id, owner: .current)
                    }, pixels: { stream === first ? "old pixels" : "fresh pixels" })
                    try sharing.validateCaptureStream(for: id)
                    if stream === first {
                        let error = scenario == .refused ? denied : scenario == .stopped ? stopped : Self.interrupted
                        await sharing.streamStopped(first, with: error)
                    }
                    return frame
                }
                delivered.append(image)
                XCTAssertEqual(scenario, .transient)
            } catch {
                switch scenario {
                case .transient: XCTFail("the late transient error escaped the original window's retry: \(error)")
                case .unknownWindow: XCTAssertTrue(error is WindowCapturePending)
                case .endedWindow: XCTAssertEqual((error as? ObservationChanged)?.code, .staleTarget)
                case .refused: XCTAssertEqual((error as? WindowCaptureRefused)?.code, .desktopUnavailable)
                case .stopped: XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
                }
            }
            XCTAssertEqual(attempts, scenario == .transient ? [id, id] : [id])
            XCTAssertEqual(originalChecks, [.transient, .endedWindow].contains(scenario) ? [id] : [])
            XCTAssertEqual(delivered, scenario == .transient ? ["fresh pixels"] : [])
            XCTAssertEqual(first.stopCalls, 0)
            if scenario != .stopped { XCTAssertTrue(unrelated.running) }
            if scenario == .transient { XCTAssertTrue(replacement.running) }
            await sharing.stop()
            XCTAssertEqual(unrelated.stopCalls, 1)
            XCTAssertEqual(replacement.stopCalls, scenario == .transient ? 1 : 0)
        }
    }

    @MainActor func testTerminatedOwnerCannotCommitACapturedImageBeforeTheStreamCallback() async throws {
        let original = try XCTUnwrap(([NSRunningApplication.current] + NSWorkspace.shared.runningApplications).first {
            $0.processIdentifier > 0 && !$0.isTerminated
        })
        var terminated = false
        let sharing = WindowSharing(ownerTerminated: { owner in
            XCTAssertTrue(owner === original)
            return terminated
        })
        let stream = TestSharingStream()
        do {
            let _: String = try await sharing.withCapture {
                try await sharing.start(stream, in: 501, owner: original)
                try sharing.validateCaptureStream(for: 501)
                terminated = true
                return "pixels from the original owner"
            }
            XCTFail("authoritatively ended owner must not commit a pending image")
        } catch {
            XCTAssertEqual((error as? ObservationChanged)?.code, .staleTarget)
        }
        XCTAssertFalse(stream.running)
        XCTAssertEqual(stream.stopCalls, 1)

        let image = try await sharing.withCapture { "one-shot image without a sharing claim" }
        XCTAssertEqual(image, "one-shot image without a sharing claim")
    }

    @MainActor func testCancelledCaptureDrainsItsStreamEvenWhenStopChecksCancellation() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        stream.requireUncancelledStop = true
        let (started, ready) = AsyncStream<Void>.makeStream()
        let capture = Task { @MainActor in
            try await sharing.withCapture {
                try await sharing.start(stream, in: 501, owner: .current)
                ready.yield(())
                ready.finish()
                try await Task.sleep(for: .seconds(10))
            }
        }
        for await _ in started { break }
        capture.cancel()
        do {
            try await capture.value
            XCTFail("the capture cancellation must be returned")
        } catch is CancellationError {}
        XCTAssertFalse(stream.running)
        XCTAssertEqual(stream.stopCalls, 1)
    }

    @MainActor func testCaptureCommitChecksCallerCancellationAfterDeliveryValidation() async throws {
        for callerCancels in [true, false] {
            let sharing = WindowSharing()
            let provisional = TestSharingStream(), other = TestSharingStream()
            provisional.requireUncancelledStop = true
            try await sharing.start(other, in: 502, owner: .current)
            let (validated, validation) = AsyncStream<Void>.makeStream()
            let (completed, completion) = AsyncStream<Void>.makeStream()
            let capture = Task { @MainActor in
                try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: RequestDiagnostics.checkObservationBudget,
                    validateOriginalScope: { XCTFail("cancellation cannot start another capture") },
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }, sharing: sharing
                ) {
                    try await sharing.start(provisional, in: 501, owner: .current)
                    try RequestDiagnostics.checkCancellation()
                    validation.yield(())
                    validation.finish()
                    for await _ in completed { break }
                    // Collection can return its completed value when the caller has already cancelled.
                    return "validated pixels"
                }
            }
            for await _ in validated { break }
            if callerCancels { capture.cancel() }
            completion.yield(())
            completion.finish()
            do {
                let pixels = try await capture.value
                XCTAssertFalse(callerCancels, "a cancelled capture cannot commit validated pixels")
                XCTAssertEqual(pixels, "validated pixels")
            } catch {
                guard callerCancels else { throw error }
                XCTAssertTrue(error is CancellationError)
            }
            XCTAssertEqual(provisional.running, !callerCancels)
            XCTAssertEqual(provisional.stopCalls, callerCancels ? 1 : 0)
            XCTAssertTrue(other.running)
            XCTAssertEqual(other.stopCalls, 0)
            await sharing.stop()
            XCTAssertEqual(provisional.stopCalls, 1)
            XCTAssertEqual(other.stopCalls, 1)
        }
    }

    @MainActor func testSuccessfulConcurrentCaptureKeepsAnAdoptedStream() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        // A CLI-launched test executable can be absent from LaunchServices.
        // Use a registered, live owner for the fake stream's identity check.
        let owner = try XCTUnwrap(([NSRunningApplication.current] + NSWorkspace.shared.runningApplications).first {
            $0.processIdentifier > 0 && !$0.isTerminated
        })
        let (started, ready) = AsyncStream<Void>.makeStream()
        let (adopted, commit) = AsyncStream<Void>.makeStream()
        let first = Task { @MainActor in
            try await sharing.withCapture {
                try await sharing.start(stream, in: 501, owner: owner)
                ready.yield(())
                ready.finish()
                for await _ in adopted { break }
                throw CaptureFailure.pixels
            }
        }
        for await _ in started { break }
        try await sharing.withCapture {
            XCTAssertTrue(try sharing.reuseStartedStream(in: 501, owner: owner))
        }
        commit.yield(())
        commit.finish()
        do {
            try await first.value
            XCTFail("the first capture must still report its pixel failure")
        } catch CaptureFailure.pixels {}
        XCTAssertTrue(stream.running)
        XCTAssertEqual(stream.stopCalls, 0)
        await sharing.stop()
        XCTAssertEqual(stream.stopCalls, 1)
    }

    @MainActor func testFailedRollbackPreservesCaptureErrorAndKeepsDrainResponsibility() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        stream.stopError = CaptureFailure.stop
        do {
            try await sharing.withCapture {
                try await sharing.start(stream, in: 501, owner: .current)
                throw CaptureFailure.pixels
            }
            XCTFail("a cleanup error must not replace the pixel error")
        } catch CaptureFailure.pixels {}
        XCTAssertEqual(stream.stopCalls, 1)
        XCTAssertFalse(try sharing.reuseStartedStream(in: 501, owner: .current))
        stream.stopError = nil
        await sharing.stop()
        XCTAssertEqual(stream.stopCalls, 2)
        XCTAssertFalse(stream.running)
    }

    @MainActor func testUserStopOfRunningWindowDrainsLateSecondStart() async throws {
        let sharing = WindowSharing()
        let running = TestSharingStream(), starting = TestSharingStream()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        try await sharing.start(running, in: 501, owner: .current)
        starting.holdStart = true
        starting.requireUncancelledStop = true
        let pending = Task { @MainActor in
            try await sharing.start(starting, in: 502, owner: .current)
        }
        await starting.waitUntilStartSuspends()

        await sharing.streamStopped(running, with: Self.userStopped)
        pending.cancel() // Driver.onUserStop cancels the active include request.
        XCTAssertEqual(notices, 1)
        XCTAssertEqual(starting.stopCalls, 0, "cannot stop an SCStream before its start completes")
        starting.completeStart()
        do {
            try await pending.value
            XCTFail("a late start after user stop must not succeed")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
        }
        XCTAssertFalse(starting.running)
        XCTAssertEqual(starting.stopCalls, 1)
    }

    @MainActor func testFailedStopOfLateStartRemainsOwnedForDriverShutdown() async throws {
        let sharing = WindowSharing()
        let stoppedByUser = TestSharingStream(), late = TestSharingStream()
        try await sharing.start(stoppedByUser, in: 501, owner: .current)
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        late.holdStart = true
        late.stopError = CaptureFailure.stop
        let pending = Task { @MainActor in
            try await sharing.start(late, in: 502, owner: .current)
        }
        await late.waitUntilStartSuspends()
        await sharing.streamStopped(stoppedByUser, with: Self.userStopped)
        pending.cancel()
        late.completeStart()
        do {
            try await pending.value
            XCTFail("a late start after user stop must not succeed")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
        }
        XCTAssertTrue(late.running)
        XCTAssertEqual(late.stopCalls, 1)

        late.stopError = nil
        await sharing.stop()
        await sharing.stop()
        XCTAssertFalse(late.running)
        XCTAssertEqual(late.stopCalls, 2)
        XCTAssertEqual(notices, 1)
    }

    @MainActor func testFailedUserDrainKeepsRunningStreamForOneHostStop() async throws {
        for hostStopSucceeds in [true, false] {
            let sharing = WindowSharing()
            let stoppedByUser = TestSharingStream(), other = TestSharingStream()
            var notices = 0
            sharing.onUserStop = { notices += 1 }
            try await sharing.start(stoppedByUser, in: 501, owner: .current)
            try await sharing.start(other, in: 502, owner: .current)
            other.stopError = CaptureFailure.stop
            await sharing.streamStopped(stoppedByUser, with: Self.userStopped)
            XCTAssertTrue(other.running)
            XCTAssertEqual(other.stopCalls, 1)

            if hostStopSucceeds { other.stopError = nil }
            await sharing.stop()
            await sharing.stop()
            XCTAssertEqual(other.running, !hostStopSucceeds)
            XCTAssertEqual(other.stopCalls, 2)
            XCTAssertEqual(stoppedByUser.stopCalls, 0)
            XCTAssertEqual(notices, 1)
        }
    }

    @MainActor func testUserStoppedStartCompletionLatchesBeforeItsDelegate() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        stream.startError = Self.userStopped
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        do {
            try await sharing.start(stream, in: 501, owner: .current)
            XCTFail("stopped stream reported success")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
        }
        await sharing.streamStopped(stream, with: Self.userStopped)
        XCTAssertEqual(notices, 1)
        XCTAssertThrowsError(try sharing.checkAvailable()) { error in
            XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
        }
    }

    @MainActor func testUserStoppedRollbackCompletionLatchesBeforeItsDelegate() async throws {
        for interruptedPixels in [true, false] {
            let sharing = WindowSharing()
            let original = TestSharingStream(), peer = TestSharingStream(), replacement = TestSharingStream()
            try await sharing.start(peer, in: 502, owner: .current)
            original.stopError = Self.userStopped
            var notices = 0
            var attempts = 0
            sharing.onUserStop = { notices += 1 }
            do {
                let _: String = try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: RequestDiagnostics.checkObservationBudget,
                    validateOriginalScope: sharing.checkAvailable,
                    permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }, sharing: sharing
                ) {
                    attempts += 1
                    if attempts == 2 {
                        try await sharing.start(replacement, in: 501, owner: .current)
                        return "replacement pixels"
                    }
                    try await sharing.start(original, in: 501, owner: .current)
                    if interruptedPixels { throw Self.interrupted }
                    throw CaptureFailure.pixels
                }
                XCTFail("a stop completion must prevent a replacement capture")
            } catch {
                if interruptedPixels {
                    XCTAssertEqual((error as? ClassifiedFailure)?.code, .desktopUnavailable)
                } else {
                    XCTAssertEqual(error as? CaptureFailure, .pixels)
                }
            }
            XCTAssertEqual(attempts, 1)
            XCTAssertFalse(replacement.running)
            XCTAssertEqual(notices, 1)
            XCTAssertEqual(original.stopCalls, 1)
            XCTAssertEqual(peer.stopCalls, 1)
            XCTAssertFalse(peer.running)
            XCTAssertThrowsError(try sharing.checkAvailable()) { error in
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .desktopUnavailable)
            }
            await sharing.streamStopped(original, with: Self.userStopped)
            await sharing.stop()
            XCTAssertEqual(notices, 1)
            XCTAssertEqual(original.stopCalls, 1)
            XCTAssertEqual(peer.stopCalls, 1)
        }
    }

    @MainActor func testShutdownWaitsForStopAlreadyStartedByUserDelegate() async throws {
        let sharing = WindowSharing()
        let userStopped = TestSharingStream(), other = TestSharingStream()
        other.holdStop = true
        try await sharing.start(userStopped, in: 501, owner: .current)
        try await sharing.start(other, in: 502, owner: .current)
        var notices = 0
        sharing.onUserStop = { notices += 1 }

        let userStop = Task { @MainActor in
            await sharing.streamStopped(userStopped, with: Self.userStopped)
        }
        await other.waitUntilStopSuspends()
        var shutdownFinished = false
        let (waiting, signal) = AsyncStream<Void>.makeStream()
        let shutdown = Task { @MainActor in
            signal.yield(())
            signal.finish()
            await sharing.stop()
            shutdownFinished = true
        }
        for await _ in waiting { break }
        XCTAssertFalse(shutdownFinished, "shutdown must wait for the native stop callback")
        XCTAssertEqual(other.stopCalls, 1)
        XCTAssertEqual(notices, 1)

        other.completeStop()
        await shutdown.value
        await userStop.value
        XCTAssertTrue(shutdownFinished)
        XCTAssertFalse(other.running)
        XCTAssertEqual(other.stopCalls, 1)
    }

    @MainActor func testShutdownDrainsOnlyFailedRollbacksAfterUserStop() async throws {
        for (drainPending, rollbackFails) in [(false, true), (true, true), (true, false)] {
            let sharing = WindowSharing()
            let stoppedByUser = TestSharingStream(), rollback = TestSharingStream(), other = TestSharingStream()
            try await sharing.start(stoppedByUser, in: 501, owner: .current)
            var notices = 0
            sharing.onUserStop = { notices += 1 }
            if drainPending {
                other.holdStop = true
                try await sharing.start(other, in: 502, owner: .current)
            }
            rollback.holdStop = true
            if rollbackFails { rollback.stopError = CaptureFailure.stop }
            let capture = Task { @MainActor in
                try await sharing.withCapture {
                    try await sharing.start(rollback, in: 503, owner: .current)
                    throw CaptureFailure.pixels
                }
            }
            await rollback.waitUntilStopSuspends()
            let userStop = Task { @MainActor in
                await sharing.streamStopped(stoppedByUser, with: Self.userStopped)
            }
            if drainPending { await other.waitUntilStopSuspends() }
            else { await userStop.value }

            XCTAssertEqual(rollback.stopCalls, 1)
            rollback.holdStop = false
            rollback.completeStop()
            do {
                try await capture.value
                XCTFail("the pixel error must remain the capture result")
            } catch CaptureFailure.pixels {}
            rollback.stopError = nil

            // Driver.shutdown waits for the original operation before joining
            // the stream drain, which may still be finishing another window.
            let (joining, signal) = AsyncStream<Void>.makeStream()
            let shutdown = Task { @MainActor in
                signal.yield(())
                signal.finish()
                await sharing.stop()
            }
            for await _ in joining { break }
            other.completeStop()
            await shutdown.value
            await userStop.value
            XCTAssertFalse(rollback.running)
            XCTAssertEqual(rollback.stopCalls, rollbackFails ? 2 : 1)
            XCTAssertEqual(other.stopCalls, drainPending ? 1 : 0)
            XCTAssertEqual(stoppedByUser.stopCalls, 0)
            XCTAssertEqual(notices, 1)
            XCTAssertThrowsError(try sharing.checkAvailable()) { error in
                XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
            }
        }
    }

    @MainActor func testCancelledShutdownStillDrainsTheStream() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        stream.requireUncancelledStop = true
        try await sharing.start(stream, in: 501, owner: .current)
        let shutdown = Task { @MainActor in await sharing.stop() }
        shutdown.cancel()
        await shutdown.value
        XCTAssertFalse(stream.running)
        XCTAssertEqual(stream.stopCalls, 1)
    }

    @MainActor func testStopDelegateCanReenterBeforeItsCallbackCompletes() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        stream.onStop = { [weak sharing, weak stream] in
            guard let sharing, let stream else { return }
            await sharing.streamStopped(stream, with: Self.userStopped)
        }
        try await sharing.start(stream, in: 501, owner: .current)
        await sharing.stop()
        XCTAssertFalse(stream.running)
        XCTAssertEqual(stream.stopCalls, 1)
        XCTAssertEqual(notices, 0)
    }

    @MainActor func testUserStoppedCompletionDuringHostDrainRetiresWithoutSuspendingAgain() async throws {
        let sharing = WindowSharing()
        let stream = TestSharingStream()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        try await sharing.start(stream, in: 501, owner: .current)
        stream.stopError = Self.userStopped

        await sharing.stop()
        await sharing.stop()

        XCTAssertFalse(try sharing.reuseStartedStream(in: 501, owner: .current))
        XCTAssertEqual(stream.stopCalls, 1)
        XCTAssertEqual(notices, 0)
    }

    @MainActor func testOrdinaryStartFailureKeepsOtherStreamsAndAllowsRetry() async throws {
        let sharing = WindowSharing()
        let running = TestSharingStream(), failing = TestSharingStream(), replacement = TestSharingStream()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        try await sharing.start(running, in: 501, owner: .current)
        failing.startError = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.failedToStart.rawValue)
        do {
            try await sharing.start(failing, in: 502, owner: .current)
            XCTFail("failed stream reported success")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .executionFailed)
        }
        try await sharing.start(replacement, in: 502, owner: .current)
        XCTAssertEqual(notices, 0)
        XCTAssertEqual(running.stopCalls, 0)
        await sharing.stop()
        XCTAssertEqual(running.stopCalls, 1)
        XCTAssertEqual(replacement.stopCalls, 1)
        XCTAssertEqual(failing.stopCalls, 0)
    }
}
