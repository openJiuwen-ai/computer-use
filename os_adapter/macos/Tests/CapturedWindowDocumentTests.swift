// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import os
import XCTest
@testable import ComputerUseDriver

@MainActor
final class CapturedWindowDocumentTests: XCTestCase {
    /// Only AXDocument and the WindowServer row are faked. The published
    /// capture and the input scope/mapping use the same real WindowCapture.
    @MainActor private final class Fixture {
        let target = AXUIElementCreateApplication(7821)
        let mapping = WindowGeometry.WindowMapping(
            id: 92, pid: 7821, frame: CGRect(x: 18, y: 72, width: 200, height: 80),
            title: nil, width: 400, height: 160)
        lazy var row: [String: Any]? = [
            kCGWindowNumber as String: NSNumber(value: mapping.id),
            kCGWindowOwnerPID as String: NSNumber(value: mapping.pid),
            kCGWindowBounds as String: mapping.frame.dictionaryRepresentation,
            kCGWindowIsOnscreen as String: true,
        ]
        var result: AXRead<String> = .value("file:///A")
        var next: AXRead<String>?
        var reads = 0
        var cancelOnRead = false
        lazy var identity = CapturedWindowIdentity(readDocument: { [unowned self] window, _ in
            XCTAssertTrue(CFEqual(window, self.target))
            self.reads += 1
            if self.cancelOnRead { withUnsafeCurrentTask { $0?.cancel() } }
            if let next = self.next {
                self.next = nil
                return next
            }
            return self.result
        }, windowInfo: { [unowned self] id in
            XCTAssertEqual(id, self.mapping.id)
            return self.row
        })
        lazy var screen = WindowCapture(observation: identity)
    }

    func testStartupDocumentSurvivesUnavailableReadBeforePixelsThroughPublicationAndInput() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        fixture.next = .unavailable(.cannotComplete)
        try fixture.identity.prepareForPixels()
        try fixture.screen.validate(fixture.mapping)
        try fixture.identity.validateObservation()
        try fixture.screen.validate(fixture.mapping)
        let entry = NativeCapture.Entry(
            binding: ["capture": "original"], surface: .init(
                owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
            screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
        let unit = NativePointerUnit(capture: .init(entry: entry, mapping: fixture.mapping, blocked: []))
        XCTAssertEqual(try unit.resolvingCaptureTranslation().window.id, fixture.mapping.id)
        fixture.result = .value("file:///B")
        XCTAssertThrowsError(try unit.resolvingCaptureTranslation()) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testTransientInputEvidenceRecoversWithoutAnotherScreenshotAndPersistentFailureKeepsBinding() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        try fixture.identity.prepareForPixels()
        fixture.next = .unavailable(.cannotComplete)
        let before = fixture.reads
        XCTAssertNoThrow(try fixture.screen.validateInputScope())
        XCTAssertEqual(fixture.reads - before, 2)

        for (result, expectedReads): (AXRead<String>, Int) in [
            (.unavailable(.cannotComplete), 2), (.unavailable(.noValue), 2), (.unsupported, 1),
        ] {
            fixture.result = result
            let before = fixture.reads
            XCTAssertThrowsError(try fixture.screen.inputMapping(fixture.mapping)) { error in
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .observationIncomplete)
            }
            XCTAssertEqual(fixture.reads - before, expectedReads)
        }
        fixture.result = .value("file:///A")
        XCTAssertEqual(try fixture.screen.inputMapping(fixture.mapping).frame, fixture.mapping.frame)
        fixture.result = .invalid
        XCTAssertThrowsError(try fixture.screen.validateInputScope()) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testHeldCapturedDragKeepsExactRecipientDuringUnavailableDocumentObservation() async throws {
        enum Change { case afterDown, replacement, windowGone, blocked, beforeDown }
        let start = CGPoint(x: 42, y: 95), end = CGPoint(x: 85, y: 111)
        for change in [Change.afterDown, .replacement, .windowGone, .blocked, .beforeDown] {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
                "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y,
            ], foreground: false)
            let events = try NativePointerEvents(request: request, from: start, to: end,
                viewport: fixture.mapping.frame.size, source: Input.source(), windowID: fixture.mapping.id)
            var eventWindow = fixture.mapping
            var moves = [CGPoint](), downs = [CGPoint](), ups = [CGPoint]()
            var error: Error?
            if change == .beforeDown { fixture.result = .unavailable(.cannotComplete) }
            do {
                try await events.deliver(check: { _, held in
                    try ValidateNativePointerEventPass.run(kind: .drag, continuingDrag: held,
                        guardOperation: { try RequestDiagnostics.checkCancellation() },
                        checkTarget: {
                            try fixture.screen.validateInputScope(continuingDrag: held)
                            if held, change == .blocked { throw DriverError("modal shown", code: .blockedByModal) }
                        }, queryRecipient: {
                            eventWindow = try fixture.screen.validateInputGeometry(fixture.mapping, continuingDrag: held)
                        }, queryReadiness: { true }, checkPhysicalInput: {},
                        unavailable: { DriverError("test readiness changed", code: .inputUnavailable) })
                }, post: { event, point in
                    BackgroundEvents.addressPointerEvent(event, window: eventWindow, point: point)
                    XCTAssertEqual(event.location, point)
                    XCTAssertEqual(event.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(fixture.mapping.id))
                    switch event.type {
                    case .leftMouseDown:
                        downs.append(point)
                        fixture.result = change == .replacement ? .value("file:///B") : .unavailable(.cannotComplete)
                        if change == .windowGone { fixture.row = nil }
                    case .leftMouseDragged: moves.append(point)
                    case .leftMouseUp: ups.append(point)
                    default: break
                    }
                }, canRelease: { true }, skipped: { XCTFail("test process can still release") }, onDispatch: {}, onPosted: {})
            } catch let failure { error = failure }

            switch change {
            case .afterDown:
                XCTAssertNil(error)
                XCTAssertEqual(downs, [start])
                XCTAssertEqual(moves.first, start)
                XCTAssertEqual(moves.last, end)
                XCTAssertEqual(ups, [end])
            case .replacement:
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .staleTarget)
                XCTAssertEqual(downs, [start])
                XCTAssertTrue(moves.isEmpty)
                XCTAssertEqual(ups, [start])
            case .windowGone:
                XCTAssertTrue(error is ObservationChanged)
                XCTAssertEqual(downs, [start])
                XCTAssertTrue(moves.isEmpty)
                XCTAssertEqual(ups, [start])
            case .blocked:
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .blockedByModal)
                XCTAssertEqual(downs, [start])
                XCTAssertTrue(moves.isEmpty)
                XCTAssertEqual(ups, [start])
            case .beforeDown:
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .observationIncomplete)
                XCTAssertTrue(downs.isEmpty && moves.isEmpty && ups.isEmpty)
            }
        }
    }

    func testOrdinaryWindowWithoutDocumentStillSuppliesImageCoordinates() async throws {
        let fixture = Fixture()
        fixture.result = .unsupported
        try fixture.identity.beginCapture(fixture.target)
        try fixture.identity.prepareForPixels()
        try fixture.screen.validate(fixture.mapping)
        let visual = try fixture.screen.inputMapping(fixture.mapping)
        XCTAssertEqual(try NativeCapturedPointerPlan(mapping: visual).point(CGPoint(x: 50, y: 40)),
                       CGPoint(x: 43, y: 92))
    }

    func testFreshCaptureCanRetryWhenExactWindowMovesBeforeDelivery() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
        let moved = fixture.mapping.frame.offsetBy(dx: 45, dy: -17)
        var attempt = fixture.mapping
        var attempts = 0
        var scopeChecks = 0
        var rejectedFrames = [CGRect]()
        let delivered = try await WindowCaptureRetry.run(
            maximumAttempts: 2, check: {},
            validateOriginalScope: {
                scopeChecks += 1
                try fixture.identity.validateObservation()
                attempt = try fixture.identity.captureBasis(fixture.mapping)
            },
            permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
        ) {
            attempts += 1
            fixture.row?[kCGWindowBounds as String] = moved.dictionaryRepresentation
            do { try fixture.screen.validate(attempt) }
            catch {
                rejectedFrames.append(attempt.frame)
                throw error
            }
            return attempt
        }
        XCTAssertEqual(attempts, 2)
        XCTAssertEqual(scopeChecks, 1)
        XCTAssertEqual(rejectedFrames, [fixture.mapping.frame])
        XCTAssertEqual(delivered.id, fixture.mapping.id)
        XCTAssertEqual(delivered.frame, moved)
        XCTAssertEqual(try NativeCapturedPointerPlan(mapping: delivered).point(CGPoint(x: 50, y: 40)),
                       CGPoint(x: 88, y: 75))
    }

    func testFreshWindowCaptureReacquiresResizedWindowWithinOriginalBudget() async throws {
        for cutoffDuringFirstCapture in [false, true] {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            let resized = CGRect(x: 63, y: 55, width: 300, height: 120)
            let clock = OSAllocatedUnfairLock(initialState: 0.0)
            let budget = ObservationBudget(deadline: 10, startedAt: 0, clock: { clock.withLock { $0 } })
            var attempt = fixture.mapping
            var scopeChecks = 0
            var fetched = [CGRect]()
            do {
                let delivered = try await RequestDiagnostics.$observationBudget.withValue(budget) {
                    try await WindowCaptureRetry.run(
                        maximumAttempts: 2, check: RequestDiagnostics.checkObservationBudget,
                        validateOriginalScope: {
                            scopeChecks += 1
                            try fixture.identity.validateObservation()
                            attempt = try fixture.identity.captureBasis(fixture.mapping)
                        }, permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
                    ) {
                        // Model the fresh ScreenCaptureKit frame and the pixel dimensions of that acquisition.
                        let frame = attempt.frame
                        let acquired = WindowGeometry.WindowMapping(
                            id: attempt.id, pid: attempt.pid, frame: frame, title: attempt.title,
                            width: Int(frame.width / 2), height: Int(frame.height / 2))
                        fetched.append(frame)
                        if fetched.count == 1 {
                            fixture.row?[kCGWindowBounds as String] = resized.dictionaryRepresentation
                            if cutoffDuringFirstCapture { clock.withLock { $0 = 9.75 } }
                        }
                        try fixture.screen.validateDelivery(
                            acquired, collectAttributes: {}, validateScope: {}, validateOriginalWindow: {})
                        return acquired
                    }
                }
                XCTAssertFalse(cutoffDuringFirstCapture, "fresh collection cannot begin in the finalization reserve")
                XCTAssertEqual(delivered.id, fixture.mapping.id)
                XCTAssertEqual(delivered.pid, fixture.mapping.pid)
                XCTAssertEqual(delivered.frame, resized)
                XCTAssertEqual(delivered.width, 150)
                XCTAssertEqual(delivered.height, 60)
                XCTAssertEqual(try NativeCapturedPointerPlan(mapping: delivered).point(CGPoint(x: 50, y: 40)),
                               CGPoint(x: 163, y: 135))
            } catch {
                guard cutoffDuringFirstCapture else { throw error }
                XCTAssertTrue(error is ObservationBudgetExceeded)
            }
            XCTAssertEqual(scopeChecks, cutoffDuringFirstCapture ? 0 : 1)
            XCTAssertEqual(fetched, cutoffDuringFirstCapture ? [fixture.mapping.frame] : [fixture.mapping.frame, resized])
            XCTAssertThrowsError(try fixture.screen.inputMapping(fixture.mapping)) { error in
                XCTAssertEqual((error as? ObservationChanged)?.code, .staleTarget)
            }
        }
    }

    func testFinalDeliveryChecksOriginalWindowAfterReadingOptionalAXAttributes() async throws {
        enum Change: CaseIterable { case translation, document, scope }
        for change in Change.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            var admitted = true
            XCTAssertThrowsError(try fixture.screen.validateDelivery(fixture.mapping, collectAttributes: {
                switch change {
                case .translation:
                    fixture.row?[kCGWindowBounds as String] =
                        fixture.mapping.frame.offsetBy(dx: 12, dy: -5).dictionaryRepresentation
                case .document: fixture.result = .value("file:///B")
                case .scope: admitted = false
                }
            }, validateScope: {
                if !admitted { throw DriverError("original capture scope ended", code: .staleTarget) }
            }, validateOriginalWindow: {}), "\(change)") { error in
                switch change {
                case .translation: XCTAssertTrue(error is WindowCapturePending)
                case .document, .scope: XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
                }
            }
        }
        let unchanged = Fixture()
        try unchanged.identity.beginCapture(unchanged.target, nativeTarget: unchanged.mapping)
        var sampled = false
        try unchanged.screen.validateDelivery(unchanged.mapping, collectAttributes: {
            sampled = true
        }, validateScope: {
            XCTAssertTrue(sampled)
        }, validateOriginalWindow: {})
    }

    func testFinalDeliveryUsesPostAttributeDeclarationForAnOriginalOffscreenFrame() async throws {
        enum State: CaseIterable { case closed, minimized, declarationUnknown, originalStillListed, visible }
        let sibling = AXUIElementCreateApplication(7822)
        for state in State.allCases {
            let fixture = Fixture()
            fixture.row?[kCGWindowIsOnscreen as String] = state == .visible
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            var attributesRead = false
            var declarationSamples = [Bool]()
            var minimizedSamples = 0
            func deliver() throws {
                try fixture.screen.validateDelivery(fixture.mapping, collectAttributes: {
                    // The document getter and old WindowServer row can both
                    // still answer while the original leaves AXWindows.
                    attributesRead = true
                }, validateScope: {}, validateOriginalWindow: {
                    let onScreen = fixture.row?[kCGWindowIsOnscreen as String] as? Bool
                    try WindowCaptureDeclaration.requireCurrent(
                        fixture.mapping.id, target: fixture.target, onScreen: onScreen, hidden: false,
                        readWindows: {
                            declarationSamples.append(attributesRead)
                            guard attributesRead else { return .value([fixture.target] as CFArray) }
                            if state == .declarationUnknown { return .unavailable(.cannotComplete) }
                            if state == .originalStillListed { return .value([fixture.target] as CFArray) }
                            return .value([sibling] as CFArray)
                        }, readMinimized: {
                            minimizedSamples += 1
                            return .value(state == .minimized ? kCFBooleanTrue : kCFBooleanFalse)
                        }, nativeID: { _ in fixture.mapping.id + 1 })
                })
            }
            if state == .closed {
                XCTAssertThrowsError(try deliver()) { error in
                    XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
                }
            } else {
                XCTAssertNoThrow(try deliver(), "\(state)")
            }
            XCTAssertEqual(declarationSamples, state == .visible ? [] : [true], "\(state)")
            XCTAssertEqual(minimizedSamples, state == .closed || state == .minimized ? 1 : 0, "\(state)")
        }
    }

    func testFreshCaptureCannotRetryOwnerLossClosedWindowOrNewDocument() async throws {
        enum Change: CaseIterable { case owner, closed, document }
        for change in Change.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            let frame = fixture.mapping.frame.offsetBy(dx: 45, dy: -17)
            var attempts = 0
            switch change {
            case .owner: fixture.row?[kCGWindowOwnerPID as String] = fixture.mapping.pid + 1
            case .closed: fixture.row = nil
            case .document: fixture.result = .value("file:///B")
            }
            fixture.row?[kCGWindowBounds as String] = frame.dictionaryRepresentation
            do {
                try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: {}, validateOriginalScope: {
                        XCTFail("terminal \(change) reached capture recovery")
                    }, permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
                ) {
                    attempts += 1
                    try fixture.screen.validate(fixture.mapping)
                }
                XCTFail("capture delivered after \(change)")
            } catch {
                XCTAssertFalse(WindowCaptureRetry.permits(error, originalWindowKnown: true))
            }
            XCTAssertEqual(attempts, 1, "\(change)")
        }
    }

    func testExpiredOptionalAXProxyLeavesExactVisibleWindowCapturable() async throws {
        for expiresAtStartup in [true, false] {
            let fixture = Fixture()
            fixture.result = expiresAtStartup ? .invalid : .unsupported
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            fixture.result = .invalid
            try fixture.identity.prepareForPixels(nativeTarget: fixture.mapping)
            try fixture.screen.validate(fixture.mapping)
            XCTAssertEqual(try fixture.screen.inputMapping(fixture.mapping).id, fixture.mapping.id)

            // A closed window can leave a matching but offscreen pixel buffer.
            fixture.row?[kCGWindowIsOnscreen as String] = false
            XCTAssertThrowsError(try fixture.screen.validate(fixture.mapping)) { error in
                XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
            }
        }
    }

    func testExpiredAXProxyNeedsIndependentLiveWindowAndNoPinnedDocument() async throws {
        let axOnly = Fixture()
        axOnly.result = .invalid
        XCTAssertThrowsError(try axOnly.identity.beginCapture(axOnly.target)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }

        for (property, replacement): (String, Any?) in [
            (kCGWindowIsOnscreen as String, nil),
            (kCGWindowIsOnscreen as String, false),
            (kCGWindowNumber as String, 93),
            (kCGWindowOwnerPID as String, 7822),
            (kCGWindowBounds as String, CGRect(x: 20, y: 72, width: 200, height: 80).dictionaryRepresentation),
        ] {
            let conflict = Fixture()
            conflict.row?[property] = replacement
            conflict.result = .invalid
            XCTAssertThrowsError(try conflict.identity.beginCapture(conflict.target, nativeTarget: conflict.mapping),
                                 property) { error in
                XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
            }
        }

        let documentWindow = Fixture()
        try documentWindow.identity.beginCapture(documentWindow.target, nativeTarget: documentWindow.mapping)
        documentWindow.result = .invalid
        XCTAssertThrowsError(try documentWindow.identity.prepareForPixels(nativeTarget: documentWindow.mapping)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testDocumentFirstObtainedBeforePixelsIsRetainedAcrossCaptureAndInput() async throws {
        let fixture = Fixture()
        fixture.result = .unavailable(.cannotComplete)
        try fixture.identity.beginCapture(fixture.target)
        fixture.result = .value("file:///A")
        try fixture.identity.prepareForPixels()
        fixture.next = .unavailable(.cannotComplete)
        try fixture.screen.validate(fixture.mapping)
        fixture.result = .value("file:///B")
        XCTAssertThrowsError(try fixture.screen.validate(fixture.mapping)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testCancellationDuringFailedGetterStopsBeforeSecondRead() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        let before = fixture.reads
        fixture.cancelOnRead = true
        fixture.result = .unavailable(.cannotComplete)
        let cancelled = await Task { @MainActor in
            do {
                try fixture.screen.validateInputScope()
                return false
            } catch { return error is CancellationError }
        }.value
        XCTAssertTrue(cancelled)
        XCTAssertEqual(fixture.reads - before, 1)
    }
}
