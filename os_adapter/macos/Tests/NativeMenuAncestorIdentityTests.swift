// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest

@testable import ComputerUseDriver

final class NativeMenuAncestorIdentityTests: XCTestCase {
    func testMenuAncestorIdentifierCanChangeWhileTheLeafRetainsItsIdentity() throws {
        let menuBar = ApplicationElements.Identity(pid: 10, launched: nil, element: nil, scope: "bar")
        let menuItem = ApplicationElements.Identity(pid: 10, launched: nil, element: nil, scope: "branch")
        let original = [
            ApplicationElements.Context(native: menuBar, identity: .init(facts: .init(values: [
                kAXRoleAttribute: kAXMenuBarRole,
            ]))),
            ApplicationElements.Context(native: menuItem, identity: .init(facts: .init(values: [
                kAXRoleAttribute: kAXMenuItemRole, kAXIdentifierAttribute: "before-menu-preparation",
            ]))),
        ]
        let current = ElementIdentity.Facts(values: [
            kAXRoleAttribute: kAXMenuItemRole, kAXIdentifierAttribute: "after-menu-preparation",
        ])
        let boundary = try XCTUnwrap(ApplicationElements.boundaryContext(original).last)
        XCTAssertEqual(boundary.identity.check(current), .matched)
        XCTAssertEqual(original.last?.identity.check(current), .changed)

        let updated = [original[0], ApplicationElements.Context(native: menuItem, identity: .init(facts: current))]
        XCTAssertNotNil(ApplicationElements.reconcileContext(original, updated, completePath: true))
        let replacement = ApplicationElements.Identity(pid: 10, launched: nil, element: nil, scope: "other branch")
        let replaced = [original[0], ApplicationElements.Context(native: replacement, identity: .init(facts: current))]
        XCTAssertNil(ApplicationElements.reconcileContext(original, replaced, completePath: true))
    }
}
