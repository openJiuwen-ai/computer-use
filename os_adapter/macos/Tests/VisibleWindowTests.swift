// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class VisibleWindowTests: XCTestCase {
    @MainActor func testVisibleEditorWithAnEmptyScalarSuppliesTheRangeBackedDocument() throws {
        let frame = CGRect(x: 2, y: 2, width: 96, height: 24)
        let slot = VisibleWindow.Slot(AXUIElementCreateApplication(getpid()), parent: 0,
                                      scope: .init(viewport: .infinite, displays: [frame]))
        let api = AXTextContentReader.API(
            names: { _ in (.success, [kAXStringForRangeParameterizedAttribute] as CFArray) },
            string: { _, range in
                XCTAssertEqual(range.location, 0)
                XCTAssertEqual(range.length, 10)
                return (.success, "2032/04/23" as CFString)
            }, count: { _ in (.success, NSNumber(value: 10)) })
        var error = AXError.attributeUnsupported
        let absent = try XCTUnwrap(AXValueCreate(.axError, &error))
        for (role, value) in [(kAXIncrementorRole, "" as CFTypeRef), (kAXTextFieldRole, absent as CFTypeRef)] {
            let packet = AXAttributeReader.Packet(fields: ["AXSubrole", "AXValue"], raw: [absent, value] as CFArray)
            let facts = try slot.editorText(role: role, frame: frame, packet: packet,
                                            until: .infinity, api: api, hidden: { _ in .unsupported })
            let result = facts.first { ($0["key"] as? [String]) == ["macos.ax", "AXStringForRange"] }
            XCTAssertEqual((result?["value"] as? [String: Any])?["data"] as? String, "2032/04/23")
        }
    }

    @MainActor func testVisibleEditorSkipsHiddenSecureUnclassifiedAndAlreadyValuedControls() throws {
        let frame = CGRect(x: 2, y: 2, width: 96, height: 24)
        let slot = VisibleWindow.Slot(AXUIElementCreateApplication(getpid()), parent: 0,
                                      scope: .init(viewport: .infinite, displays: [frame]))
        var error = AXError.cannotComplete
        let unreadable = try XCTUnwrap(AXValueCreate(.axError, &error))
        let api = AXTextContentReader.API(count: { _ in XCTFail("unexpected text probe"); return (.failure, nil) })
        var visibilityChecks = 0
        func check(role: String = kAXTextFieldRole, bounds: CGRect? = nil, subrole: Any = "AXSearchField",
                   value: Any = "", deadline: TimeInterval = .infinity,
                   hidden: AXRead<CFTypeRef> = .unsupported) throws {
            let packet = AXAttributeReader.Packet(fields: ["AXSubrole", "AXValue"], raw: [subrole, value] as CFArray)
            let facts = try slot.editorText(role: role, frame: bounds ?? frame, packet: packet,
                                            until: deadline, api: api, hidden: { _ in
                visibilityChecks += 1
                return hidden
            })
            XCTAssertTrue(facts.isEmpty)
        }
        try check(role: kAXButtonRole)
        try check(bounds: .zero)
        try check(bounds: frame.offsetBy(dx: 100, dy: 0))
        try check(subrole: kAXSecureTextFieldSubrole)
        try check(subrole: unreadable)
        try check(value: unreadable)
        try check(value: "already visible")
        try check(deadline: 0)
        XCTAssertEqual(visibilityChecks, 0)
        try check(hidden: .value(kCFBooleanTrue))
        try check(hidden: .unavailable(.cannotComplete))
        XCTAssertEqual(visibilityChecks, 2)
    }

    @MainActor func testOnlyInvalidatedDescendantsRestartTheViewportOnceWithinItsBudget() throws {
        var attempts = 0
        func read(_ status: AXError, parent: Int? = 0, deadline: TimeInterval = .infinity,
                  replaced: Bool = true) throws -> String? {
            attempts = 0
            return try VisibleWindow.collect(until: deadline) {
                attempts += 1
                if attempts > 1 && replaced { return "new row" }
                let slot = VisibleWindow.Slot(
                    AXUIElementCreateApplication(getpid()), parent: parent,
                    scope: .init(viewport: .infinite, displays: []))
                slot.status = status
                return try slot.packet(["AXRole"], until: deadline).map { _ in "old row" }
            }
        }
        XCTAssertEqual(try read(.invalidUIElement), "new row")
        XCTAssertEqual(attempts, 2)
        XCTAssertNil(try read(.invalidUIElement, replaced: false))
        XCTAssertEqual(attempts, 2)
        XCTAssertNil(try read(.invalidUIElement, parent: nil))
        XCTAssertEqual(attempts, 1)
        XCTAssertNil(try read(.invalidUIElement, deadline: 0))
        XCTAssertEqual(attempts, 1)
        XCTAssertNil(try read(.cannotComplete))
        XCTAssertEqual(attempts, 1)
        XCTAssertNil(try read(.apiDisabled))
        XCTAssertEqual(attempts, 1)
        XCTAssertThrowsError(try VisibleWindow.collect(until: .infinity) { () -> String? in
            throw CancellationError()
        }) { XCTAssertTrue($0 is CancellationError) }
    }

    func testOnlyFeedbackOnAConfirmedOutlineCanShortenSecondaryBranches() {
        let path = VisibleWindow.outlinePath(root: 0, focused: 2, role: { _ in "AXOutline" }, parent: { $0 - 1 })
        XCTAssertEqual(path, [1, 2])
        XCTAssertFalse(VisibleWindow.secondaryBranch(role: "AXOutline", node: 1, outlinePath: path))
        XCTAssertFalse(VisibleWindow.secondaryBranch(role: "AXOutline", node: 2, outlinePath: path))
        XCTAssertTrue(VisibleWindow.secondaryBranch(role: "AXOutline", node: 3, outlinePath: path))
        XCTAssertTrue(VisibleWindow.secondaryBranch(role: "AXToolbar", node: 4, outlinePath: path))
        XCTAssertFalse(VisibleWindow.secondaryBranch(role: "AXSheet", node: 5, outlinePath: path))
        XCTAssertFalse(VisibleWindow.secondaryBranch(role: "AXToolbar", node: 4, outlinePath: []))
        XCTAssertTrue(VisibleWindow.outlinePath(
            root: 0, focused: 2, role: { _ in "AXOutline" }, parent: { _ in 2 }).isEmpty)
        XCTAssertTrue(VisibleWindow.outlinePath(
            root: 0, focused: 2, role: { _ in "AXOutline" }, parent: { _ in nil }).isEmpty)
        XCTAssertTrue(VisibleWindow.outlinePath(
            root: 0, focused: 2, role: { _ in "AXTextField" }, parent: { $0 - 1 }).isEmpty)
    }

    @MainActor func testUnsupportedValueIsRetriedOnlyOnItsOwnObject() throws {
        let slot = VisibleWindow.Slot(
            AXUIElementCreateApplication(getpid()), parent: 1, scope: .init(viewport: .infinite, displays: []))
        let fields = ["AXRole", "AXValueDescription", "AXValue", "AXChildren", "AXTitleUIElement"]
        let accepted = ["AXRole", "AXValueDescription", "AXChildren", "AXTitleUIElement"]
        let deadline = ProcessInfo.processInfo.systemUptime + 5
        var calls = [[String]]()
        let api = AXAttributeReader.API(batch: { element, keys in
            XCTAssertTrue(CFEqual(element, slot.element))
            calls.append(keys)
            if keys.contains("AXValue") { return (.attributeUnsupported, nil) }
            return (.success, keys as CFArray)
        })
        slot.status = .cannotComplete
        XCTAssertNil(try slot.packet(fields, until: deadline, api: api))
        slot.status = .attributeUnsupported
        XCTAssertNil(try slot.packet(fields, until: 0, api: api))
        XCTAssertTrue(calls.isEmpty)
        let packet = try XCTUnwrap(slot.packet(fields, until: deadline, api: api))
        XCTAssertEqual(packet.fields, accepted)
        XCTAssertEqual(packet.raw as? [String], accepted)
        XCTAssertEqual(calls.last, accepted)
    }

    func testLargeOutlinesKeepThePrimaryColumnAndAllCellsOfSelectedRows() {
        XCTAssertEqual(VisibleWindow.foregroundCount(4, unselectedOutlineRow: true) { _ in false }, 1)
        XCTAssertEqual(VisibleWindow.foregroundCount(4) { _ in false }, 4)
        XCTAssertEqual(VisibleWindow.foregroundCount(2, unselectedOutlineRow: true) { _ in false }, 2)
    }

    func testDenseGenericLeavesLeaveRoomForDeeperControls() {
        var sampled = [Int]()
        let prefix = VisibleWindow.foregroundCount(130) { sampled.append($0); return true }
        XCTAssertGreaterThan(prefix, 0)
        XCTAssertLessThanOrEqual(prefix, 6)
        XCTAssertTrue(sampled.contains(129))
        XCTAssertEqual(VisibleWindow.foregroundCount(130) { $0 != 129 }, 130)
        XCTAssertEqual(VisibleWindow.foregroundCount(300) { _ in false }, 300)
        XCTAssertEqual(VisibleWindow.foregroundCount(60) { _ in XCTFail(); return true }, 60)
        XCTAssertEqual(VisibleWindow.foregroundCount(130, lookup: true) { _ in XCTFail(); return true }, 130)
        XCTAssertEqual(VisibleWindow.foregroundCount(7, unselectedOutlineRow: true, lookup: true) { _ in false }, 7)
    }

    func testOnlyKnownClippingRegionsConstrainDescendants() {
        let display = CGRect(x: -1200, y: 0, width: 1200, height: 800)
        let window = VisibleWindow.Scope(viewport: display, displays: [display])
        let toolbar = CGRect(x: -500, y: 10, width: 300, height: 40)
        let item = CGRect(x: -500, y: 200, width: 120, height: 30)
        XCTAssertTrue(window.childScope(role: "AXGroup", frame: toolbar).intersects(item))
        XCTAssertFalse(window.childScope(role: "AXScrollArea", frame: toolbar).intersects(item))
        XCTAssertTrue(window.intersects(nil))
        XCTAssertTrue(window.intersects(.zero))
        XCTAssertTrue(window.intersects(CGRect(x: -5, y: 20, width: 20, height: 10)))
        XCTAssertFalse(window.intersects(CGRect(x: 0, y: 20, width: 20, height: 10)))
    }

    func testChildFailuresDoNotCertifyAnEmptyBranch() throws {
        func value(_ error: AXError) throws -> AXValue {
            var code = error
            return try XCTUnwrap(AXValueCreate(.axError, &code))
        }
        XCTAssertTrue(try VisibleWindow.childArray(value(.attributeUnsupported))?.isEmpty == true)
        XCTAssertTrue(try VisibleWindow.childArray(value(.noValue))?.isEmpty == true)
        XCTAssertNil(try VisibleWindow.childArray(value(.cannotComplete)))
        XCTAssertNil(VisibleWindow.childArray(["malformed"] as NSArray))
    }

    func testOnlyTheFocusedSlotNeedsTheExpensiveFocusedGetterWhenFocusIsKnown() {
        XCTAssertNil(VisibleWindow.focusIndex([1, 2, 3], focused: 4))
        XCTAssertEqual(VisibleWindow.focusIndex([1, 2, 3], focused: 2), 1)
    }

    func testLiveWebResultsKeepOrderAndAddAnOutOfFlowHitWithoutProbingEveryRow() {
        let viewport = CGRect(x: 0, y: 85, width: 1728, height: 1032)
        let rows = (0..<60).map { n in
            CGRect(x: 10 + n % 6 * 100, y: 164 + n / 6 * 30, width: 96, height: 27)
        }
        let moved = CGRect(x: 732, y: 297, width: 96, height: 26)
        let points = VisibleBranchIndex.probes(controls: rows, viewport: viewport)
        XCTAssertTrue(points.prefix(8).contains(where: moved.contains),
                      "Short provider stalls should not starve every hit beyond the first column")
        XCTAssertTrue(points.allSatisfy(viewport.contains))
        XCTAssertLessThanOrEqual(points.count, 32)
        let buttons = Array(0..<3000)
        let slice = VisibleBranchIndex.viewportMembers(
            buttons, visible: Set(60..<120), supplement: [1751, 60, 9999])
        XCTAssertEqual(slice, Array(60..<120) + [1751])
        XCTAssertNil(VisibleBranchIndex.viewportMembers(buttons, visible: [9000], supplement: []))
    }

    func testAStationaryListCanHaveOneControlMoveIntoView() {
        XCTAssertFalse(VisibleBranchIndex.canReuse(clipped: false, layout: 2, previous: 1, sameVisible: true))
        XCTAssertFalse(VisibleBranchIndex.canReuse(clipped: false, layout: nil, previous: nil, sameVisible: true))
        XCTAssertFalse(VisibleBranchIndex.canReuse(clipped: false, layout: 1, previous: 1, sameVisible: false))
        XCTAssertTrue(VisibleBranchIndex.canReuse(clipped: false, layout: 1, previous: 1, sameVisible: true))
        let view = CGRect(x: -700, y: 200, width: 700, height: 600)
        XCTAssertTrue(VisibleBranchIndex.edge(CGRect(x: -620, y: 799, width: 40, height: 1), in: view))
        XCTAssertFalse(VisibleBranchIndex.edge(CGRect(x: -620, y: 380, width: 40, height: 1), in: view))
    }

    func testVisibleTablePreservesHeaderAndSiblingsAndFallsBackOnConflictingRows() {
        let source = ["filter", "column", "row1", "row2", "sort"]
        func read(_ visible: [String]) -> [String] {
            VisibleWindow.tableChildren(source, visible: visible, rows: ["row1", "row2"], columns: ["column"],
                                        header: "header")
        }
        XCTAssertEqual(read(["row2"]), ["filter", "sort", "header", "row2"])
        XCTAssertEqual(read([]), source)
        XCTAssertEqual(read(["unknown"]), source)
    }
}
