// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowWebContentTests: XCTestCase {
    func testFocusInsideNestedSheetCannotQualifyItsParentWindow() {
        let field = AXUIElementCreateApplication(1001), web = AXUIElementCreateApplication(1002)
        let boundary = AXUIElementCreateApplication(1003)
        let roles = [field: kAXTextFieldRole, web: "AXWebArea", boundary: kAXSheetRole]
        XCTAssertFalse(NativeWindowWebContent.focusedDocument(along: [field, web, boundary],
            role: { roles[$0] }, isLocalDocument: { $0 == web }))
        XCTAssertTrue(NativeWindowWebContent.focusedDocument(along: [field, web],
            role: { roles[$0] }, isLocalDocument: { $0 == web }))
    }

    func testLocalDocumentInOriginalWindowQualifiesWithoutAFrameworkOrWindowSubrole() {
        let window = AXUIElementCreateApplication(1001), content = AXUIElementCreateApplication(1002)
        let doc = AXUIElementCreateApplication(1003)
        let roles = [window: kAXWindowRole, content: kAXGroupRole, doc: "AXWebArea"]
        let children = [window: [content], content: [doc]]
        XCTAssertTrue(NativeWindowWebContent.find(in: window, role: { roles[$0] }, children: { children[$0] ?? [] },
                                                  isLocalDocument: { $0 == doc }, withinBudget: { true }))
    }

    func testSiblingWindowsForeignDocumentsAndExpiredBudgetCannotQualify() {
        let window = AXUIElementCreateApplication(1001), other = AXUIElementCreateApplication(1002)
        let web = AXUIElementCreateApplication(1003), foreign = AXUIElementCreateApplication(1004)
        let roles = [window: kAXWindowRole, other: kAXWindowRole, web: "AXWebArea", foreign: "AXWebArea"]
        XCTAssertFalse(NativeWindowWebContent.find(in: window, role: { roles[$0] }, children: { node in
            XCTAssertEqual(node, window, "The sibling window's contents are outside this capture")
            return [other, foreign]
        }, isLocalDocument: { $0 == web }, withinBudget: { true }))
        XCTAssertFalse(NativeWindowWebContent.find(in: window, role: { _ in XCTFail("exhausted budget"); return nil },
            children: { _ in [] }, isLocalDocument: { _ in true }, withinBudget: { false }))
    }
}
