// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePresentedMenuKeyTests: XCTestCase {
    func testExplicitPopupListOwnsNavigationWhenTheParentRetainsKeyboardFocus() throws {
        let pid: pid_t = 901
        let window = AXUIElementCreateApplication(910), parent = AXUIElementCreateApplication(911)
        let list = AXUIElementCreateApplication(912)
        let frame = CGRect(x: 20, y: 40, width: 160, height: 300)
        let lifetime = NativeProcessIdentity(pid: pid, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        var row: [String: Any] = [kCGWindowNumber as String: 18, kCGWindowOwnerPID as String: pid,
            kCGWindowLayer as String: CGWindowLevelForKey(.popUpMenuWindow),
            kCGWindowBounds as String: frame.dictionaryRepresentation]
        var query = NativeMenuSurfaces.Query()
        query.configure = { _ in }
        query.hit = { _, _ in list }
        query.nativeID = { CFEqual($0, parent) ? 17 : 18 }
        query.children = { CFEqual($0, window) ? [list] : [] }
        query.role = { CFEqual($0, list) ? kAXListRole : kAXWindowRole }
        query.frame = { _, _ in frame }
        func sample(_ target: AXUIElement?) -> NativePresentedMenu.Proof? {
            NativePresentedMenu.current(pid: pid, addressedWindow: target,
                                        rows: { [row] }, query: query, process: { _ in lifetime })
        }
        XCTAssertNil(sample(nil))
        XCTAssertNil(sample(parent))
        let proof = try XCTUnwrap(sample(window))
        XCTAssertEqual(proof.popup, 18)
        XCTAssertTrue(CFEqual(proof.menu, list))
        for key in ["Escape", "Down", "Up", "Return"] {
            XCTAssertEqual(NativePresentedMenuKey.destination(for: .key, key: key, in: proof, window: window,
                element: nil, documentCommand: true), .popup(proof))
        }
        XCTAssertEqual(NativePresentedMenuKey.destination(for: .key, key: "Command+A", in: proof, window: window,
            element: nil, documentCommand: true), .ordinary)
        query.children = { _ in [] }
        XCTAssertNil(sample(window))
        query.children = { _ in [list] }
        row[kCGWindowNumber as String] = 19
        XCTAssertNil(sample(window))
        row[kCGWindowNumber as String] = 18
        row[kCGWindowLayer as String] = 0
        XCTAssertNil(sample(window))
    }

    func testOnlyLiveWindowAttachedPopupCanOwnItsKeyPair() throws {
        let pid: pid_t = 901
        let doc = AXUIElementCreateApplication(910), sibling = AXUIElementCreateApplication(911)
        let menu = AXUIElementCreateApplication(912), item = AXUIElementCreateApplication(913)
        let frame = CGRect(x: 20, y: 40, width: 160, height: 300)
        let lifetime = NativeProcessIdentity(pid: pid, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        func row(_ id: Int, _ level: Int, _ owner: pid_t = 901) -> [String: Any] {
            [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: owner, kCGWindowLayer as String: level,
             kCGWindowBounds as String: frame.dictionaryRepresentation]
        }
        let popup = Int(CGWindowLevelForKey(.popUpMenuWindow))
        var rows = [row(17, 0), row(18, popup), row(19, popup, pid + 1)]
        var query = NativeMenuSurfaces.Query()
        var owner = doc, attached = true, hit: AXUIElement? = item
        var containerRole = kAXMenuRole
        var role = kAXMenuItemRole, observedFrame: CGRect? = frame, queries = 0
        query.configure = { _ in }
        query.hit = { _, _ in queries += 1; return hit }
        query.role = { node in
            if CFEqual(node, doc) || CFEqual(node, sibling) { return kAXWindowRole }
            return CFEqual(node, item) ? role : containerRole
        }
        query.parent = { CFEqual($0, item) ? menu : owner }
        query.children = { _ in attached ? [menu] : [] }
        query.frame = { _, _ in observedFrame }
        func current() -> NativePresentedMenu.Proof? {
            NativePresentedMenu.current(pid: pid, rows: { rows }, query: query, process: { _ in lifetime })
        }
        let proof = try XCTUnwrap(current())
        XCTAssertEqual(proof.popup, 18)
        XCTAssertTrue(CFEqual(proof.document, doc))
        containerRole = kAXGroupRole
        XCTAssertNil(current(), "A menu-item hit in an ordinary group cannot authorize a tracking-menu key")
        containerRole = kAXMenuRole
        hit = menu
        XCTAssertEqual(current(), proof, "the popup itself may answer the hit")
        owner = sibling
        let other = try XCTUnwrap(current())
        XCTAssertNotEqual(other, proof)
        XCTAssertTrue(NativePresentedMenuKey.otherWindow(other, than: doc) { CFEqual($0, doc) ? 17 : 19 })
        XCTAssertFalse(NativePresentedMenuKey.otherWindow(other, than: doc) { _ in 17 })
        XCTAssertFalse(NativePresentedMenuKey.otherWindow(other, than: doc) { _ in nil })
        func blocked(_ live: NativePresentedMenu.Proof?, _ retained: NativePresentedMenu.Proof?,
                     visible: Set<CGWindowID>?) -> Bool {
            NativePresentedMenuKey.blockingMenu(
                current: live, earlier: retained, window: doc, process: lifetime, visible: { visible },
                nativeID: { CFEqual($0, doc) ? 17 : 19 }) != nil
        }
        XCTAssertTrue(blocked(other, nil, visible: nil))
        XCTAssertTrue(blocked(nil, other, visible: [18]))
        XCTAssertFalse(blocked(nil, other, visible: [17, 19]), "the released menu must not block the next receiver")
        XCTAssertFalse(blocked(proof, other, visible: [18]), "a freshly proved original menu supersedes the old owner")
        XCTAssertFalse(blocked(nil, nil, visible: nil), "an unknown hit alone cannot block keyboard input")
        owner = doc
        attached = false
        XCTAssertNil(current(), "the original document must still expose the same menu")
        attached = true
        hit = item
        role = kAXButtonRole
        XCTAssertNil(current(), "an inline or non-menu hit cannot borrow the popup")
        role = kAXMenuItemRole
        observedFrame = nil
        XCTAssertNil(current())
        observedFrame = frame
        rows[1] = row(20, popup)
        XCTAssertNotEqual(current(), proof, "a replacement popup cannot receive a retained key")
        rows.append(row(21, popup))
        let before = queries
        XCTAssertNil(current(), "cascaded menus need their own keyboard-level proof")
        rows = [row(17, 0)]
        XCTAssertNil(current())
        XCTAssertEqual(queries, before, "unqualified physical windows must not trigger AX hit testing")
    }

    func testTextIntentsOnSiblingEditorMustNotEnterTrackingMenu() {
        let document = AXUIElementCreateApplication(901), sibling = AXUIElementCreateApplication(902)
        let editor = AXUIElementCreateApplication(903), menu = AXUIElementCreateApplication(904)
        let process = NativeProcessIdentity(pid: 901, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        let proof = NativePresentedMenu.Proof(process: process, document: document, menu: menu, popup: 18)
        for kind: NativeKeyboardIntent.Kind in [.key, .insert] {
            XCTAssertEqual(NativePresentedMenuKey.destination(
                for: kind, key: "s", in: proof, window: sibling, element: editor, documentCommand: false,
                nativeID: { CFEqual($0, document) ? 17 : 19 }), .conflictingTarget(proof), kind.rawValue)
        }
        // An Edit/Paste command can reach the sibling, and AX text replacement
        // can update it while the original menu is still tracking.
        for kind: NativeKeyboardIntent.Kind in [.focus, .paste, .replace] {
            XCTAssertEqual(NativePresentedMenuKey.destination(
                for: kind, key: nil, in: proof, window: sibling, element: editor, documentCommand: false,
                nativeID: { CFEqual($0, document) ? 17 : 19 }), .ordinary, kind.rawValue)
        }
        XCTAssertEqual(NativePresentedMenuKey.destination(
            for: .key, key: "s", in: proof, window: document, element: nil, documentCommand: true), .popup(proof))
        XCTAssertEqual(NativePresentedMenuKey.destination(
            for: .insert, key: "s", in: proof, window: document, element: nil, documentCommand: true), .ordinary)
    }

    func testMenuAppearingAfterFirstScalarMayReleaseTheRemainingInput() async throws {
        let document = AXUIElementCreateApplication(901), menu = AXUIElementCreateApplication(902)
        let process = NativeProcessIdentity(pid: 901, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        let popup = NativePresentedMenu.Proof(process: process, document: document, menu: menu, popup: 18)
        var earlier: NativePresentedMenu.Proof?, tracking = false, editorReads = 0, waits = 0
        var posted = ""
        try await Input.sendTextPairs("as") { scalar, _ in
            try await NativePresentedMenuKey.validateTextReceiver(
                earlier: &earlier, editor: { editorReads += 1 },
                blocking: { _ in tracking ? popup : nil },
                wait: { current in XCTAssertEqual(current, popup); waits += 1; tracking = false })
            posted.unicodeScalars.append(scalar)
            if posted == "a" { tracking = true }
        }
        XCTAssertEqual(posted, "as")
        XCTAssertEqual(waits, 1)
        XCTAssertEqual(editorReads, 3, "revalidate the original editor after the wait")
        XCTAssertEqual(earlier, popup)
        tracking = true
        do {
            try await NativePresentedMenuKey.validateTextReceiver(
                earlier: &earlier, editor: {}, blocking: { _ in popup },
                wait: { _ in XCTFail("one request cannot repeatedly extend the wait") })
            XCTFail("a persistent menu still blocks the next scalar")
        } catch is NativeRouteUnavailable {}
    }

    func testTrackingMenuCanSelectByTitleAndCommitWithSpace() {
        for key in ["Escape", "Return", "Up", "Down", "space", "a", "s", "z", "0", "7", "9"] {
            XCTAssertTrue(NativePresentedMenuKey.accepts(key), key)
        }
        for key in ["super+Return", "shift+s", "ctrl+Escape", "Tab", "type_text", "ss"] {
            XCTAssertFalse(NativePresentedMenuKey.accepts(key), key)
        }
    }

    func testSiblingMenuMayAlreadyOwnFocusBeforeTheNextScalarIsValidated() async throws {
        let document = AXUIElementCreateApplication(901), menu = AXUIElementCreateApplication(902)
        let process = NativeProcessIdentity(pid: 901, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        let popup = NativePresentedMenu.Proof(process: process, document: document, menu: menu, popup: 18)
        var earlier: NativePresentedMenu.Proof?, tracking = false, originalFocused = true
        var posted = "", waits = 0, resumed = 0
        try await Input.sendTextPairs("as") { scalar, _ in
            try await NativePresentedMenuKey.validateTextReceiver(
                earlier: &earlier, editor: {
                    guard originalFocused else { throw DriverError("the sibling is still focused", code: .staleTarget) }
                }, blocking: { _ in tracking ? popup : nil },
                wait: { current in
                    XCTAssertEqual(current, popup)
                    waits += 1
                    tracking = false
                }, continuation: { current in
                    XCTAssertEqual(current, popup)
                    guard posted == "a" else { return nil }
                    return {
                        XCTAssertFalse(tracking)
                        resumed += 1
                        originalFocused = true
                    }
                })
            posted.unicodeScalars.append(scalar)
            if posted == "a" {
                tracking = true
                originalFocused = false
            }
        }
        XCTAssertEqual(posted, "as")
        XCTAssertEqual(waits, 1)
        XCTAssertEqual(resumed, 1)
    }

    func testSiblingMenuCannotRecoverAnUnprovenEditingPosition() async throws {
        let document = AXUIElementCreateApplication(901), menu = AXUIElementCreateApplication(902)
        let process = NativeProcessIdentity(pid: 901, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        let popup = NativePresentedMenu.Proof(process: process, document: document, menu: menu, popup: 18)
        var earlier: NativePresentedMenu.Proof?
        do {
            try await NativePresentedMenuKey.validateTextReceiver(
                earlier: &earlier,
                editor: { throw DriverError("the sibling is still focused", code: .staleTarget) },
                blocking: { _ in popup },
                wait: { _ in XCTFail("missing caret proof cannot trigger recovery") },
                continuation: { _ in nil })
            XCTFail("the original receiver error must survive without a continuation")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .staleTarget)
        }
        XCTAssertNil(earlier)
    }

    func testExplicitDocumentControlIsOutsideItsOwnTrackingMenu() {
        let document = AXUIElementCreateApplication(901), button = AXUIElementCreateApplication(902)
        let menu = AXUIElementCreateApplication(903), child = AXUIElementCreateApplication(904)
        let process = NativeProcessIdentity(pid: 901, parent: 1, seconds: 10, microseconds: 2, executable: "/fixture")
        let proof = NativePresentedMenu.Proof(process: process, document: document, menu: menu, popup: 18)
        func conflicts(_ target: AXUIElement?, via parent: @MainActor (AXUIElement) -> AXUIElement?) -> Bool {
            NativePresentedMenuKey.conflicts(proof, window: document, element: target, parent: parent)
        }
        XCTAssertTrue(conflicts(button) { _ in document })
        XCTAssertFalse(conflicts(nil) { _ in document })
        XCTAssertFalse(conflicts(document) { _ in nil })
        XCTAssertFalse(conflicts(menu) { _ in document })
        XCTAssertFalse(conflicts(child) { _ in menu })
        XCTAssertFalse(conflicts(button) { _ in nil })
        XCTAssertFalse(conflicts(button) { _ in button })
    }
}
