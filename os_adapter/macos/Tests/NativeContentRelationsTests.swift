// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeContentRelationsTests: XCTestCase {
    @MainActor func testWindowlessObjectActionUsesContentMembershipOutsideTheApplicationMenu() throws {
        let app = AXUIElementCreateApplication(31001), button = AXUIElementCreateApplication(31002)
        let menu = AXUIElementCreateApplication(31003), item = AXUIElementCreateApplication(31004)
        let roles = [app: kAXApplicationRole, button: kAXButtonRole, menu: kAXMenuBarRole, item: kAXMenuBarItemRole]
        func proof(_ target: AXUIElement, forInput: Bool) throws -> NativeApplicationContent.Evidence {
            try NativeApplicationContent.evidence(app, pid: 71, containing: target, excludeMenuBranches: forInput,
                role: { roles[$0] }, elements: { node, attribute, _ in
                    if attribute == kAXWindowsAttribute { return .value([]) }
                    if CFEqual(node, app) { return .value([button, menu]) }
                    return .value(CFEqual(node, menu) ? [item] : [])
                }, owner: { _ in 71 }, withinBudget: { true })
        }
        XCTAssertEqual(try proof(button, forInput: true), .confirmed)
        XCTAssertEqual(try proof(item, forInput: false), .confirmed)
        XCTAssertEqual(try proof(item, forInput: true), .absent)
    }

    @MainActor func testSharedPhysicalWindowUsesDeclaredRootOrObservedOwnership() {
        let document = AXUIElementCreateApplication(1101), panel = AXUIElementCreateApplication(1102)
        let custom = NativeApplicationReader.Window(ref: "document", title: "", element: document)
        var standard = NativeApplicationReader.Window(ref: "panel", title: "", element: panel, contentKind: "window")
        func host(_ roots: Set<AXUIElement>) -> String? {
            NativeApplicationReader.sharedWindowHost([custom, standard], declaredWindows: roots)?.ref
        }
        XCTAssertEqual(host([document]), "document")
        XCTAssertNil(host([panel, document]))
        XCTAssertNil(host([]))
        standard.parent = "document"
        XCTAssertEqual(host([panel, document]), "document")
        standard.parentUnknown = true
        XCTAssertNil(host([panel, document]))
    }

    func testCataloguePreservesExactSharedListInDecoratedSurface() {
        let roles = ["popup": "AXWindow", "title": "AXHeading", "choices": "AXList",
                     "doc": "AXWindow", "opener": "AXComboBox", "unrelated": "AXWindow"]
        let edges = ["popup": ["title", "choices"], "doc": ["opener"], "opener": ["choices"]]
        let content = NativeContentRelations.menuContent(in: "popup", role: { roles[$0] }, children: { edges[$0] })
        XCTAssertEqual(content, "choices")
        let host = content.flatMap { NativeContentRelations.host(content: $0, excluding: "popup",
            roots: ["popup", "doc", "unrelated"], same: ==, role: { roles[$0] }, children: { edges[$0] }) }
        XCTAssertEqual(host, "doc")
    }

    func testMissingOrAmbiguousMenuDoesNotEstablishContent() {
        let roles = ["popup": "AXWindow", "controls": "AXGroup", "choices": "AXList", "menu": "AXMenu"]
        for items: [String]? in [nil, ["controls"], ["choices", "menu"], ["choices", "choices"]] {
            XCTAssertNil(NativeContentRelations.menuContent(in: "popup", role: { roles[$0] }, children: { _ in items }))
        }
    }
}
