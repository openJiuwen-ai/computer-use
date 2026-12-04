// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class IsolatedObjectGeometryTests: XCTestCase {
    let window = CGRect(x: 40, y: 60, width: 500, height: 320)

    @MainActor func testWindowAndNestedScrollUseTheirOwnPageSizes() throws {
        let nested = CGRect(x: 70, y: 90, width: 160, height: 80)
        let row = CGRect(x: 72, y: 100, width: 100, height: 15)
        XCTAssertEqual(try IsolatedObjectGeometry.pageSize(window: window, element: nil, viewport: nil), window.size)
        XCTAssertEqual(try IsolatedObjectGeometry.pageSize(window: window, element: row, viewport: nested), nested.size)
        XCTAssertEqual(try IsolatedObjectGeometry.pageSize(window: window, element: row, viewport: nil), row.size)
    }

    @MainActor func testScrollDistanceIsEncodedInPointsForBothAxesWithoutPosting() throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let viewport = try IsolatedObjectGeometry.pageSize(window: window, element: nil,
                                                           viewport: CGRect(x: 70, y: 90, width: 160, height: 80))
        for (direction, axis, expected) in [
            ("down", CGEventField.scrollWheelEventPointDeltaAxis1, Int64(-80)),
            ("right", CGEventField.scrollWheelEventPointDeltaAxis2, Int64(-160))
        ] {
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll",
                                                  parameters: ["x": 100, "y": 120, "direction": direction, "pages": 1],
                                                  foreground: false, screen: true)
            let events = try NativePointerEvents(request: request, from: CGPoint(x: 100, y: 120), to: nil,
                                                 viewport: viewport, source: source)
            let wheel = try XCTUnwrap(events.items.compactMap(\.event).first { $0.type == .scrollWheel })
            XCTAssertEqual(wheel.getIntegerValueField(axis), expected)
        }
    }

    @MainActor func testDragEndpointMembershipUsesThePhysicalWindowOfEachResolvedObject() {
        func endpoint(_ window: CGWindowID?) -> IsolatedObjectTarget {
            let foreground = NativeGlobalClickTarget(application: .current, window: window, windowElement: nil,
                                                     element: nil, point: { .zero })
            return .init(foreground: foreground, geometry: .init(validate: {}))
        }
        XCTAssertTrue(endpoint(42).samePhysicalWindow(as: endpoint(42)))
        XCTAssertFalse(endpoint(42).samePhysicalWindow(as: endpoint(124)))
        XCTAssertFalse(endpoint(nil).samePhysicalWindow(as: endpoint(nil)))
    }

    @MainActor func testLongTableInsideShortScrollingViewportAndLabelInsideTable() throws {
        let names = [kAXStaticTextRole, kAXTableRole, kAXScrollAreaRole, kAXWindowRole]
        let frames = [CGRect(x: 75, y: 125, width: 55, height: 15),
                      CGRect(x: 70, y: 40, width: 160, height: 1080),
                      CGRect(x: 70, y: 90, width: 160, height: 80), window]
        let viewport = try IsolatedObjectGeometry.scrollViewport(
            0, same: { $0 == $1 }, role: { names[$0] }, frame: { frames[$0] }, hasScrollBar: { _ in false },
            parent: { $0 < 3 ? $0 + 1 : nil })
        XCTAssertEqual(viewport, frames[2])
        XCTAssertEqual(try IsolatedObjectGeometry.pageSize(window: window, element: frames[0], viewport: viewport),
                       CGSize(width: 160, height: 80))
    }

    @MainActor func testRecycledElementCannotUseOldPointButIdentifiedRowMayMove() throws {
        let original = ElementIdentity(facts: .init(values: ["AXRole": "AXRow", "AXIdentifier": "record-42",
                                                            "AXRowIndexRange": "3,1"]))
        var live = ElementIdentity.Facts(values: ["AXRole": "AXRow", "AXIdentifier": "record-42", "AXRowIndexRange": "4,1"])
        var pointReads = 0
        let geometry = IsolatedObjectGeometry(validate: {
            guard original.check(live) == .matched else { throw DriverError("row recycled", code: .staleTarget) }
        })
        func locate() -> CGPoint { pointReads += 1; return CGPoint(x: 100, y: 80) }
        XCTAssertEqual(try geometry.checkedPoint(locate), CGPoint(x: 100, y: 80))
        live.values["AXIdentifier"] = "record-43"
        XCTAssertThrowsError(try geometry.checkedPoint(locate)) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        XCTAssertEqual(pointReads, 1)
    }

    @MainActor func testDuringHeldDragOnlyNewConflictingReceiverBlocksTheDrop() throws {
        func check(_ hit: NativeInputWindowHit.WindowServer) throws {
            try IsolatedObjectGeometry.checkHeldDropWindow(expected: 4, hit: .init(windowServer: hit, accessibility: nil)) {
                $0 == 41 // the app's live drag image
            }
        }
        XCTAssertNoThrow(try check(.window(4)))
        XCTAssertNoThrow(try check(.window(41)))
        XCTAssertThrowsError(try check(.window(9)))
        XCTAssertThrowsError(try check(.noWindow))
        XCTAssertNoThrow(try check(.unavailable))
    }

    @MainActor func testWindowOrDragImageStillRequiresTheOriginalControlAtRelease() throws {
        for top: CGWindowID in [4, 41] {
            var receiver = "dock"
            let verify = {
                try IsolatedObjectGeometry.checkHeldDropWindow(
                    expected: 4, hit: .init(windowServer: .window(top), accessibility: nil),
                    isDragImage: { $0 == 41 }, verifyElement: {
                        guard receiver == "dock" else {
                            throw DriverError("cover receives this drop", code: .inputUnavailable)
                        }
                    })
            }
            XCTAssertNoThrow(try verify())
            receiver = "cover"
            XCTAssertThrowsError(try verify())
        }
    }

    @MainActor func testRejectedDropCancelsBeforeItsSingleMouseRelease() throws {
        var events = [String]()
        var dropped = false
        let error = try IsolatedDragRelease.finish(
            validate: { throw DriverError("covered by sibling", code: .inputUnavailable) },
            cancel: { events.append("cancel") }, release: { _, verify in
                try verify()
                dropped = events.isEmpty
                events.append("up")
            })
        XCTAssertEqual((error as? DriverError)?.code, .inputUnavailable)
        XCTAssertFalse(dropped)
        XCTAssertEqual(events, ["cancel", "up"])
        events.removeAll()
        let original = try IsolatedDragRelease.finish(validate: {}, cancel: { events.append("cancel") },
                                                       release: { _, verify in try verify(); events.append("up") })
        XCTAssertNil(original)
        XCTAssertEqual(events, ["up"])
    }

    @MainActor func testPointerCaptureIgnoringEscapeGetsOneReleaseAtTheVerifiedSource() throws {
        var point = "cover"
        var packets = [String]()
        let failure = try IsolatedDragRelease.finish(validate: { throw DriverError("covered") }, cancel: {
            try IsolatedDragRelease.cancelRejected(nativeTransfer: false, escape: { packets.append("escape") },
                                                   retreat: { point = "source"; packets.append("return") })
        }, release: { _, validate in try validate(); packets.append("up at " + point) })
        XCTAssertNotNil(failure)
        XCTAssertEqual(packets, ["escape", "return", "up at source"])

        packets.removeAll()
        XCTAssertThrowsError(try IsolatedDragRelease.finish(validate: { throw DriverError("covered") }, cancel: {
            try IsolatedDragRelease.cancelRejected(nativeTransfer: false, escape: { packets.append("escape") },
                                                   retreat: { throw DriverError("source disappeared") })
        }, release: { _, validate in try validate(); packets.append("up") }))
        XCTAssertEqual(packets, ["escape"])

        packets.removeAll()
        try IsolatedDragRelease.cancelRejected(nativeTransfer: true, escape: { packets.append("escape") },
                                              retreat: { XCTFail("an AppKit transfer must keep its own Escape handling") })
        XCTAssertEqual(packets, ["escape"])
    }

    @MainActor func testFrameAlignedTransferCanStartLateAndCustomDragsCanContinueWithoutIt() async throws {
        var time = 0.0
        let advance: (Duration) async throws -> Void = { _ in time += 0.025 }
        try await IsolatedWebDrop.waitForTransfer(generation: 3, current: { time < 4.9 ? 3 : 4 }, check: {},
                                                 now: { time }, sleep: advance)
        XCTAssertGreaterThanOrEqual(time, 4.9)
        XCTAssertLessThan(time, 5)
        let before = time
        try await IsolatedWebDrop.waitForTransfer(generation: 3, current: { 4 }, check: {},
                                                 now: { time }, sleep: advance)
        XCTAssertEqual(time, before)
        try await IsolatedWebDrop.waitForTransfer(generation: 3, current: { 3 }, check: {}, now: { time }, sleep: advance)
        XCTAssertGreaterThanOrEqual(time - before, 5)
        XCTAssertLessThan(time - before, 5.4)
    }

    @MainActor func testLostCancellationCannotCommitTheRejectedDropOrRetryMouseUp() async throws {
        var packets = [String](), cleanupUnknown = false
        let pair = PairedInput<String>(post: { packets.append($0) }, canRelease: { true }, postRelease: { _ in
            _ = try IsolatedDragRelease.finish(validate: { throw DriverError("overlay") }, cancel: {
                throw DriverError("source retired before Escape")
            }, release: { _, validate in try validate(); packets.append("up") })
        }, skipped: { cleanupUnknown = true }, settle: {})
        do {
            try await pair.run {
                try pair.press("down", release: "up")
                try pair.release()
            }
            XCTFail("unconfirmed cleanup was reported as complete")
        } catch { }
        XCTAssertTrue(cleanupUnknown)
        XCTAssertEqual(packets, ["down"])
    }

    @MainActor func testHeldDragFollowsTranslationAndStopsOnIncompatibleResize() throws {
        let point = CGPoint(x: 220, y: 140)
        let moved = window.offsetBy(dx: 63, dy: -19)
        XCTAssertEqual(try IsolatedObjectGeometry.heldPoint(point, from: window, in: moved),
                       CGPoint(x: 283, y: 121))
        XCTAssertThrowsError(try IsolatedObjectGeometry.heldPoint(point, from: window, in: moved.insetBy(dx: 20, dy: 0)))
    }
}
