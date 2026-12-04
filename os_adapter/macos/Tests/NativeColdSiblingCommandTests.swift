// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeColdSiblingCommandTests: XCTestCase {
    func testOnlyTwoMatchingReportsOfOneVerifiedPeerSelectTheNeighborRoute() {
        typealias Command = NativeChromiumColdCommand
        func origin(_ active: Bool?, _ main: AXError, _ focused: AXError, _ receiver: AXError,
                    _ peer: CGWindowID?) -> Command.Origin? {
            Command.origin(active: active, main: main, focused: focused, receiver: receiver, target: 26914) { peer }
        }
        let first = origin(false, .success, .success, .noValue, 26913)
        XCTAssertEqual(first, .sibling(26913))
        XCTAssertNotEqual(first, origin(false, .success, .success, .noValue, 26920))
        XCTAssertNotEqual(first, origin(false, .noValue, .noValue, .noValue, nil))
        XCTAssertNil(origin(false, .success, .success, .noValue, nil))
        XCTAssertNil(origin(false, .success, .success, .noValue, 26914))
        XCTAssertNil(origin(false, .noValue, .success, .noValue, 26913))
        XCTAssertNil(origin(false, .success, .attributeUnsupported, .noValue, 26913))
        XCTAssertNil(origin(false, .success, .success, .success, 26913))
        XCTAssertNil(origin(nil, .success, .success, .noValue, 26913))
        XCTAssertNil(origin(true, .success, .success, .noValue, 26913))
    }
}
