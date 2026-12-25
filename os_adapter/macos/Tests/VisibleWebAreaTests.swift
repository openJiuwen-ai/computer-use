// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class VisibleWebAreaTests: XCTestCase {
    private typealias Element = AXUIElement
    private let root = AXUIElementCreateApplication(101)
    private let group = AXUIElementCreateApplication(102)
    private let button = AXUIElementCreateApplication(103)
    private let text = AXUIElementCreateApplication(104)
    private let other = AXUIElementCreateApplication(105)

    @MainActor private func plan(
        _ results: [Element], budget: Int = 20, parent: Element? = nil,
        record: (Element, [String]) -> Void = { _, _ in }
    ) throws -> VisibleWebArea? {
        let keys = ["AXRole", "AXTitle", "AXHelp", "AXPlaceholderValue", "AXModal", "AXDisclosing",
                    "AXValueDescription", "AXChildren", "AXVisibleChildren", "AXTitleUIElement"]
        return try VisibleWebArea.collect(
            root: root, children: [group, button], hits: results, excluding: [root], remaining: budget,
            ordinary: keys, complete: keys + ["AXFocused"], focused: button,
            scope: .init(viewport: .infinite, displays: []), until: .infinity
        ) { slots, ordinary, complete, focused, _ in
            for (i, slot) in slots.enumerated() {
                let el = slot.element, fields = i == focused ? complete : ordinary
                record(el, fields)
                let data: [AnyObject] = fields.map { key in
                    switch key {
                    case "AXRole":
                        if el == self.group { return "AXGroup" as NSString }
                        return (el == self.text ? "AXStaticText" : "AXButton") as NSString
                    case "AXChildren": return (el == self.group ? [self.text] : []) as NSArray
                    case "AXParent": return el == self.text ? (parent ?? self.group) : self.root
                    default: return NSNull()
                    }
                }
                slot.raw = data as CFArray
                slot.status = .success
            }
        }
    }

    @MainActor func testNestedWebResultsRecoverAncestorsOnceInProviderOrder() throws {
        var samples = [Element]()
        let web = try XCTUnwrap(plan([button, text, button]) { element, fields in
            samples.append(element)
            XCTAssertTrue(Set(["AXParent", "AXHelp", "AXPlaceholderValue"]).isSubset(of: fields))
            XCTAssertFalse(fields.contains("AXValueDescription"))
            XCTAssertEqual(fields.contains("AXFocused"), element == self.button)
        })
        XCTAssertEqual(samples, [button, text, group])
        XCTAssertEqual(web.members([group, other, button]), [group, button])
        XCTAssertEqual(web.members([text]), [text])
        XCTAssertNotNil(web.packets[text])
    }

    @MainActor func testPublicationReusesThePacketForThisDocumentOnly() throws {
        let web = try XCTUnwrap(plan([text]))
        let scope = VisibleWindow.Scope(viewport: .infinite, displays: [])
        let cached = VisibleWindow.Slot(text, parent: 1, scope: scope, web: web)
        let supplement = VisibleWindow.Slot(other, parent: 1, scope: scope, web: web)
        XCTAssertNil(supplement.web)
        XCTAssertNil(VisibleWindow.Slot(text, parent: 1, scope: scope).web)
        try VisibleWindow.sample([cached], keys: ["AXRole"], until: .infinity)
        XCTAssertNil(cached.raw)
        let packet = try XCTUnwrap(cached.packet(["AXRole"], until: .infinity))
        XCTAssertTrue(packet.raw === web.packets[text]?.raw)
        XCTAssertEqual(packet.fields.last, "AXParent")
    }

    @MainActor func testCancellationAndInvalidatedWebDescendantsReachTheWindowCollector() throws {
        var attempts = 0
        let scope = VisibleWindow.Scope(viewport: .infinite, displays: [])
        func attempt(_ cancel: Bool) throws -> VisibleWebArea? {
            try VisibleWebArea.collect(
                root: root, children: [button], hits: [button], excluding: [root], remaining: 1,
                ordinary: ["AXRole", "AXChildren"], complete: [], focused: nil, scope: scope, until: .infinity
            ) { slots, _, _, _, _ in
                if cancel { throw CancellationError() }
                slots[0].status = .invalidUIElement
                attempts += 1
            }
        }
        XCTAssertThrowsError(try attempt(true)) { XCTAssertTrue($0 is CancellationError) }
        XCTAssertNil(try VisibleWindow.collect(until: .infinity) { try attempt(false) })
        XCTAssertEqual(attempts, 2)
    }

    @MainActor func testUnconnectedHitsCyclesAndBudgetExhaustionFallBack() throws {
        XCTAssertNil(try plan([]))
        XCTAssertNil(try plan([button, text], budget: 1) { _, _ in XCTFail("Over budget before prefetch") })
        XCTAssertNil(try plan([button, text], budget: 2))
        XCTAssertNil(try plan([text], parent: text))
        XCTAssertNil(try plan([button, other]))
    }

    func testDocumentSearchIsOnlyForForegroundWindowReads() {
        XCTAssertTrue(VisibleWebArea.applies(role: "AXWebArea", viewport: .explicit))
        XCTAssertTrue(VisibleWebArea.applies(role: "AXWebArea", viewport: .feedback))
        XCTAssertFalse(VisibleWebArea.applies(role: "AXWebArea", viewport: .lookup))
        XCTAssertFalse(VisibleWebArea.applies(role: "AXGroup", viewport: .explicit))
    }
}
