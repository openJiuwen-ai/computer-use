// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Darwin
import XCTest
@testable import ComputerUseDriver

final class WindowFrameTransferTests: XCTestCase {
    private func name() -> String {
        "cua" + UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased().prefix(16)
    }

    private func image(_ values: [UInt8]) throws -> CGImage {
        let data = try XCTUnwrap(CGDataProvider(data: Data(values) as CFData))
        let color = try XCTUnwrap(CGColorSpace(name: CGColorSpace.sRGB))
        return try XCTUnwrap(
            CGImage(
                width: 2, height: 1, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: 8, space: color,
                bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue), provider: data,
                decode: nil, shouldInterpolate: false, intent: .defaultIntent))
    }

    private func requireAvailable(_ name: String) throws {
        let next = try NativeFrameRing.open(name: name, size: 4096)
        munmap(next.mapping, 4096)
        close(next.fd)
        shm_unlink(next.name)
    }

    func testSlotCannotReplaceAnotherPublicationAndRetiresOnNextFrameAndClose() throws {
        let transfer = WindowFrameTransfer(), first = name(), second = name()
        let frame = try image([255, 0, 0, 255, 0, 128, 0, 128])
        XCTAssertFalse(transfer.publish(frame, name: "/bad"))
        XCTAssertTrue(transfer.publish(frame, name: first))
        let other = WindowFrameTransfer()
        XCTAssertFalse(other.publish(frame, name: first))
        XCTAssertFalse(transfer.publish(frame, name: first))
        XCTAssertTrue(transfer.publish(frame, name: second))
        try requireAvailable(first)
        transfer.close()
        try requireAvailable(second)
    }

    func testAllTransparentOutputCannotBePublished() throws {
        let transfer = WindowFrameTransfer(), slot = name()
        XCTAssertFalse(transfer.publish(try image(Array(repeating: 0, count: 8)), name: slot))
        try requireAvailable(slot)
    }
}
