// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeSheetBoundaryTests: XCTestCase {
    private let stack: [AppSelection.Window] = [
        .init(ref: "document", parent: nil, modal: false),
        .init(ref: "neighbor", parent: nil, modal: false),
        .init(ref: "first", parent: "document", modal: true, presentedSheetOrder: 3),
        .init(ref: "urgent", parent: "document", modal: true, presentedSheetOrder: 2),
        .init(ref: "first-content", parent: "first", modal: false),
    ]

    func testCriticalSheetDisablesOnlyTheCoveredSheetAndItsContent() throws {
        for root in ["document", "first", "first-content"] {
            XCTAssertEqual(try NativeWindowBoundary.blocked(root: root, target: "first-content", windows: stack,
                                                           focused: "first"), ["urgent"])
        }
        XCTAssertEqual(try NativeWindowBoundary.blocked(root: "document", target: "document", windows: stack),
                       ["first", "urgent"])
        XCTAssertEqual(try NativeWindowBoundary.blocked(root: "neighbor", target: "neighbor", windows: stack), [])
    }

    func testExposedSheetAcceptsEitherWorkingRootAndSurvivesOrderChangesInOtherDocuments() throws {
        let twoDocuments = stack + [
            .init(ref: "neighbor-sheet", parent: "neighbor", modal: true, presentedSheetOrder: 0)
        ]
        for root in ["document", "urgent"] {
            XCTAssertEqual(try NativeWindowBoundary.blocked(root: root, target: "urgent", windows: twoDocuments), [])
        }
        let afterDismissal = twoDocuments.filter { $0.ref != "urgent" }
        XCTAssertEqual(try NativeWindowBoundary.blocked(root: "document", target: "first", windows: afterDismissal), [])
    }

    func testOrdinaryModalDescendantsStillBlockTheExposedSheet() throws {
        let nested = stack + [.init(ref: "subsheet", parent: "urgent", modal: true, presentedSheetOrder: 0)]
        XCTAssertEqual(try NativeWindowBoundary.blocked(root: "urgent", target: "urgent", windows: nested), ["subsheet"])
    }
}
