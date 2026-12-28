// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

final class WindowCataloguePreparationTests: XCTestCase {
    @MainActor func testFrameBarrierAppliesToLiveWindowsAndRearmsOnNextInput() throws {
        let sharing = WindowSharing()
        sharing.inputMayChangeWindows([11, 22], at: 100)
        let first = try XCTUnwrap(sharing.repaintThreshold(11))
        XCTAssertGreaterThan(first, 100)
        XCTAssertNil(sharing.repaintThreshold(33))
        sharing.didValidateFrame(11)
        XCTAssertNil(sharing.repaintThreshold(11))
        XCTAssertEqual(sharing.repaintThreshold(22), first)
        sharing.inputMayChangeWindows([11], at: 1100)
        XCTAssertEqual(sharing.repaintThreshold(11), first + 1000)
        XCTAssertNil(sharing.repaintThreshold(22))
    }

    @MainActor func testPostInputFramesCanArriveWhileTheTreeIsBeingRead() {
        typealias Live = CaptureServiceSession.LivePreparation
        XCTAssertEqual(Live.frameStart(live: 100, pixels: 145, repaint: 130), 130)
        XCTAssertEqual(Live.frameStart(live: 100, pixels: 112, repaint: 130), 112)
        XCTAssertEqual(Live.frameStart(live: 100, pixels: 145, repaint: 90), 100)
        XCTAssertEqual(Live.frameStart(live: 100, pixels: 145, repaint: nil), 100)
        XCTAssertEqual(Live.frameStart(live: nil, pixels: 145, repaint: 130), 145)
    }

    @MainActor func testLiveCataloguePreflightCannotApplyToAnotherWindowOrLateFrame() throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let frame = CGRect(x: 10, y: 5, width: 700, height: 400)
        let prep = CaptureServiceSession.LivePreparation(key: "one", owner: owner, id: 13, frame: frame)
        func window(_ id: CGWindowID = 13, x: CGFloat = 0) -> WindowGeometry.WindowMapping {
            .init(id: id, pid: owner.pid, frame: frame.offsetBy(dx: x, dy: 0), title: nil, width: 700, height: 400)
        }
        XCTAssertTrue(prep.matches(window(), key: "one", current: owner, now: prep.opened + 0.04))
        XCTAssertFalse(prep.matches(window(), key: "two", current: owner))
        XCTAssertFalse(prep.matches(window(), key: "one", current: nil))
        XCTAssertFalse(prep.matches(window(14), key: "one", current: owner))
        XCTAssertFalse(prep.matches(window(x: 1), key: "one", current: owner))
        XCTAssertFalse(prep.matches(window(), key: "one", current: owner, now: prep.opened + 0.105))
    }

    @MainActor func testLiveFrameUsesCurrentOwnerAndCGFloatBounds() {
        let frame = CGRect(x: -712, y: 20, width: 686, height: 500)
        var row: [String: Any] = [
            kCGWindowIsOnscreen as String: true, kCGWindowOwnerPID as String: 88,
            kCGWindowBounds as String: frame.dictionaryRepresentation, kCGWindowLayer as String: 0,
        ]
        XCTAssertEqual(MediaWindow.current(17, owner: 88) { _ in row }?.frame, frame)
        XCTAssertNil(MediaWindow.current(17, owner: 80) { _ in row })
        row[kCGWindowIsOnscreen as String] = false
        XCTAssertNil(MediaWindow.current(17, owner: 88) { _ in row })
    }

    @MainActor func testOnlyTheCaptureServicePreflightsDelegatedLivePixels() {
        XCTAssertFalse(WindowCapture.requiresLocalPreflight(picker: false, live: true, delegated: true))
        XCTAssertTrue(WindowCapture.requiresLocalPreflight(picker: false, live: true, delegated: false))
        XCTAssertTrue(WindowCapture.requiresLocalPreflight(picker: false, live: false, delegated: true))
        XCTAssertFalse(WindowCapture.requiresLocalPreflight(picker: true, live: false, delegated: false))
    }

    func testOnlyFixedImageReadsCanScheduleACatalogue() throws {
        var target: [String: Any] = [
            "session": "session", "instance": "app", "rootWindow": "root", "surface": "document",
            "node": NSNull(), "capture": NSNull(),
        ]
        func begin(_ mode: String = "read", _ value: Any = true) throws -> NativeBeginRequest {
            try NativeBeginRequest([
                "mode": mode, "target": target, "intent": [
                    "kind": mode == "read" ? "read" : "click", "parameters": ["windowCaptureCatalogue": value],
                ] as [String: Any],
            ] as [String: Any])
        }
        let joint = try NativeIntent([
            "kind": "read", "parameters": ["windowCaptureCatalogue": true, "windowVisibility": true],
        ] as [String: Any], mode: "read")
        XCTAssertTrue(joint.windowVisibility)
        XCTAssertTrue(joint.windowCaptureCatalogue)
        for extra in [["windowVisibility": false], ["unknown": true]] {
            XCTAssertThrowsError(try NativeIntent([
                "kind": "read", "parameters": ["windowCaptureCatalogue": true].merging(extra) { _, new in new },
            ] as [String: Any], mode: "read"))
        }
        XCTAssertNoThrow(try begin())
        XCTAssertThrowsError(try begin("write"))
        XCTAssertThrowsError(try begin("read", false))
        target["node"] = "another"
        XCTAssertThrowsError(try begin())
        target["node"] = NSNull()
        target["rootWindow"] = NSNull()
        XCTAssertThrowsError(try begin())
    }

    @MainActor private func candidate(_ id: Int = 13) throws -> MediaWindow {
        try MediaWindow(fields: [
            "id": CGWindowID(id), "onScreen": true, "layer": 0, "title": "Document",
            "x": 10.0, "y": 20.0, "width": 800.0, "height": 600.0,
        ], catalogue: "metadata")
    }

    @MainActor func testCurrentWindowFactsMustStillIdentifyTheSameVisibleGeometry() throws {
        let window = try candidate()
        var info: [String: Any] = [
            kCGWindowNumber as String: 13, kCGWindowOwnerPID as String: 20, kCGWindowName as String: "Document",
            kCGWindowLayer as String: 0, kCGWindowIsOnscreen as String: true,
        ]
        func matches() -> Bool { window.matchesCurrentWindow(info, owner: 20, frame: window.frame) }
        XCTAssertTrue(matches())
        XCTAssertFalse(window.matchesCurrentWindow(info, owner: 21, frame: window.frame))
        XCTAssertFalse(window.matchesCurrentWindow(info, owner: 20, frame: window.frame.offsetBy(dx: 2, dy: 0)))
        for (key, value) in [
            kCGWindowNumber as String: 14, kCGWindowName as String: "New",
            kCGWindowLayer as String: 2, kCGWindowIsOnscreen as String: false,
        ] as [String: Any] {
            let old = info[key]
            info[key] = value
            XCTAssertFalse(matches())
            info[key] = old
        }
        info[kCGWindowOwnerPID as String] = nil
        XCTAssertFalse(matches())
    }

    @MainActor func testTakeExactlyOneWindowOnceWithoutRetargeting() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let replaced = NativeProcessIdentity(pid: owner.pid, parent: owner.parent, seconds: owner.seconds + 1,
                                             microseconds: owner.microseconds, executable: owner.executable)
        let original = try candidate(), sibling = try candidate(14)
        func plan(_ windows: [MediaWindow]) -> WindowCataloguePreparation {
            WindowCataloguePreparation(process: owner, window: 13) { windows }
        }
        let pending = plan([sibling, original])
        let selected = try await pending.take(process: owner, window: 13)
        let repeated = try await pending.take(process: owner, window: 13)
        XCTAssertEqual(selected?.windowID, original.windowID)
        XCTAssertNil(repeated)
        let missing = try await plan([sibling]).take(process: owner, window: 13)
        let ambiguous = try await plan([original, original]).take(process: owner, window: 13)
        let wrongWindow = try await plan([original, sibling]).take(process: owner, window: 14)
        let differentOwner = try await plan([original]).take(process: replaced, window: 13)
        XCTAssertNil(missing)
        XCTAssertNil(ambiguous)
        XCTAssertNil(wrongWindow)
        XCTAssertNil(differentOwner)
    }

    @MainActor func testDroppingTheReadCancelsUnusedMetadata() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let intent = try NativeIntent(["kind": "read", "parameters": ["windowCaptureCatalogue": true]], mode: "read")
        let operation = NativeOperation(timeoutMs: 2000, writable: false, intent: intent, target: [:],
                                        release: {}, cancelActive: {})
        var queried = false
        let plan = WindowCataloguePreparation(process: owner, window: 13) {
            queried = true
            return []
        }
        operation.windowCatalogue = plan
        XCTAssertEqual(operation.finish(), "complete")
        XCTAssertNil(operation.windowCatalogue)
        await Task.yield()
        let staged = try await plan.take(process: owner, window: 13)
        XCTAssertNil(staged)
        XCTAssertFalse(queried)
    }

    @MainActor func testOnlyAnOrdinaryMetadataMissCanFallBackAfterAServiceReply() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        func reply(_ error: Error) async throws -> MediaWindow? {
            let plan = WindowCataloguePreparation(process: owner, window: 13) {
                throw CaptureServiceFailure.decode(CaptureServiceFailure.encode(error))
            }
            return try await plan.take(process: owner, window: 13)
        }
        for code in [SCStreamError.Code.userDeclined, .userStopped] {
            do {
                _ = try await reply(NSError(domain: SCStreamErrorDomain, code: code.rawValue))
                XCTFail("a user refusal must not lead to another catalogue query")
            } catch let error as WindowCaptureRefused {
                let failure = Driver.requestFailure(error, cancellation: nil, effectPossible: false, method: "capture")
                XCTAssertEqual(failure.code, "capture_access_unavailable")
            }
        }
        do {
            _ = try await reply(WindowSharing.userStopFailure)
            XCTFail("preserve the capture service suspension and its recovery guidance")
        } catch let error as DriverError {
            XCTAssertTrue(error.captureAccessUnavailable)
            XCTAssertEqual(error.next, WindowSharing.userStopFailure.next)
        }
        let ordinary = try await reply(WindowCapturePending(description: "layout changed"))
        XCTAssertNil(ordinary)
    }

    @MainActor func testPendingMetadataYieldsToTheLaterCaptureCollectionDeadline() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let (started, signal) = AsyncStream<Void>.makeStream()
        var cancelled = false
        let plan = WindowCataloguePreparation(process: owner, window: 13) {
            signal.yield()
            do { try await Task.sleep(for: .milliseconds(500)) }
            catch is CancellationError { cancelled = true }
            return []
        }
        for await _ in started { break }
        // Begin has a longer deadline. Capture reserves its own delivery time.
        let budget = ObservationBudget(collectionDeadline: ProcessInfo.processInfo.systemUptime + 0.04)
        do {
            _ = try await RequestDiagnostics.$observationBudget.withValue(budget) {
                try await plan.take(process: owner, window: 13)
            }
            XCTFail("expiration should belong to the capture")
        } catch is ObservationBudgetExceeded {}
        XCTAssertTrue(cancelled)
    }

    @MainActor func testCancellationWhileWaitingStillBelongsToTheCaller() async throws {
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let (progress, signal) = AsyncStream<Void>.makeStream()
        let plan = WindowCataloguePreparation(process: owner, window: 13) {
            signal.yield()
            try await Task.sleep(for: .seconds(10))
            return []
        }
        let awaiting = Task { @MainActor in try await plan.take(process: owner, window: 13) }
        for await _ in progress { break }
        awaiting.cancel()
        do {
            _ = try await awaiting.value
            XCTFail("the waiting capture must observe cancellation")
        } catch is CancellationError {}
    }
}
