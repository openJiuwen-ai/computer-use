// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeElementSiblingExposureTests: XCTestCase {
    private typealias HitSelection = NativeElementHitSelection
    private let bounds = CGRect(x: 50, y: 60, width: 40, height: 30)
    private let sibling = CGRect(x: 53, y: 50, width: 100, height: 100)

    private var standardCandidates: [HitSelection.Candidate] {
        HitSelection.candidates(bounds: bounds, activationPoint: nil)
    }

    private func observation(
        _ relation: NativeElementHitEvidence.Relation, covering: CGRect? = nil
    ) -> HitSelection.Observation<String> {
        .init(evidence: .result(.success, relation: relation), hit: relation.rawValue, foreground: false,
              confirmedSiblingFrame: covering)
    }

    func testDirectDragChildOnlyRefinesAnOriginalWindowRoot() {
        let center = HitSelection.Candidate(point: CGPoint(x: bounds.midX, y: bounds.midY), source: .center)
        let disjoint = CGRect(x: 10, y: 20, width: 10, height: 10)
        for (relation, siblings, expected) in [
            (NativeElementHitEvidence.Relation.windowRoot, [disjoint], "directDragChildGeometry"),
            (.windowRoot, [disjoint, sibling], "rejected"),
            (.otherControl, [disjoint], "rejected"),
            (.target, [sibling], "exactHit"),
        ] {
            let selected = HitSelection.select([center], canContinue: { _ in true }, query: { _ in
                .init(evidence: .result(.success, relation: relation), hit: relation.rawValue, foreground: false,
                      uniqueDirectDragChild: HitSelection.uniqueDirectDragChild(
                          at: center.point, selected: bounds, siblings: siblings))
            })
            XCTAssertEqual(selected?.basis.rawValue, expected)
        }
    }

    func testDirectDragChildAcceptsProvedStripAfterCoarseCenterConflict() {
        let centerCover = CGRect(x: 64, y: 60, width: 14, height: 30)
        let destination = CGPoint(x: 110, y: 75)
        let exposed = HitSelection.exposedDirectDragChild(
            avoiding: [centerCover], in: bounds, coveredCenter: CGPoint(x: 70, y: 75), toward: destination)
        XCTAssertEqual(exposed?.point, CGPoint(x: 57, y: 75))
        XCTAssertNil(HitSelection.exposedDirectDragChild(
            avoiding: [centerCover], in: bounds, coveredCenter: CGPoint(x: 57, y: 75), toward: destination))
        let selected = selectDirectDragChild(siblings: [centerCover], exposed: exposed, exposedRelation: .windowRoot)
        XCTAssertEqual(selected?.basis, .directDragChildGeometry)
        XCTAssertEqual(selected?.candidate, exposed)
    }

    func testDirectDragChildPrefersTheNearerOfTwoEqualStrips() {
        let centerCover = CGRect(x: 64, y: 60, width: 12, height: 30)
        let exposed = HitSelection.exposedDirectDragChild(
            avoiding: [centerCover], in: bounds, coveredCenter: CGPoint(x: 70, y: 75),
            toward: CGPoint(x: 110, y: 75))
        XCTAssertEqual(exposed?.point, CGPoint(x: 83, y: 75))
    }

    func testDragDestinationUsesOnlyAConfirmedUncoveredPointInItsOriginalElement() {
        let center = CGPoint(x: 334.5, y: 107)
        let destination = CGRect(x: 274, y: 94, width: 121, height: 26)
        let competing = CGRect(x: 306, y: 94, width: 57, height: 26)
        let exposed = CGPoint(x: 290, y: 107)
        XCTAssertEqual(HitSelection.refinedDragDestination(
            center: center, in: destination, avoiding: [competing], confirms: { $0 == exposed }), exposed)
        let otherExposed = CGPoint(x: 379, y: 107)
        XCTAssertEqual(HitSelection.refinedDragDestination(
            center: center, in: destination, avoiding: [competing], confirms: { $0 == otherExposed }), otherExposed)
        XCTAssertNil(HitSelection.refinedDragDestination(
            center: center, in: destination, avoiding: [competing], confirms: { _ in false }))
        XCTAssertNil(HitSelection.refinedDragDestination(
            center: center, in: destination, avoiding: [destination], confirms: { _ in
                XCTFail("A completely covered destination has no independently qualified alternative")
                return false
            }))
    }

    func testDropCenterStaysAvailableForUnknownAndCoarseHits() {
        let center = CGPoint(x: bounds.midX, y: bounds.midY)
        for result: HitSelection.DragDestinationHit in [.unknown, .window, .target] {
            for point in [nil, center] {
                let selected = HitSelection.dragDestination(
                    in: bounds, retaining: point, requiresConfirmation: false,
                    hit: { _, _ in result }, windowLayout: { _ in nil })
                XCTAssertEqual(selected, center)
            }
        }
        XCTAssertEqual(HitSelection.dragDestination(
            in: bounds, retaining: nil, requiresConfirmation: false, hit: { _, _ in .window },
            windowLayout: { _ in (self.bounds, [self.bounds]) }), center)
    }

    func testCompetingDropCanFindTheTargetInsideAnOverlappingAXFrame() {
        let visible = CGPoint(x: bounds.maxX - 4, y: bounds.midY)
        let selected = HitSelection.dragDestination(
            in: bounds, retaining: nil, requiresConfirmation: false,
            hit: { point, _ in point == visible ? .target : .competing(self.bounds) },
            windowLayout: { _ in nil })
        XCTAssertEqual(selected, visible)
        XCTAssertNil(HitSelection.dragDestination(
            in: bounds, retaining: nil, requiresConfirmation: false,
            hit: { _, discover in discover ? .competing(self.bounds) : .unknown },
            windowLayout: { _ in nil }))
    }

    func testFrozenCenterThatNowHitsAnotherDropControlIsNeverMovedOrDispatched() {
        let center = CGPoint(x: bounds.midX, y: bounds.midY)
        var probes = [CGPoint]()
        XCTAssertNil(HitSelection.dragDestination(
            in: bounds, retaining: center, requiresConfirmation: false, hit: { point, _ in
                probes.append(point)
                return point == center ? .competing(self.sibling) : .target
            }, windowLayout: { _ in nil }))
        XCTAssertEqual(probes, [center])
    }

    func testNestedDropConflictNeedsAnIndependentBranchInTheRetainedWindow() {
        let parents = [
            "other": "wrapper", "wrapper": "group", "caption": "target",
            "target": "group", "group": "window", "foreign": "otherWindow"
        ]
        func independent(_ hit: String) -> Bool {
            HitSelection.sharesIndependentContentBranch(
                hit, targetPath: ["target", "group", "window"], same: ==,
                parent: { parents[$0] }, isContentRoot: { $0 == "window" })
        }
        XCTAssertTrue(independent("other"))
        for inconclusive in ["target", "group", "window", "caption", "foreign", "unknown"] {
            XCTAssertFalse(independent(inconclusive), inconclusive)
        }
    }

    func testPreviouslyExposedDropPointRetainsItsProofBeforePress() {
        let point = CGPoint(x: bounds.minX + 1, y: bounds.midY)
        for (result, expected): (HitSelection.DragDestinationHit, CGPoint?) in [
            (.unknown, nil), (.competing(bounds), nil), (.window, point), (.target, point)
        ] {
            XCTAssertEqual(HitSelection.dragDestination(
                in: bounds, retaining: point, requiresConfirmation: true, hit: { _, _ in result },
                windowLayout: { _ in (self.bounds, [self.sibling]) }), expected)
        }
    }

    func testDirectDragChildStripCannotOverrideASameWindowControlHit() {
        let centerCover = CGRect(x: 64, y: 60, width: 14, height: 30)
        let exposed = HitSelection.Candidate(point: CGPoint(x: 57, y: 75), source: .exposedStrip)
        let selected = selectDirectDragChild(siblings: [centerCover], exposed: exposed, exposedRelation: .otherControl)
        XCTAssertEqual(selected?.basis, .rejected)
    }

    func testDirectDragChildFullyCoveredBySiblingsHasNoSourcePoint() {
        let left = CGRect(x: 50, y: 60, width: 20, height: 30)
        let right = CGRect(x: 70, y: 60, width: 20, height: 30)
        XCTAssertNil(HitSelection.exposedDirectDragChild(
            avoiding: [left, right], in: bounds, coveredCenter: CGPoint(x: 70, y: 75),
            toward: CGPoint(x: 110, y: 75)))
        let selected = selectDirectDragChild(siblings: [left, right], exposed: nil, exposedRelation: .windowRoot)
        XCTAssertEqual(selected?.basis, .rejected)
        XCTAssertEqual(selected?.candidate.source, .center)
    }

    private func selectDirectDragChild(
        siblings: [CGRect], exposed: HitSelection.Candidate?, exposedRelation: NativeElementHitEvidence.Relation
    ) -> HitSelection.Selection<String>? {
        var candidates = HitSelection.candidates(bounds: bounds, activationPoint: nil, expand: false)
        if let exposed { candidates.append(exposed) }
        return HitSelection.select(candidates, canContinue: { _ in true }, query: { candidate in
            let relation: NativeElementHitEvidence.Relation = candidate.source == .center ? .windowRoot : exposedRelation
            return .init(evidence: .result(.success, relation: relation), hit: relation.rawValue, foreground: false,
                         uniqueDirectDragChild: HitSelection.uniqueDirectDragChild(
                             at: candidate.point, selected: bounds, siblings: siblings))
        })
    }

    func testFrozenDirectChildDoesNotDowngradeToUnconfirmedGeometry() {
        let point = CGPoint(x: bounds.midX, y: bounds.midY)
        let mapping = WindowGeometry.WindowMapping(id: 1, pid: 2, frame: bounds, title: nil, width: 40, height: 30)
        let original = NativeElementPointerUnit.Geometry(
            mapping: mapping, frame: bounds, visible: bounds,
            candidate: .init(point: point, source: .center), usedDirectChildDragGeometry: true)
        XCTAssertFalse(original.permitsFrozenDispatch(
            from: original, basis: .backgroundGeometry, preservesFrame: false, kind: .drag, exactOriginalHit: false))
        XCTAssertTrue(original.permitsFrozenDispatch(
            from: original, basis: .directDragChildGeometry, preservesFrame: false, kind: .drag, exactOriginalHit: false))
        XCTAssertTrue(original.permitsFrozenDispatch(
            from: original, basis: .exactHit, preservesFrame: false, kind: .drag, exactOriginalHit: true))
    }

    func testThinExposedStripFindsOriginalControl() throws {
        XCTAssertTrue(standardCandidates.allSatisfy { sibling.contains($0.point) })
        let selected = try XCTUnwrap(HitSelection.select(
            standardCandidates, canContinue: { _ in true }, siblingSearchBounds: bounds,
            query: { candidate in
                sibling.contains(candidate.point) ? observation(.otherWindow, covering: sibling) : observation(.target)
            }))
        XCTAssertEqual(selected.candidate.source, .exposedStrip)
        XCTAssertEqual(selected.candidate.point, CGPoint(x: 51.5, y: 75))
        XCTAssertEqual(selected.basis, .exactHit)
    }

    func testSecondSiblingCanRefineExposedStrip() throws {
        let nextSibling = CGRect(x: 49, y: 69, width: 5, height: 35)
        let selected = try XCTUnwrap(HitSelection.select(
            standardCandidates, canContinue: { _ in true }, siblingSearchBounds: bounds,
            query: { candidate in
                if sibling.contains(candidate.point) { return observation(.otherWindow, covering: sibling) }
                if nextSibling.contains(candidate.point) { return observation(.otherWindow, covering: nextSibling) }
                return observation(.ownedControlPart)
            }))
        XCTAssertEqual(selected.candidate.source, .exposedStrip)
        XCTAssertEqual(selected.candidate.point, CGPoint(x: 51.5, y: 64.5))
        XCTAssertEqual(selected.basis, .ownedControlPart)
    }

    func testExposedStripStillRejectsOtherControlInOriginalWindow() {
        var exposedQueries = 0
        let selected = HitSelection.select(
            standardCandidates, canContinue: { _ in true }, siblingSearchBounds: bounds,
            query: { candidate in
                if candidate.source == .exposedStrip { exposedQueries += 1 }
                return sibling.contains(candidate.point)
                    ? observation(.otherWindow, covering: sibling) : observation(.otherControl)
            })
        XCTAssertEqual(exposedQueries, 1)
        XCTAssertEqual(selected?.candidate.source, .center)
        XCTAssertEqual(selected?.basis, .backgroundGeometry)
    }

    func testUnknownSiblingFullCoverageAndExpiredBudgetDoNotQueryNewPoints() {
        for (covering, canProbe): (CGRect?, Bool) in [(nil, true), (bounds, true), (sibling, false)] {
            var queries = [HitSelection.Candidate]()
            let selected = HitSelection.select(
                standardCandidates, canContinue: { canProbe || $0.source != .exposedStrip },
                siblingSearchBounds: bounds,
                query: {
                    queries.append($0)
                    return observation(.otherWindow, covering: covering)
                })
            XCTAssertEqual(queries, standardCandidates)
            XCTAssertEqual(selected?.candidate.source, .center)
        }
    }
}
