// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeChromiumWindowReadTests: XCTestCase {
    func testReadCatchesPublicationAfterAFullSelectionOrAPartialCommit() async throws {
        let edit = NativeChromiumWindowRead.Replacement(
            editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 10...10)
        for initial in [CFRange(location: 0, length: 4), CFRange(location: 1, length: 0)] {
            // The page can consume the last key after the first AX query.
            var time = 10.03, published = false, probes = 0
            let waited = try await edit.settle(until: 14, clock: { time }, selection: {
                published ? CFRange(location: 5, length: 0) : initial
            }, refresh: {
                probes += 1
                if time >= 10.41 { published = true }
                return .queried
            }, pause: { time += $0 })
            XCTAssertTrue(waited)
            XCTAssertTrue(published)
            XCTAssertLessThanOrEqual(time, 10.6)
            XCTAssertLessThanOrEqual(probes, 6)
        }
    }

    func testPublicationDoesNotWaitForAnUnrelatedSelectionOrUseAnotherBudget() async throws {
        let edit = NativeChromiumWindowRead.Replacement(
            editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 1...1)
        let caret = CFRange(location: 5, length: 0)
        let selected = CFRange(location: 0, length: 4)
        let samples: [(TimeInterval, TimeInterval, CFRange?)] = [
            (1.1, 5, nil), (1.1, 5, caret), (1.1, 5, CFRange(location: 3, length: 2)),
            (1.7, 5, selected), (1.1, 1.15, selected)
        ]
        for (now, deadline, range) in samples {
            let waited = try await edit.settle(until: deadline, clock: { now }, selection: { range },
                refresh: { XCTFail("unexpected refresh"); return .inapplicable },
                pause: { _ in XCTFail("unexpected wait") })
            XCTAssertFalse(waited)
        }
    }

    func testUnchangedSelectionAndTruncatedInputHaveOneShortAllowanceFromDispatch() async throws {
        let edit = NativeChromiumWindowRead.Replacement(
            editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 2...2)
        for range in [CFRange(location: 0, length: 4), CFRange(location: 2, length: 0)] {
            var time = 2.11
            _ = try await edit.settle(until: 8, clock: { time }, selection: { range }, refresh: {
                .queried
            }, pause: { time += $0 })
            XCTAssertLessThanOrEqual(time, 2.44)
        }
    }

    func testEarlierUnchangedSelectionDoesNotAcquireANewWaitAfterTheLastKey() async throws {
        let edit = NativeChromiumWindowRead.Replacement(
            editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 1...1.25)
        var time = 1.35
        let waiting = try await edit.settle(
            until: 5, clock: { time }, selection: { CFRange(location: 0, length: 4) },
            refresh: { .queried }, pause: { time += $0 })
        XCTAssertTrue(waiting)
        XCTAssertLessThanOrEqual(time, 1.431)

        time = 1.5
        let expired = try await edit.settle(
            until: 5, clock: { time }, selection: { CFRange(location: 0, length: 0) },
            refresh: { .queried }, pause: { time += $0 })
        XCTAssertFalse(expired)
        XCTAssertEqual(time, 1.5)
    }

    func testProgressUsesTheOriginalFinalKeyTimeEvenAfterAnInitiallyUnchangedSelection() async throws {
        let edit = NativeChromiumWindowRead.Replacement(
            editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 1...1.25)
        var time = 1.37, caret = 0
        _ = try await edit.settle(
            until: 5, clock: { time }, selection: { CFRange(location: caret, length: caret == 0 ? 6 : 0) },
            refresh: {
                caret = time >= 1.61 ? 5 : 4
                return .queried
            }, pause: { time += $0 })
        XCTAssertEqual(caret, 5)
        XCTAssertLessThanOrEqual(time, 1.681)
    }

    func testVetoedInputRemainsObservableAndCancellationStopsPublication() async throws {
        let edit = NativeChromiumWindowRead.Replacement(
            editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 2...2)
        let unchanged = CFRange(location: 0, length: 4)
        var time = 2.12, probes = 0
        let waited = try await edit.settle(until: 8, clock: { time }, selection: { unchanged }, refresh: {
            probes += 1
            return .queried
        }, pause: { time += $0 })
        XCTAssertTrue(waited)
        XCTAssertLessThanOrEqual(time, 2.6)
        XCTAssertGreaterThan(probes, 0)
        XCTAssertLessThanOrEqual(probes, 6)
        do {
            _ = try await edit.settle(until: 8, clock: { 2.1 }, selection: { unchanged },
                refresh: { XCTFail("another refresh after cancellation"); return .queried },
                pause: { _ in throw CancellationError() })
            XCTFail("cancellation must propagate")
        } catch is CancellationError {}
    }

    func testRendererPublicationRespectsTheSharedDeadlineAndDoesNotGrantAnotherBudget() {
        let timeout = NativeChromiumWindowRead.publicationTimeout(remaining:)
        XCTAssertNil(timeout(-1))
        XCTAssertNil(timeout(0.10))
        XCTAssertEqual(timeout(0.20), Float(0.025))
        XCTAssertEqual(timeout(1), Float(0.05))
        XCTAssertEqual(timeout(.infinity), Float(0.05))
    }

    func testLocalWebTypingAndReplacementCanRefreshTheOriginalBackgroundWindowOnce() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let updates = NativeChromiumWindowRead()
        let input = NativeChromiumWindowRead.Input(process: process, window: 6819)
        let eligible = NativeChromiumWindowRead.afterKeyboard(_:localWebEditor:foreground:noChange:)
        for kind: NativeKeyboardIntent.Kind in [.insert, .replace] {
            if eligible(kind, true, false, false) { updates.record(input, scope: "editor") }
            var queries = 0
            for _ in 0..<2 {
                updates.observe("editor", target: { input }) { _ in queries += 1; return .queried }
            }
            XCTAssertEqual(queries, 1)
            XCTAssertFalse(eligible(kind, false, false, false))
            XCTAssertFalse(eligible(kind, true, true, false))
            XCTAssertFalse(eligible(kind, true, false, true))
        }
        XCTAssertFalse(eligible(.focus, true, false, false))
        XCTAssertTrue(eligible(.key, false, true, false))
        XCTAssertTrue(eligible(.paste, false, false, false))
    }

    func testFirstOriginalWindowTreeReadCanSeeRendererChangeAfterOrdinaryPairedKey() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let updates = NativeChromiumWindowRead()
        var visibleInTree = false, queries = 0
        func windowTree(_ scope: String, window: CGWindowID = 6819) -> Bool {
            updates.observe(scope, target: { .init(process: process, window: window) }) { input in
                XCTAssertEqual(input.window, 6819)
                XCTAssertEqual(input.process, process)
                queries += 1
                visibleInTree = true
                return .queried
            }
            return visibleInTree
        }
        XCTAssertFalse(windowTree("original"))
        updates.record(.init(process: process, window: 6819), scope: "original")
        XCTAssertFalse(windowTree("sibling"))
        XCTAssertFalse(windowTree("original", window: 6820))
        XCTAssertTrue(windowTree("original"))
        XCTAssertTrue(windowTree("original"))
        XCTAssertEqual(queries, 1)
        updates.record(.init(process: process, window: 6819), scope: "original")
        updates.retire("original")
        _ = windowTree("original")
        XCTAssertEqual(queries, 1)
    }

    func testTwoWindowsInOneScopeRetainIndependentOneShotReadsAcrossIdentityMismatches() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let other = NativeProcessIdentity(pid: process.pid, parent: process.parent, seconds: process.seconds,
            microseconds: process.microseconds + 1, executable: process.executable)
        let updates = NativeChromiumWindowRead()
        for id: CGWindowID in [6819, 6820] { updates.record(.init(process: process, window: id), scope: "window-group") }
        var sampled = [CGWindowID]()
        func read(_ id: CGWindowID, _ identity: NativeProcessIdentity) {
            updates.observe("window-group", target: { .init(process: identity, window: id) }) { input in
                sampled.append(input.window)
                return .queried
            }
        }
        read(6819, other)
        read(6821, process)
        read(6820, process)
        read(6819, process)
        read(6820, process)
        XCTAssertEqual(sampled, [6820, 6819])
    }

    func testAutomaticReadCanUsePublicationHintWithoutLosingTheExplicitRefresh() throws {
        let updates = NativeChromiumWindowRead()
        var input = NativeChromiumWindowRead.Input(process: try XCTUnwrap(.read(getpid())), window: 7219)
        input.replacement = .init(editor: AXUIElementCreateApplication(getpid()), length: 5, posted: 3...3)
        updates.record(input, scope: "editor")
        var seen = [Int?]()
        for (preserve, outcome) in [(true, NativeChromiumWindowRead.Outcome.deferred), (true, .queried),
                                    (false, .queried), (false, .queried)] {
            let queried = updates.observe("editor", preserveRefresh: preserve, target: { input }) { change in
                seen.append(change.replacement?.length)
                return outcome
            }
            XCTAssertEqual(queried?.replacement?.length, preserve && outcome == .queried ? 5 : nil)
        }
        XCTAssertEqual(seen, [5, 5, nil])
    }

    func testRelatedObservationDoesNotConsumeTheCallersFirstWindowRefresh() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let original = NativeChromiumWindowRead.Input(process: process, window: 6819)
        let sibling = NativeChromiumWindowRead.Input(process: process, window: 6820)
        let updates = NativeChromiumWindowRead()
        updates.record(original, scope: "original")
        updates.record(sibling, scope: "sibling")
        var rendered = "base", published = "base"
        var samples = [CGWindowID]()
        func observe(_ scope: String, _ input: NativeChromiumWindowRead.Input, preserveRefresh: Bool = false) {
            updates.observe(scope, preserveRefresh: preserveRefresh, target: { input }) { observed in
                samples.append(observed.window)
                if observed.window == original.window { published = rendered }
                return .queried
            }
        }
        observe("original", original, preserveRefresh: true)
        XCTAssertEqual(published, "base")
        rendered = "command"
        observe("sibling", sibling)
        observe("original", original)
        XCTAssertEqual(published, "command")
        observe("original", original)
        observe("sibling", sibling)
        XCTAssertEqual(samples, [6819, 6820, 6819])
    }

    func testBusyWriterAndShortBudgetKeepTheOriginalKeyForTheNextEligibleTree() async throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let path = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent(UUID().uuidString).path
        defer { try? FileManager.default.removeItem(atPath: path) }
        for firstRead in ["busy", "short budget"] {
            let updates = NativeChromiumWindowRead()
            let original = NativeChromiumWindowRead.Input(process: process, window: 6819)
            updates.record(original, scope: "A")
            var calls = 0
            func read(remaining: TimeInterval) {
                updates.observe("A", target: { original }) { _ in
                    NativeChromiumWindowRead.whenIdle(remaining: remaining, acquire: {
                        DesktopLease.tryAcquireForObservation(testPath: path)
                    }) {
                        calls += 1
                        return .queried
                    }
                }
            }
            let writer = firstRead == "busy" ? try await DesktopLease.acquire(testPath: path) : nil
            read(remaining: firstRead == "short budget" ? 0.05 : 2)
            XCTAssertEqual(calls, 0, firstRead)
            writer?.release()
            read(remaining: 2)
            read(remaining: 2)
            XCTAssertEqual(calls, 1, firstRead)
        }
    }

    func testRetirementAndKnownInapplicabilityDiscardDeferredEvidence() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let original = NativeChromiumWindowRead.Input(process: process, window: 6819)
        for retired in [true, false] {
            let updates = NativeChromiumWindowRead()
            updates.record(original, scope: "A")
            var attempts = 0
            updates.observe("A", target: { original }) { _ in .deferred }
            if retired { updates.retire("A") }
            updates.observe("A", target: { original }) { _ in
                attempts += 1
                return .inapplicable
            }
            updates.observe("A", target: { original }) { _ in XCTFail("retired scope was reused"); return .queried }
            XCTAssertEqual(attempts, retired ? 0 : 1)
        }
    }

    func testAppScopedPointIsInsideCoveredOriginalAndClearOfItsOwnOtherWindows() {
        typealias Query = NativeChromiumWindowRead
        let frame = CGRect(x: 416, y: 193, width: 1728, height: 1084)
        func row(_ pid: Int, _ id: Int, _ rect: CGRect, layer: Int = 0) -> [String: Any] {
            [kCGWindowOwnerPID as String: pid, kCGWindowNumber as String: id,
             kCGWindowLayer as String: layer, kCGWindowBounds as String: rect.dictionaryRepresentation]
        }
        let user = row(14314, 24463, CGRect(x: 0, y: 30, width: 2560, height: 1410))
        let target = row(32051, 6819, frame)
        let peer = row(32051, 9200, frame, layer: 3)
        let distant = row(32051, 9300, frame.offsetBy(dx: 2000, dy: 0))
        func point(_ windows: [[String: Any]]) -> CGPoint? {
            try? Query.coveredContentPoint(windows, pid: 32051, window: 6819, displays: { [frame] })
        }
        let center = CGPoint(x: 1280, y: 735)
        XCTAssertEqual(point([user, target, peer]), center)
        XCTAssertEqual(point([user, distant, target]), center)
        XCTAssertNil(point([target, user]))
        XCTAssertNil(point([user, peer, target]))
        XCTAssertNil(point([user, row(300, 6819, frame)]))
        XCTAssertNil(point([user, row(32051, 6819, frame, layer: 3)]))
        XCTAssertNil(point([row(14314, 24463, frame, layer: 5), target]))
    }

    func testCoveredWindowStillProvidesAnInteriorPointAroundACentralSibling() throws {
        let target = CGRect(x: -840, y: -220, width: 800, height: 600)
        let peer = CGRect(x: -640, y: -140, width: 420, height: 480)
        let cover = target.insetBy(dx: -30, dy: -20)
        func row(_ pid: Int, _ id: Int, _ rect: CGRect, layer: Int = 0) -> [String: Any] {
            [kCGWindowOwnerPID as String: pid, kCGWindowNumber as String: id,
             kCGWindowLayer as String: layer, kCGWindowBounds as String: rect.dictionaryRepresentation]
        }
        let original = row(100, 10, target), modal = row(100, 11, peer, layer: 3)
        func query(_ above: [[String: Any]], displays: [CGRect]? = nil) -> CGPoint? {
            try? NativeChromiumWindowRead.coveredContentPoint(above + [original], pid: 100, window: 10,
                                                             displays: { displays ?? [cover] })
        }
        let point = try XCTUnwrap(query([row(200, 20, cover), modal]))
        XCTAssertTrue(target.insetBy(dx: 1, dy: 1).contains(point))
        XCTAssertTrue(cover.contains(point))
        XCTAssertFalse(peer.contains(point))
        XCTAssertLessThan(point.x, 0)
        XCTAssertNil(query([row(200, 20, cover), row(100, 12, target)]))
        XCTAssertNil(query([modal]))
        XCTAssertNil(query([modal, row(200, 21, target.offsetBy(dx: target.width, dy: 0))]))
        XCTAssertNil(query([modal, row(200, 22, peer)]))
        XCTAssertNil(query([modal, row(200, 23, cover, layer: 4)]))
        var transparent = row(200, 24, cover)
        transparent[kCGWindowAlpha as String] = 0
        XCTAssertNil(query([transparent, modal]))
        XCTAssertNil(query([transparent]))
        // Display geometry is an alternate-point dependency only.
        var displayReads = 0
        func unavailableDisplay() throws -> [CGRect] {
            displayReads += 1
            throw CancellationError()
        }
        let center = CGPoint(x: target.midX, y: target.midY)
        XCTAssertEqual(try NativeChromiumWindowRead.coveredContentPoint([row(200, 20, cover), original],
            pid: 100, window: 10, displays: unavailableDisplay), center)
        XCTAssertEqual(displayReads, 0)
        XCTAssertThrowsError(try NativeChromiumWindowRead.coveredContentPoint([row(200, 20, cover), modal, original],
            pid: 100, window: 10, displays: unavailableDisplay))
        XCTAssertEqual(displayReads, 1)
        XCTAssertNil(query([row(200, 20, cover), modal], displays: []))
        let screen = CGRect(x: -840, y: 20, width: 120, height: 130)
        XCTAssertTrue(screen.contains(try XCTUnwrap(query([row(200, 20, cover), modal], displays: [screen]))))
        let left = row(100, 12, CGRect(x: -840, y: -220, width: 400, height: 600))
        let right = row(100, 13, CGRect(x: -440, y: -220, width: 400, height: 600))
        XCTAssertNil(query([row(200, 20, cover), left, right]))
        // A positive strip narrower than one representable AX coordinate at this x.
        let almostLeft = row(100, 12, CGRect(x: -840, y: -220, width: 399.999999, height: 600))
        XCTAssertNil(query([row(200, 20, cover), almostLeft, right]))
        let titleOnly = CGRect(x: target.minX, y: target.minY, width: target.width, height: 8)
        XCTAssertNil(query([row(200, 20, titleOnly), modal]))
    }

    func testOptionalReadCannotAcquireTheProviderDuringAnotherSDKPointerOperation() async throws {
        let path = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent(UUID().uuidString).path
        defer { try? FileManager.default.removeItem(atPath: path) }
        let writer = try await DesktopLease.acquire(testPath: path)
        XCTAssertNil(DesktopLease.tryAcquireForObservation(testPath: path))
        writer.release()
        let probe = try XCTUnwrap(DesktopLease.tryAcquireForObservation(testPath: path))
        XCTAssertNil(DesktopLease.tryAcquireForObservation(testPath: path))
        probe.release()
        let nextWriter = try await DesktopLease.acquire(testPath: path)
        nextWriter.release()
    }
}
