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

    func testColdHostMustBeTheWindowOwnImmediateLocalContentGroup() {
        let window = AXUIElementCreateApplication(1010), outer = AXUIElementCreateApplication(1011)
        let host = AXUIElementCreateApplication(1012), base = "https://example.test/a?q=1"
        func find(_ url: String?, _ address: String? = nil, local: Bool = true,
                  nested: Bool = false, role: String = kAXGroupRole) -> Bool {
            let children = nested ? [window: [outer], outer: [host]] : [window: [host]]
            let roles = [window: kAXWindowRole, outer: kAXGroupRole, host: role]
            return NativeWindowWebContent.find(
                in: window, role: { roles[$0] }, children: { children[$0] ?? [] },
                isLocalDocument: { local && $0 == host }, withinBudget: { true },
                windowDocument: url, groupURL: { $0 == host ? address : nil })
        }
        XCTAssertTrue(find(base, base))
        XCTAssertTrue(find("http://example.test/", "http://example.test/"))
        XCTAssertFalse(find(base, base, nested: true))
        XCTAssertFalse(find(base, base, role: kAXSheetRole))
        XCTAssertFalse(find(base, base, role: kAXButtonRole))
        XCTAssertFalse(find(base, base, local: false))
        XCTAssertFalse(find(base, base + "#other"))
        XCTAssertFalse(find(base))
        XCTAssertFalse(find(nil))
        XCTAssertFalse(find("file:///test", "file:///test"))
        XCTAssertTrue(find(nil, nil, nested: true, role: "AXWebArea"))
    }

    func testDocumentHostProbeSkipsNonWebWindowsAndPropagatesCancellation() throws {
        let window = AXUIElementCreateApplication(1010), group = AXUIElementCreateApplication(1011)
        func probe(_ address: String?, read: @escaping (AXUIElement) throws -> String?) throws -> Bool {
            try NativeWindowWebContent.find(
                in: window, role: { $0 == window ? kAXWindowRole : kAXGroupRole },
                children: { $0 == window ? [group] : [] }, isLocalDocument: { _ in true }, withinBudget: { true },
                windowDocument: address, groupURL: read)
        }
        for address in [nil, "file:///doc", ""] {
            XCTAssertFalse(try probe(address) { _ in XCTFail("not a web document"); return nil })
        }
        XCTAssertThrowsError(try probe("https://example.test/") { _ in throw CancellationError() }) {
            XCTAssertTrue($0 is CancellationError)
        }
    }
}
