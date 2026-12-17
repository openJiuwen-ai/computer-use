// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeChromiumReleasedHitTests: XCTestCase {
    @MainActor func testRejectedDragCenterNeedsAnExactSettledAndReconfirmedProviderHit() throws {
        typealias Selection = NativeElementHitSelection
        let center = Selection.Candidate(point: CGPoint(x: 209, y: 435), source: .center)
        enum Trial: CaseIterable {
            case delayed, obscured, changedAgain, disputed, expired, otherProvider, accepted, unavailable, expiredDuringConfirmation
        }
        for trial in Trial.allCases {
            let exact = trial == .accepted
            let rejected = Selection.Selection(
                candidate: center, observation: Selection.Observation(
                    evidence: .result(.success, relation: exact ? .target : .otherControl),
                    hit: exact ? "grip" : "panel", foreground: true),
                basis: exact ? .exactHit : .rejected)
            var time = 0.0, reads = 0, qualifications = 0, confirmations = 0
            let result = NativeChromiumHitRefresh<String>.refreshRejectedDrag(
                rejected, target: "grip", until: trial == .expired ? 0 : 0.15, same: ==, now: { time },
                qualifies: { qualifications += 1; return trial != .otherProvider }, read: { point in
                    XCTAssertEqual(point, center.point)
                    reads += 1
                    time += 0.0004
                    switch trial {
                    case .obscured: return "panel"
                    case .disputed: return reads % 2 == 0 ? "grip" : "panel"
                    case .unavailable: return nil
                    default: return reads < 3 ? "panel" : "grip"
                    }
                }, confirm: { candidate in
                    XCTAssertEqual(candidate, center)
                    confirmations += 1
                    if trial == .expiredDuringConfirmation { time = 0.2 }
                    let original = trial != .changedAgain
                    return .init(evidence: .result(.success, relation: original ? .target : .otherControl),
                                 hit: original ? "grip" : "panel", foreground: true)
                })
            let accepted = trial == .delayed || exact
            XCTAssertEqual(result.basis, accepted ? .exactHit : .rejected, "\(trial)")
            XCTAssertEqual(result.observation.hit, accepted ? "grip" : "panel", "\(trial)")
            XCTAssertEqual(qualifications, exact || trial == .expired ? 0 : 1, "\(trial)")
            XCTAssertEqual(confirmations, [.delayed, .changedAgain, .expiredDuringConfirmation].contains(trial) ? 1 : 0, "\(trial)")
            if exact || trial == .expired || trial == .otherProvider { XCTAssertEqual(reads, 0) }
            XCTAssertLessThanOrEqual(reads, 48)
        }
    }

    @MainActor func testSlowRendererCanCompleteOnlyTheOriginalBufferedDoubleClick() async throws {
        let frame = CGRect(x: 12, y: 15, width: 120, height: 54)
        let point = CGPoint(x: frame.midX, y: frame.midY)
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [
            "x": point.x, "y": point.y, "count": 2], foreground: false)
        let interval = 0.12
        let sequence = try NativePointerEvents(request: intent, from: point, to: nil, viewport: frame.size,
            source: Input.source(), windowID: 827, positionBeforeGesture: false, doubleClickInterval: interval)
        for original in [true, false] {
            var packets: [CGEventType] = []
            var capturedTimes: [CGEventTimestamp] = []
            var firstPress: CGEventTimestamp?
            let buffered = NativeChromiumBufferedPress { _ in original }
            do {
                try await sequence.deliver(check: { _, _ in }, post: { event, _ in
                    let submitted = DispatchTime.now().uptimeNanoseconds
                    if firstPress == nil { firstPress = submitted }
                    packets.append(event.type)
                    if let source = buffered.sourceTime(for: event), let firstPress {
                        let gestureDeadline = firstPress + UInt64(interval * 1e9)
                        XCTAssertLessThanOrEqual(source, gestureDeadline)
                        XCTAssertGreaterThan(submitted, gestureDeadline)
                        capturedTimes.append(source)
                    }
                },
                    canRelease: { true }, skipped: { XCTFail("missing paired release") },
                    onDispatch: {}, onPosted: {}, refreshReleasedHit: { _, _ in
                        try await Task.sleep(for: .milliseconds(155))
                        throw NativeChromiumBufferedPress.MissingReply()
                    }, bufferedSecondPress: buffered)
            } catch {
                XCTAssertFalse(original, "the verified original lost the second pair: \(error)")
            }
            let pair = [CGEventType.leftMouseDown, .leftMouseUp]
            XCTAssertEqual(packets, original ? pair + pair : pair)
            if original {
                XCTAssertEqual(capturedTimes.count, 2)
                if capturedTimes.count == 2 {
                    XCTAssertGreaterThan(capturedTimes[1], capturedTimes[0])
                    XCTAssertLessThan(capturedTimes[1] - capturedTimes[0], UInt64(interval * 1e9))
                }
            } else { XCTAssertTrue(capturedTimes.isEmpty) }
        }
    }

    @MainActor func testBufferedPressKeepsTheRequestDeadlineAndLosesPermissionOnCancellation() async throws {
        for cancel in [false, true] {
            let task = Task { @MainActor in
                let source = try Input.source()
                let down = try XCTUnwrap(CGEvent(mouseEventSource: source, mouseType: .leftMouseDown,
                                                   mouseCursorPosition: .zero, mouseButton: .left))
                let up = try XCTUnwrap(CGEvent(mouseEventSource: source, mouseType: .leftMouseUp,
                                                 mouseCursorPosition: .zero, mouseButton: .left))
                let cutoff = ProcessInfo.processInfo.systemUptime + 0.12
                var queried = false
                let buffered = NativeChromiumBufferedPress { deadline in
                    queried = true
                    XCTAssertEqual(deadline, cutoff)
                    if cancel { withUnsafeCurrentTask { $0?.cancel() } }
                    else { try await Task.sleep(for: .milliseconds(130)) }
                    return true
                }
                do {
                    _ = try await RequestDiagnostics.$deadline.withValue(cutoff) {
                        try await buffered.validate(down: down, up: up, until: cutoff, interval: 0.12) {
                            throw NativeChromiumBufferedPress.MissingReply()
                        }
                    }
                    XCTFail("the remaining pair was authorized after cancellation or deadline")
                } catch {
                    XCTAssertTrue(queried)
                    XCTAssertNil(buffered.sourceTime(for: down))
                    XCTAssertNil(buffered.sourceTime(for: up))
                }
            }
            try await task.value
        }
    }

    @MainActor func testBufferedCenterNeedsFreshRepliesAfterTheFirstReleaseEvenIfCalibrationChanges() async throws {
        let window = CGRect(x: 0, y: 0, width: 180, height: 100)
        let button = CGRect(x: 10, y: 10, width: 90, height: 60)
        let point = CGPoint(x: button.midX, y: button.midY)
        for (readyAt, owner) in [(0.65, "original"), (0.65, "cover"), (1.1, "original")] {
            var clock = 0.5
            var cached = "original", pending = "original", updateAt = 0.0
            let query = NativeChromiumHitRefresh<String>(point: point, frame: button, window: window, same: ==,
                hit: { position in
                    clock += 0.0003
                    if clock >= readyAt && clock >= updateAt { cached = pending }
                    let actual = button.contains(position) ? owner : "document"
                    if actual != pending {
                        pending = actual
                        updateAt = clock + 0.002
                    }
                    return cached
                }, bounds: { $0 == "document" ? window : button }, now: { clock },
                pause: { clock += Double($0) / 1_000 })
            // Calibration found an interior marker before the click. After
            // release only a point outside the button can mark the doc cache.
            let result = try await query.bufferedCenterHit(
                preferred: .init(near: CGPoint(x: 80, y: 40), nearHit: "old marker", centerHit: "original"),
                deadline: 1)
            XCTAssertEqual(result, readyAt < 1 ? owner : nil)
        }
    }

    @MainActor func testCachedButtonHitCannotAuthorizeASecondPress() async throws {
        let frame = CGRect(x: 0, y: 0, width: 1, height: 1)
        var time = 0.0
        let frozenCache = NativeChromiumHitRefresh<String>(
            point: .zero, frame: frame, window: frame, same: ==,
            hit: { _ in "first button" }, bounds: { _ in frame },
            now: { time }, pause: { time += Double($0) / 1_000 })
        let result = try await frozenCache.refresh(preferred: nil, deadline: 0.5)
        XCTAssertEqual(result, .samePointRefresh)
        XCTAssertThrowsError(try result.checkSecondPress(requiresRendererReply: true))
        XCTAssertNoThrow(try result.checkSecondPress(requiresRendererReply: false))
        typealias Outcome = NativeChromiumHitRefresh<String>.Outcome
        XCTAssertNoThrow(try Outcome.rendererHitChanged.checkSecondPress(requiresRendererReply: true))
        XCTAssertThrowsError(try Outcome.intervalElapsed.checkSecondPress(requiresRendererReply: false))
    }

    @MainActor func testUncalibratedCrossPointReplyRetainsOnlyAConfirmedCompetingButton() async throws {
        let frame = CGRect(x: 10, y: 10, width: 80, height: 80)
        let window = CGRect(x: 0, y: 0, width: 130, height: 110)
        let center = CGPoint(x: 50, y: 50)
        for (confirmedCenter, inOriginalWindow) in [("cover", true), ("original", true), ("cover", false)] {
            var time = 0.0
            var centerRequests = 0
            var cached = "original"
            var pending = cached
            let query = NativeChromiumHitRefresh<String>(
                point: center, frame: frame, window: window, same: ==,
                hit: { point in
                    if point == center {
                        centerRequests += 1
                        pending = centerRequests <= 2 ? "cover" : confirmedCenter
                    } else {
                        pending = "document"
                    }
                    return cached
                }, bounds: { $0 == "document" ? window : frame },
                now: { time }, pause: { milliseconds in
                    time += Double(milliseconds) / 1_000
                    cached = pending
                })
            var retained: [String] = []
            let result = try await query.refresh(
                isCompetingButton: { hit, _ in hit == "cover" && inOriginalWindow }, preferred: nil, deadline: 0.5
            ) { hit, source in
                XCTAssertEqual(source, .repeatedCrossPoint)
                retained.append(hit)
            }
            XCTAssertEqual(result, .rendererHitChanged)
            XCTAssertEqual(retained, confirmedCenter == "cover" && inOriginalWindow ? ["cover"] : [])
            XCTAssertLessThan(time, 0.5)
        }
    }

    @MainActor func testSlowOptionalConfirmationKeepsTheExistingFinalValidationReserve() async throws {
        let frame = CGRect(x: 10, y: 10, width: 80, height: 80)
        let window = CGRect(x: 0, y: 0, width: 130, height: 110)
        let center = CGPoint(x: 50, y: 50)
        var time = 0.0
        var optionalReads = 0
        var qualifyingCover = false
        var cached = "original"
        var pending = cached
        let query = NativeChromiumHitRefresh<String>(
            point: center, frame: frame, window: window, same: ==,
            hit: { point in
                if qualifyingCover {
                    optionalReads += 1
                    time += 0.024
                }
                pending = point == center ? "cover" : "document"
                return cached
            }, bounds: { $0 == "document" ? window : frame },
            now: { time }, pause: { milliseconds in
                time += Double(milliseconds) / 1_000
                cached = pending
            })
        let result = try await query.refresh(isCompetingButton: { _, cutoff in
            XCTAssertEqual(cutoff, 0.425, accuracy: 0.0001)
            time = 0.380
            qualifyingCover = true
            return true
        }, preferred: nil, deadline: 0.5) { _, _ in
            XCTFail("A slow optional probe cannot prove a competing button")
        }
        XCTAssertEqual(result, .rendererHitChanged)
        XCTAssertEqual(optionalReads, 1)
        XCTAssertLessThan(time, 0.425)
    }
}
