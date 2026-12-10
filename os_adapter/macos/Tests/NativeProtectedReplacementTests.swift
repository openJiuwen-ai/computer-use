// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeProtectedReplacementTests: XCTestCase {
    @MainActor func testSecureClearRequiresAnEmptyPresentationOnTheOriginalField() {
        let cleared = NativeReplacementUnit.protectedFieldCleared(value:prompt:extent:)
        XCTAssertTrue(cleared("请输入密码", "请输入密码", 5))
        XCTAssertTrue(cleared("", "Password", 0))
        XCTAssertFalse(cleared("•••", "Password", 3))
        XCTAssertFalse(cleared("•••", "•••", 3))
        XCTAssertFalse(cleared("Password", "Password", 3))
        XCTAssertFalse(cleared(nil, "Password", 0))
    }
}
