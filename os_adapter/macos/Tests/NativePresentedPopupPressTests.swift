// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePresentedPopupPressTests: XCTestCase {
    func testRequiresTheVisibleOriginalLeafAndEveryForwardEdgeToItsHost() {
        let roles = [1: kAXWindowRole, 2: kAXOutlineRole, 3: kAXMenuRole, 4: kAXMenuItemRole,
                     5: kAXMenuItemRole, 6: kAXWindowRole]
        var parent = [4: 3, 3: 2, 2: 1]
        var children = [1: [2], 2: [3], 3: [4, 5]]
        var visible: [Int]? = [4, 5]
        func matches() -> Bool {
            NativePresentedPopupPress.confirmsMembership(
                leaf: 4, menu: 3, host: 1, same: ==, parent: { parent[$0] }, role: { roles[$0] },
                children: { children[$0] }, visible: { _ in visible })
        }

        XCTAssertTrue(matches())
        visible = [5]
        XCTAssertFalse(matches(), "An exposed AXMenu may outlive the tracking popup")
        visible = nil
        XCTAssertFalse(matches(), "Unavailable presentation cannot authorize Press")
        visible = [4, 4]
        XCTAssertFalse(matches(), "An ambiguous exact occurrence cannot authorize Press")
        visible = [4, 5]
        children[2] = []
        XCTAssertFalse(matches(), "A stale parent edge cannot restore membership")
        children[2] = [3]
        parent[2] = 6
        XCTAssertFalse(matches(), "The same menu cannot migrate to a sibling host")
    }

    func testApplicationCascadeRequiresTheRegisteredSourceAndExactLiveMenuBar() {
        let roles = [1: kAXMenuBarRole, 2: kAXMenuBarItemRole, 3: kAXMenuRole,
                     4: kAXMenuItemRole, 5: kAXMenuRole, 6: kAXMenuItemRole, 7: kAXMenuItemRole,
                     8: kAXMenuBarRole, 9: kAXMenuRole]
        var parents = [6: 5, 5: 4, 4: 3, 3: 2, 2: 1]
        var children = [1: [2], 2: [3], 3: [4], 4: [5], 5: [6, 7]]
        var visible: [Int]? = [6, 7]
        func matches(source: Int, bar: Int) -> Bool {
            NativePresentedPopupPress.applicationMenuPath(
                leaf: 6, source: source, bar: bar, same: ==, parent: { parents[$0] }, role: { roles[$0] },
                children: { children[$0] }, visible: { _ in visible }) == [6, 5, 4, 3, 2, 1]
        }

        XCTAssertTrue(matches(source: 3, bar: 1))
        XCTAssertFalse(matches(source: 9, bar: 1), "A similarly shaped but different registered popup cannot authorize input")
        XCTAssertFalse(matches(source: 3, bar: 8), "The current application menu bar must be the exact retained root")
        children[4] = [9]
        XCTAssertFalse(matches(source: 3, bar: 1), "The forward edge and reverse parent must agree")
        children[4] = [5]
        visible = [7]
        XCTAssertFalse(matches(source: 3, bar: 1), "A retired original leaf must not be substituted")
        visible = [6, 7]
        parents[4] = 5
        XCTAssertFalse(matches(source: 3, bar: 1), "A cycle cannot establish command ownership")
    }

    func testPresentedSourceRetainsItsObservationDocumentAcrossCatalogueRefresh() throws {
        let owner = NSRunningApplication.current
        let directory = NativeDirectory(state: NativeDesktopState(), session: "menu")
        let menu = AXUIElementCreateApplication(101), replacement = AXUIElementCreateApplication(102)
        let document = AXUIElementCreateApplication(201), sibling = AXUIElementCreateApplication(202)
        func surface(_ element: AXUIElement?, document: AXUIElement? = nil, window: CGWindowID = 22)
            -> NativeDirectory.Surface
        {
            let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 1, seconds: 1,
                                                microseconds: 0, executable: "fixture")
            let native = NativeWindows.Window(application: owner, process: process, mapping: .init(
                id: window, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0),
                onScreen: true, level: Int(CGWindowLevelForKey(.popUpMenuWindow)))
            var result = NativeDirectory.Surface(
                owner: owner, window: "menu", scope: "original", parent: nil, element: element, native: native)
            if let element, let document {
                result.presentedMenuObservation = .init(
                    menu: element, document: .init(element: document, process: process, window: 31))
            }
            return result
        }

        directory.remember(surface(menu, document: document))
        directory.remember(surface(nil))
        XCTAssertNil(directory.surface("original")?.menuDocumentAtObservation)
        directory.remember(surface(menu, document: sibling))
        XCTAssertTrue(CFEqual(try XCTUnwrap(directory.surface("original")?.menuDocumentAtObservation?.element), document))
        directory.remember(surface(replacement, document: sibling))
        XCTAssertNil(directory.surface("original")?.menuDocumentAtObservation)
        directory.remember(surface(menu, window: 23))
        XCTAssertNil(directory.surface("original")?.menuDocumentAtObservation)
    }

    func testRequireCurrentRetainsTheOriginalBindingAndPopupIdentity() throws {
        let binding: [String: Any] = [
            "session": "s", "instance": "i", "rootWindow": "popup", "surface": "ps", "node": "leaf", "capture": NSNull()
        ]
        let process = NativeProcessIdentity(pid: 99, parent: 1, seconds: 1, microseconds: 0, executable: "fixture")
        func evidence(_ window: UInt32) -> NativePresentedPopupPress.Evidence {
            .init(process: process, window: window, host: AXUIElementCreateApplication(101),
                  menu: AXUIElementCreateApplication(102), leaf: AXUIElementCreateApplication(103))
        }
        @MainActor final class Sample {
            var evidence: NativePresentedPopupPress.Evidence?
            var reads = 0
        }
        let live = Sample()
        live.evidence = evidence(22)
        let proof = NativePresentedPopupPress(binding: binding, application: .current, evidence: evidence(22)) {
            live.reads += 1
            return live.evidence
        }
        try proof.requireCurrent(binding)
        var hostAlias = binding
        hostAlias["surface"] = "host"
        XCTAssertThrowsError(try proof.requireCurrent(hostAlias))
        XCTAssertEqual(live.reads, 1, "A different binding must fail before sampling")
        live.evidence = evidence(23)
        XCTAssertThrowsError(try proof.requireCurrent(binding))
        live.evidence = nil
        XCTAssertThrowsError(try proof.requireCurrent(binding))
    }
}
