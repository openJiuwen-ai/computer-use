// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowContentBranchTests: XCTestCase {
    func testOnlyEmptyOrUnavailableForwardChildrenQualify() {
        let children: (String, Int) -> [[String: Any]] = { state, total in
            [["property": kAXChildrenAttribute, "state": state, "total": total]]
        }
        for state in ["complete", "absent", "unsupported"] {
            XCTAssertTrue(NativeWindowContentBranch.hasUnexposedChildren(children(state, 0)))
        }
        XCTAssertFalse(NativeWindowContentBranch.hasUnexposedChildren(children("complete", 1)))
        XCTAssertFalse(NativeWindowContentBranch.hasUnexposedChildren(children("partial", 10)))
        XCTAssertFalse(NativeWindowContentBranch.hasUnexposedChildren([]))
    }

    func testWindowAndModalBoundariesIncludeDialogsImplementedAsGroups() {
        for role in [kAXWindowRole, kAXSheetRole, kAXDrawerRole, "AXPopover"] {
            XCTAssertTrue(NativeWindowContentBranch.isSurface(role: role, subrole: nil, modal: nil))
        }
        XCTAssertTrue(NativeWindowContentBranch.isSurface(role: kAXGroupRole, subrole: kAXDialogSubrole, modal: nil))
        XCTAssertTrue(NativeWindowContentBranch.isSurface(role: kAXGroupRole, subrole: nil, modal: true))
        XCTAssertFalse(NativeWindowContentBranch.isSurface(role: kAXGroupRole, subrole: nil, modal: false))
    }

    func testAttachUnlistedFormUnderItsDeepestReachableOwner() {
        let window = AXUIElementCreateApplication(1), container = AXUIElementCreateApplication(2)
        let form = AXUIElementCreateApplication(3), submit = AXUIElementCreateApplication(4)
        let path = [submit, form, container]
        let edge = NativeWindowContentBranch.missingEdge(path: path, root: window) { $0 == window || $0 == container }
        XCTAssertEqual(edge?.parent, container)
        XCTAssertEqual(edge?.child, form)
        XCTAssertNil(NativeWindowContentBranch.missingEdge(path: path, root: window, reachable: { _ in true }))
    }

    func testHostedProviderCanReachItsHostButCannotCrossAnIntermediateSheet() throws {
        let window = AXUIElementCreateApplication(getpid())
        let hosted = AXUIElementCreateApplication(getppid())
        let sheet = AXUIElementCreateApplication(1)
        let deadline = ProcessInfo.processInfo.systemUptime + 1
        var parent = window
        let api = AXAttributeReader.API(batch: { node, _ in
            let fields: [Any] = node == sheet ? [kAXSheetRole, "", true, window] : [kAXImageRole, "", false, parent]
            return (.success, fields as CFArray)
        })
        XCTAssertEqual(try NativeWindowContentBranch.path(from: hosted, to: window, until: deadline, api: api), [hosted])
        parent = sheet
        XCTAssertNil(try NativeWindowContentBranch.path(from: hosted, to: window, until: deadline, api: api))
        XCTAssertEqual(try NativeWindowContentBranch.path(from: hosted, to: sheet, until: deadline, api: api), [hosted])
    }
}
