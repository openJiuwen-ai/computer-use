// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeKeyboardWindowHandoffTests: XCTestCase {
    func testDispatchWaitsForTheAddressedDocumentWithoutSelectingItTwice() async throws {
        var selections = 0, reads = 0
        let receiver = try await NativeKeyboardWindowHandoff.prepareForDispatch(
            maxSamples: 3, check: {}, select: { selections += 1 }, receiver: {
                reads += 1
                return reads >= 2 ? "first document" : nil
            })
        XCTAssertEqual(receiver, "first document")
        XCTAssertEqual(selections, 1)
        XCTAssertEqual(reads, 2)
    }

    func testUserWindowChangeAfterSelectionStopsBeforeAnInputReceiverIsAccepted() async {
        var selections = 0, reads = 0
        do {
            _ = try await NativeKeyboardWindowHandoff.prepareForDispatch(maxSamples: 3, check: {
                if selections > 0 { throw CancellationError() }
            }, select: { selections += 1 }, receiver: { reads += 1; return true })
            XCTFail("a changed window must end preparation")
        } catch is CancellationError {
            XCTAssertEqual(selections, 1)
            XCTAssertEqual(reads, 0)
        } catch { XCTFail(String(describing: error)) }
    }
}
