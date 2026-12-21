// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeAnchoredWheelHitTests: XCTestCase {
    private let bounds = CGRect(x: 140, y: 100, width: 180, height: 125)

    @MainActor func testOnlyARelocatedLocalScrollAreaCanRefreshItsOwnDirectHitAfterHover() async throws {
        enum Case: CaseIterable { case moved, relaid, resized, member, anchor, frozen, host, cursor, parent, window, process }
        let window = AXUIElementCreateApplication(41), area = AXUIElementCreateApplication(42)
        let frame = CGRect(x: 100, y: 30, width: 640, height: 500)
        for mode in Case.allCases {
            func item(_ moved: Bool) -> NativeElementPointerUnit.Geometry {
                var windowFrame = frame
                if moved, mode != .relaid { windowFrame.origin.x += 96 }
                if moved, mode == .resized { windowFrame.size.width += 40 }
                let mapping = WindowGeometry.WindowMapping(
                    id: moved && mode == .window ? 8 : 7, pid: moved && mode == .process ? 99 : 41,
                    frame: windowFrame, title: nil, width: Int(windowFrame.width), height: 500)
                let box = CGRect(x: moved ? 246 : 150, y: 90, width: 76, height: moved && mode == .resized ? 80 : 96)
                return .init(mapping: mapping, frame: box, visible: box,
                    candidate: .init(point: CGPoint(x: box.midX, y: box.midY), source: .center), wheelPageSize: box.size)
            }
            let original = item(false), relocated = item(true)
            var unit = NativeElementPointerUnit(
                application: .current, window: window, element: area,
                member: mode == .member ? AXUIElementCreateApplication(43) : area, kind: .scroll)
            unit.scrollAnchorRequired = mode == .anchor
            if mode == .frozen { unit.frozenGeometry = original }
            if mode == .host { unit.logicalWindow = AXUIElementCreateApplication(44) }
            unit.readsSystemCursor = mode == .cursor
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: "scroll",
                parameters: ["x": 1, "y": 2, "direction": "down", "pages": 0.75], foreground: false)
            let sequence = try NativePointerEvents(
                request: request, from: original.point, to: nil, viewport: original.visible.size,
                source: Input.source(), windowID: original.mapping.id)
            var positions = [CGPoint](), page = original, deltas = [Int64]()
            do {
                try await sequence.deliver(check: { _, _ in
                    if positions.isEmpty { return }
                    let sameArea = unit.confirmsOriginalPointScope(
                        original, mapping: relocated.mapping, hasParentPath: mode != .parent)
                    page = try original.positionedPoint(canRefresh: sameArea, verify: {
                        if $0.same(as: original) { throw NativeClickPointUnavailable.frozenPointChanged }
                        return $0
                    }, resample: { relocated })
                }, post: { event, _ in
                    positions.append(page.point)
                    if event.type == .scrollWheel {
                        deltas.append(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis1))
                    }
                }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
                   willPostPointerPreparation: { _ in },
                   liveWheelGeometry: { ("down", 0.75, page.visible.size) }, sleep: { _ in })
            } catch NativeClickPointUnavailable.frozenPointChanged {}
            if [.moved, .relaid, .resized].contains(mode) {
                XCTAssertEqual(positions, [original.point, relocated.point])
                XCTAssertEqual(deltas, [mode == .resized ? -60 : -72])
            } else {
                XCTAssertEqual(positions, [original.point])
                XCTAssertTrue(deltas.isEmpty)
            }
        }
    }

    func testCoarseViewportHitCanFindAndThenRecheckTheOriginalWheelMember() {
        let center = NativeElementHitSelection.Candidate(point: .init(x: bounds.midX, y: bounds.midY), source: .center)
        let coarse = NativeElementHitSelection.Selection(candidate: center, observation: .init(
            evidence: .result(.success, relation: .otherControl), hit: "hosting view", foreground: true), basis: .rejected)
        for member in ["viewport", "row label"] {
            var probes = 0
            let refined = NativeAnchoredWheelHit.refineViewport(
                coarse, in: bounds, member: member, viewport: "viewport", same: ==, coversViewport: { $0 == "hosting view" },
                canContinue: { _ in true }, query: { candidate in
                    XCTAssertTrue(self.bounds.contains(candidate.point))
                    XCTAssertNotEqual(candidate.point, center.point)
                    probes += 1
                    return (.success, probes == 1 ? "adjacent scroll area" : "row label")
                }, belongs: { $0 == "row label" }, role: { _ in kAXStaticTextRole })
            XCTAssertEqual(refined.observation.hit, "row label")
            XCTAssertEqual(refined.basis, member == "viewport" ? .rejected : .exactHit)
            XCTAssertEqual(probes, 2)
        }
        let conflict = NativeAnchoredWheelHit.refineViewport(
            coarse, in: bounds, member: "row label", viewport: "viewport", same: ==, coversViewport: { _ in true },
            canContinue: { _ in true }, query: { _ in (.success, "adjacent scroll area") },
            belongs: { _ in false }, role: { _ in kAXScrollAreaRole })
        XCTAssertEqual(conflict.basis, .rejected)
        XCTAssertEqual(conflict.observation.hit, "hosting view")
        for (originalAncestor, hasTime) in [(false, true), (true, false)] {
            let result = NativeAnchoredWheelHit.refineViewport(
                coarse, in: bounds, member: "viewport", viewport: "viewport", same: ==,
                coversViewport: { _ in originalAncestor }, canContinue: { _ in hasTime },
                query: { _ in XCTFail("Unexpected wheel hit query"); return (.noValue, nil) },
                belongs: { _ in true }, role: { _ in nil })
            XCTAssertEqual(result.observation.hit, "hosting view")
        }
    }

    func testForeignCenterYieldsAnAnchoredProvisionalHitForRefinement() throws {
        let points = NativeAnchoredWheelHit.candidates(in: bounds)
        var queries = [CGPoint]()
        let chosen = NativeAnchoredWheelHit.select(
            points, expected: "anchor", allowProvisional: true, same: ==, canContinue: { _ in true },
            query: { candidate in
                queries.append(candidate.point)
                return (.success, candidate.source == .center ? "overlaid sibling" : "anchored content")
            }, belongs: { $0 == "anchored content" }, provisionalRole: { _ in kAXStaticTextRole })
        let result = try XCTUnwrap(chosen)
        XCTAssertEqual(queries.count, 2)
        XCTAssertNotEqual(result.candidate.source, .center)
        XCTAssertTrue(bounds.contains(result.candidate.point))
        XCTAssertEqual(result.observation.hit, "anchored content")
        XCTAssertEqual(result.basis, .rejected)
    }

    func testProvisionalWheelMemberUsesTheLeafReturnedAfterItsCachedWrapper() throws {
        let point = try XCTUnwrap(NativeAnchoredWheelHit.candidates(
            in: bounds, preferredLeafFrame: CGRect(x: 164, y: 124, width: 80, height: 18)).first)
        func belongs(_ hit: String) -> Bool { ["wrapper", "text leaf"].contains(hit) }
        func provisional(after refresh: String?) -> String? {
            NativeAnchoredWheelHit.select(
                [point], expected: "anchor", allowProvisional: true, same: ==, canContinue: { _ in true },
                query: { _ in
                    (.success, NativeAnchoredWheelHit.preferredLeafHit(
                        "wrapper", leaf: "text leaf", same: ==, isAncestor: { $0 == "wrapper" && $1 == "text leaf" },
                        refresh: { _ in refresh }))
                }, belongs: belongs)?.observation.hit
        }
        let member = try XCTUnwrap(provisional(after: "text leaf"))
        XCTAssertEqual(member, "text leaf")
        for (actual, basis) in [("text leaf", NativeElementHitSelection.Basis.exactHit), ("overlay", .rejected)] {
            let frozen = NativeAnchoredWheelHit.select(
                [point], expected: member, allowProvisional: false, same: ==, canContinue: { _ in true },
                query: { _ in (.success, actual) }, belongs: belongs)
            XCTAssertEqual(frozen?.basis, basis)
        }
        XCTAssertNil(provisional(after: "overlay"))
        XCTAssertEqual(provisional(after: nil), "wrapper")
    }

    func testUnrelatedOrExactHitDoesNotPollForThePreferredLeaf() {
        for hit in ["another control", "text leaf"] {
            let result = NativeAnchoredWheelHit.preferredLeafHit(
                hit, leaf: "text leaf", same: ==, isAncestor: { _, _ in false }, refresh: { _ in
                    XCTFail("Only a confirmed ancestor of this leaf may trigger another point read")
                    return nil
                })
            XCTAssertEqual(result, hit)
        }
    }

    func testInAnchorSliderDoesNotHideAnExactAnchorWheelPoint() throws {
        let points = NativeAnchoredWheelHit.candidates(in: bounds)
        func belongs(_ hit: String) -> Bool {
            let parents = ["slider": "anchor"]
            return NativeAnchoredWheelHit.belongs(
                hit, to: "anchor", same: ==, parent: { parents[$0] }, crossesBoundary: { _ in false },
                canContinue: { true })
        }
        var queries = [NativeElementHitSelection.Candidate.Source]()
        let chosen = NativeAnchoredWheelHit.select(
            points, expected: "anchor", allowProvisional: true, same: ==, canContinue: { _ in true },
            query: { candidate in
                queries.append(candidate.source)
                return (.success, candidate.source == .center ? "slider" : "anchor")
            }, belongs: belongs, provisionalRole: { $0 == "slider" ? kAXSliderRole : nil })
        let result = try XCTUnwrap(chosen)
        XCTAssertEqual(queries, [.center, .edge])
        XCTAssertEqual(result.observation.hit, "anchor")
        XCTAssertEqual(result.basis, .exactHit)
    }

    func testOnlyInAnchorSlidersDoNotExportAProvisionalWheelHit() throws {
        let points = NativeAnchoredWheelHit.candidates(in: bounds)
        var queries = 0
        let chosen = NativeAnchoredWheelHit.select(
            points, expected: "anchor", allowProvisional: true, same: ==, canContinue: { _ in true },
            query: { _ in
                queries += 1
                return (.success, "slider")
            }, belongs: { _ in true }, provisionalRole: { _ in kAXSliderRole })
        let result = try XCTUnwrap(chosen)
        XCTAssertEqual(queries, points.count)
        XCTAssertNil(result.observation.hit)
        XCTAssertEqual(result.basis, .rejected)
    }

    @MainActor func testRecoveredWheelPointFollowsOnlyTheRefinedMember() throws {
        let window = AXUIElementCreateApplication(24)
        let member = AXUIElementCreateApplication(25)
        let unit = NativeElementPointerUnit(application: .current, window: window, element: window,
                                             member: member, kind: .scroll, scrollAnchorRequired: true)
        let before = try unit.wheelCandidates(in: bounds, frozen: nil, retained: nil, preferredLeafFrame: nil)
        let center = try XCTUnwrap(before.first)
        let edge = try XCTUnwrap(before.dropFirst().first)
        let mapping = WindowGeometry.WindowMapping(id: 827, pid: 24, frame: bounds, title: nil, width: 360, height: 250)
        let geometry = NativeElementPointerUnit.Geometry(mapping: mapping, frame: bounds, visible: bounds,
                                                         candidate: edge, refreshedWheelHit: true)
        let binding = ["node": "requested", "surface": "window"]
        let proof = NativeElementPointerUnit.WheelPointHandoff(binding: binding, anchor: "anchor", host: "host",
                                                               member: "member", window: window, hit: member,
                                                               geometry: geometry)
        func actuator(node: String = "member", anchor: String = "anchor", host: String = "host") throws
            -> NativeInspectQuery.Actuator
        {
            try .init(["node": node, "relation": "scrollPointer", "anchor": anchor, "region": host])
        }
        let refined = try proof.apply(to: unit, binding: binding, actuator: actuator())
        XCTAssertTrue(refined.retainedWheelPoint?.refreshedWheelHit == true)
        let retained = try refined.wheelCandidates(
            in: bounds, frozen: refined.retainedWheelPoint, retained: nil, preferredLeafFrame: nil)
        XCTAssertEqual(retained, [edge])
        XCTAssertFalse(retained.contains(center))
        XCTAssertThrowsError(try refined.wheelCandidates(
            in: CGRect(x: bounds.midX, y: bounds.minY, width: bounds.width / 2, height: bounds.height),
            frozen: refined.retainedWheelPoint, retained: nil, preferredLeafFrame: nil))

        for mismatch in try [actuator(node: "other"), actuator(anchor: "other"), actuator(host: "other")] {
            let different = try proof.apply(to: unit, binding: binding, actuator: mismatch)
            XCTAssertNil(different.retainedWheelPoint)
        }
        XCTAssertNil(try proof.apply(to: unit, binding: ["node": "requested", "surface": "other"],
                                     actuator: actuator()).retainedWheelPoint)
        var differentMember = unit
        differentMember.member = window
        XCTAssertThrowsError(try proof.apply(to: differentMember, binding: binding, actuator: actuator()))
        XCTAssertEqual(try unit.wheelCandidates(in: bounds, frozen: nil, retained: nil, preferredLeafFrame: nil).first, center)
    }

    @MainActor func testRetainedWheelPointCanTryAnotherMemberPointBeforeItIsFrozen() throws {
        let window = AXUIElementCreateApplication(24)
        let member = AXUIElementCreateApplication(25)
        var unit = NativeElementPointerUnit(application: .current, window: window, element: window,
                                            member: member, kind: .scroll, scrollAnchorRequired: true)
        let points = NativeAnchoredWheelHit.candidates(in: bounds)
        let left = try XCTUnwrap(points.dropFirst().first)
        let mapping = WindowGeometry.WindowMapping(id: 827, pid: 24, frame: bounds, title: nil, width: 360, height: 250)
        let geometry = NativeElementPointerUnit.Geometry(mapping: mapping, frame: bounds, visible: bounds,
                                                         candidate: left, refreshedWheelHit: true)
        unit.retainedWheelPoint = geometry
        let memberFrame = bounds.insetBy(dx: 12, dy: 12)
        let beforeDispatch = try unit.wheelCandidates(
            in: bounds, frozen: nil, retained: unit.retainedWheelPoint, preferredLeafFrame: memberFrame)
        XCTAssertEqual(beforeDispatch.first, left)
        XCTAssertEqual(Array(beforeDispatch.dropFirst()), [points[3], points[4], points[2]])
        XCTAssertEqual(try unit.wheelCandidates(
            in: bounds, frozen: geometry, retained: nil, preferredLeafFrame: memberFrame), [left])
        XCTAssertEqual(try unit.wheelCandidates(
            in: bounds, frozen: nil, retained: unit.retainedWheelPoint, preferredLeafFrame: nil), [left])
    }

    @MainActor func testLostClippedWheelOpeningReturnsToOrdinaryCandidatesBeforeFreezing() throws {
        let window = AXUIElementCreateApplication(24)
        var unit = NativeElementPointerUnit(application: .current, window: window, element: window,
                                            member: window, kind: .scroll, scrollAnchorRequired: true)
        let content = CGRect(x: 130, y: 80, width: 185, height: 155)
        let blocker = CGRect(x: 130, y: 90, width: 168, height: 145)
        let strip = try XCTUnwrap(NativeAnchoredWheelHit.clippedOpening(in: bounds, content: content, blocker: blocker))
        let mapping = WindowGeometry.WindowMapping(id: 827, pid: 24, frame: bounds, title: nil, width: 360, height: 250)
        let old = NativeElementPointerUnit.Geometry(
            mapping: mapping, frame: bounds, visible: bounds, candidate: strip, refreshedWheelHit: true)
        unit.retainedWheelPoint = old

        let stillClipped = try unit.usableWheelPoint(in: bounds, frozen: nil) { content }
        XCTAssertEqual(stillClipped?.candidate, strip)
        XCTAssertEqual(try unit.wheelCandidates(
            in: bounds, frozen: nil, retained: stillClipped, preferredLeafFrame: nil), [strip])
        let widened = content.insetBy(dx: -15, dy: 0)
        let current = try unit.usableWheelPoint(in: bounds, frozen: nil) { widened }
        XCTAssertNil(current)
        let ordinary = try unit.wheelCandidates(in: bounds, frozen: nil, retained: current, preferredLeafFrame: nil)
        XCTAssertEqual(ordinary, NativeAnchoredWheelHit.candidates(in: bounds))
        XCTAssertFalse(ordinary.contains(strip))
        XCTAssertThrowsError(try unit.usableWheelPoint(in: bounds, frozen: old) { widened }) {
            XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
        }
    }

    func testSliderRefreshPermitsOneMorePollForTheSameCoarseObject() {
        var refresh = NativeAnchoredWheelHit.RefreshAllowance<String>.initial
        XCTAssertTrue(refresh.permits("coarse", same: ==))
        refresh.begin()
        refresh.recordReplacement(of: "coarse", provisionalRole: kAXSliderRole)
        XCTAssertFalse(refresh.permits("other coarse", same: ==))
        XCTAssertTrue(refresh.permits("coarse", same: ==))
        refresh.begin()
        refresh.recordReplacement(of: "coarse", provisionalRole: kAXSliderRole)
        XCTAssertFalse(refresh.permits("coarse", same: ==))
    }

    func testOrdinaryOrUnknownRefreshDoesNotAllowAnotherPoll() {
        for role in [kAXStaticTextRole, nil] {
            var refresh = NativeAnchoredWheelHit.RefreshAllowance<String>.initial
            refresh.begin()
            refresh.recordReplacement(of: "coarse", provisionalRole: role)
            XCTAssertFalse(refresh.permits("coarse", same: ==))
        }
    }

    func testArmedSliderRefreshStopsAtTheSearchDeadline() {
        var queries = [NativeElementHitSelection.Candidate.Source]()
        var refresh = NativeAnchoredWheelHit.RefreshAllowance<String>.initial
        let result = NativeAnchoredWheelHit.select(
            NativeAnchoredWheelHit.candidates(in: bounds), expected: "anchor", allowProvisional: true,
            same: ==, canContinue: { _ in queries.isEmpty }, query: { candidate in
                queries.append(candidate.source)
                refresh.begin()
                refresh.recordReplacement(of: "coarse", provisionalRole: kAXSliderRole)
                return (.success, "slider")
            }, belongs: { _ in true }, provisionalRole: { _ in kAXSliderRole })
        XCTAssertTrue(refresh.permits("coarse", same: ==))
        XCTAssertEqual(queries, [.center])
        XCTAssertNil(result?.observation.hit)
    }

    func testDeclaredMemberCannotDispatchOutsideTheOriginalAnchor() throws {
        let point = try XCTUnwrap(NativeAnchoredWheelHit.candidates(in: bounds).first)
        let chosen = NativeAnchoredWheelHit.select(
            [point], expected: "retained member", allowProvisional: false, same: ==, canContinue: { _ in true },
            query: { _ in (.success, "retained member") }, belongs: { _ in false })
        let result = try XCTUnwrap(chosen)
        XCTAssertEqual(result.candidate, point)
        XCTAssertNil(result.observation.hit)
        XCTAssertEqual(result.basis, .rejected)
    }

    func testAnExactInAnchorHitIsReadyAtTheFrozenPoint() throws {
        let point = try XCTUnwrap(NativeAnchoredWheelHit.candidates(in: bounds).first)
        let result = NativeAnchoredWheelHit.select(
            [point], expected: "retained member", allowProvisional: false, same: ==, canContinue: { _ in true },
            query: { _ in (.success, "retained member") }, belongs: { _ in true })
        XCTAssertEqual(result?.candidate, point)
        XCTAssertEqual(result?.basis, .exactHit)
    }

    func testBoundedSearchAvoidsAnUnverifiedScrollbarEdgeAndStillFindsInteriorContent() throws {
        let points = NativeAnchoredWheelHit.candidates(in: bounds)
        let right = CGRect(x: bounds.maxX - 10, y: bounds.minY, width: 10, height: bounds.height)
        let left = CGRect(x: bounds.minX, y: bounds.minY, width: 28, height: bounds.height)
        func hit(in exposed: CGRect) -> NativeAnchoredWheelHit.Selection<String>? {
            NativeAnchoredWheelHit.select(
                points, expected: "original region", allowProvisional: true, same: ==, canContinue: { _ in true },
                query: { point in (.success, exposed.contains(point.point) ? "original region" : "overlay") },
                belongs: { $0 == "original region" })
        }
        // The installed SDK reached this narrow right strip, but Chromium
        // used the ancestor's overlaid scrollbar despite the exact AX hit.
        XCTAssertEqual(hit(in: right)?.basis, .rejected)
        let inside = try XCTUnwrap(hit(in: left))
        XCTAssertEqual(inside.basis, .exactHit)
        XCTAssertTrue(left.contains(inside.candidate.point))
        XCTAssertEqual(points.count, 5)
    }

    func testNestedAndForeignPathsAreNotInsideTheAnchor() {
        let parents = ["plain leaf": "anchor", "nested leaf": "independent region", "independent region": "anchor",
                       "overlay": "shared broad scroll host", "anchor": "shared broad scroll host"]
        func inside(_ hit: String) -> Bool {
            NativeAnchoredWheelHit.belongs(hit, to: "anchor", same: ==, parent: { parents[$0] },
                crossesBoundary: { ["independent region", "shared broad scroll host"].contains($0) },
                canContinue: { true })
        }
        XCTAssertTrue(inside("anchor"))
        XCTAssertTrue(inside("plain leaf"))
        XCTAssertFalse(inside("independent region"))
        XCTAssertFalse(inside("nested leaf"))
        XCTAssertFalse(inside("overlay"))
    }

    func testRendererReplyCanReplaceAnApproximateSiblingHit() {
        var replies = ["overlay", "inner content"].makeIterator()
        let refreshed = NativeAnchoredWheelHit.changedHit(
            from: "overlay", same: ==, canContinue: { true }, read: { replies.next() }, pause: {})
        XCTAssertEqual(refreshed, "inner content")
    }

    func testUnchangingBlockerOrUnavailableReplyDoesNotQualify() {
        for reply in ["overlay", nil] {
            var remaining = 4
            let refreshed = NativeAnchoredWheelHit.changedHit(
                from: "overlay", same: ==, canContinue: { remaining > 0 }, read: { reply },
                pause: { remaining -= 1 })
            XCTAssertNil(refreshed)
        }
    }

    func testOriginalLeafPrefersOnlyItsExposedIntersectionWithTheRegion() {
        let leaf = CGRect(x: 110, y: 125, width: 70, height: 24)
        let ordinary = NativeAnchoredWheelHit.candidates(in: bounds)
        let preferred = NativeAnchoredWheelHit.candidates(in: bounds, preferredLeafFrame: leaf)
        XCTAssertEqual(preferred.first?.point, CGPoint(x: 160, y: 137))
        XCTAssertEqual(Array(preferred.dropFirst()), ordinary)
        let outside = CGRect(x: 90, y: 150, width: 25, height: 10)
        XCTAssertEqual(NativeAnchoredWheelHit.candidates(in: bounds, preferredLeafFrame: outside), ordinary)
    }
}
