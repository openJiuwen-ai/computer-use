// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import XCTest
@testable import ComputerUseDriver

final class FrameRingTests: XCTestCase {
    func testRingUsesTheSDKNameAndCannotReplaceAnExistingMapping() throws {
        let name = "cua" + UUID().uuidString.prefix(16)
        let ring = try NativeFrameRing.open(name: name, size: 4096)
        defer {
            munmap(ring.mapping, 4096)
            close(ring.fd)
            shm_unlink(ring.name)
        }
        XCTAssertEqual(ring.name, "/" + name)
        ring.mapping.storeBytes(of: UInt32(42), as: UInt32.self)
        XCTAssertThrowsError(try NativeFrameRing.open(name: name, size: 8192))
        XCTAssertEqual(ring.mapping.load(as: UInt32.self), 42)
    }
}
