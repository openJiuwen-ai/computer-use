// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeHostedSelectAllTests: XCTestCase {
    func testHostInterpretsOnlyItsAdvertisedSelectAllForTheFocusedServiceSearchField() throws {
        let app = NSRunningApplication.current
        let pid = app.processIdentifier, service = pid + 1
        let sheet = AXUIElementCreateApplication(901), field = AXUIElementCreateApplication(902)
        let sibling = AXUIElementCreateApplication(903)
        let bar = AXUIElementCreateApplication(904), edit = AXUIElementCreateApplication(905)
        let menu = AXUIElementCreateApplication(906), item = AXUIElementCreateApplication(907)
        let path = [bar, edit, menu, item]
        let process = NativeProcessIdentity(pid: pid, parent: 1, seconds: 1, microseconds: 0, executable: "host")
        let mapping = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 20, height: 20)
        let serviceProcess = NativeProcessIdentity(pid: service, parent: 1, seconds: 1, microseconds: 0, executable: "service")
        let original = NativeKeyboardRecipient(
            pid: service, window: 18, remoteElement: field, presenter: pid, process: serviceProcess, axWindow: 18,
            remoteRoute: .viewService(.init(window: mapping, process: process)),
            endpoint: .init(element: field, pid: service, kind: .prohibitedApplication), endpointProcess: serviceProcess)
        var state = NativeReceiverSnapshot(windowRoute: "yes", focus: field, ancestors: [], foreground: true, window: sheet,
            focusedWindowRead: .value(sheet), rawFocus: field, rawFocusOwner: sheet)
        var unit = NativeKeyboardUnit(application: app, window: sheet, element: nil, windowCommandScope: true)
        var title = "Select All", section = "Edit", enabled = true, currentMenu = bar
        var barChildren: [AnyObject] = [edit]
        var menuUnit = NativeApplicationKeyboardUnit(application: app, menu: bar)
        menuUnit.queries.foreground = { _ in true }
        menuUnit.queries.process = { _ in process }
        menuUnit.queries.keyCode = { _ in 0 }
        menuUnit.queries.owner = {
            guard CFGetTypeID($0) == AXUIElementGetTypeID() else {
                XCTFail("non-element menu member was passed to AX owner lookup")
                return nil
            }
            return pid
        }
        menuUnit.queries.read = { node, key in
            if key == kAXMenuBarAttribute { return .value(currentMenu) }
            let index = path.firstIndex { CFEqual(node, $0) }!
            switch key {
            case kAXRoleAttribute: return .value([kAXMenuBarRole, kAXMenuBarItemRole, kAXMenuRole, kAXMenuItemRole][index] as CFString)
            case kAXChildrenAttribute where index == 0: return .value(barChildren as CFArray)
            case kAXChildrenAttribute: return .value(Array(path.dropFirst(index + 1).prefix(1)) as CFArray)
            case kAXTitleAttribute: return .value((index == 1 ? section : title) as CFString)
            case kAXEnabledAttribute: return .value(NSNumber(value: enabled))
            case kAXMenuItemCmdCharAttribute: return .value("A" as CFString)
            case kAXMenuItemCmdModifiersAttribute: return .value(NSNumber(value: 0))
            default: return .unsupported
            }
        }
        var subrole = kAXSearchFieldSubrole
        func capture(_ key: String = "super+a", recipient: NativeKeyboardRecipient? = original) throws -> NativeHostedSelectAll? {
            try NativeHostedSelectAll.capture(key: key, unit: unit, state: state, recipient: recipient,
                string: { element, key in
                    if key == kAXSubroleAttribute { return subrole }
                    return CFEqual(element, sheet) ? kAXSheetRole : kAXTextFieldRole
                }, menu: { _ in menuUnit })
        }

        let proof = try XCTUnwrap(capture())
        XCTAssertEqual(proof.recipient.pid, pid)
        XCTAssertEqual(proof.recipient.window, 17)
        XCTAssertEqual(proof.recipient.endpointProcess, serviceProcess)
        XCTAssertTrue(CFEqual(try XCTUnwrap(proof.recipient.remoteElement), field))
        try proof.requireCurrent(state)
        barChildren = [edit, NSNull()]
        XCTAssertThrowsError(try menuUnit.command("super+a")) {
            XCTAssertEqual(($0 as? DriverError)?.code, .observationIncomplete)
        }
        try proof.requireCurrent(state)  // The established path is still present in the partial menu.
        barChildren = [NSNull()]
        XCTAssertThrowsError(try proof.requireCurrent(state))
        barChildren = [edit]
        try proof.requireCurrent(state)
        currentMenu = sibling
        XCTAssertThrowsError(try proof.requireCurrent(state), "a retained old menu tree is no longer the host's main menu")
        currentMenu = bar
        enabled = false
        XCTAssertThrowsError(try proof.requireCurrent(state))
        XCTAssertNil(try capture())
        enabled = true
        title = "Export All"
        XCTAssertNil(try capture())
        XCTAssertThrowsError(try proof.requireCurrent(state))
        title = "Select All"
        XCTAssertNil(try capture("super+s"))
        XCTAssertNil(try capture("a"))
        XCTAssertNil(try capture(recipient: nil))
        subrole = ""
        section = "Text"
        XCTAssertNotNil(try capture(), "the host still declares the same enabled chord for the focused field")
        subrole = kAXSecureTextFieldSubrole
        XCTAssertNil(try capture())
        subrole = kAXSearchFieldSubrole
        state.focusedWindowRead = .value(sibling)
        XCTAssertNil(try capture())
        XCTAssertThrowsError(try proof.requireCurrent(state))
        state.focusedWindowRead = .value(sheet)
        state.rawFocus = sibling
        XCTAssertNil(try capture())
        state.rawFocus = field
        state.rawFocusOwner = sibling
        XCTAssertNil(try capture())
        state.rawFocusOwner = sheet
        state = NativeReceiverSnapshot(windowRoute: "yes", focus: field, ancestors: [], foreground: false, window: sheet,
                                      focusedWindowRead: .value(sheet), rawFocus: field, rawFocusOwner: sheet)
        XCTAssertNil(try capture())
        unit.windowCommandScope = false
        XCTAssertNil(try capture())
    }
}
