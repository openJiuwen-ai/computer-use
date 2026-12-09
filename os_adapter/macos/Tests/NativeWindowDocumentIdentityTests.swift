// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest

@testable import ComputerUseDriver

final class NativeWindowDocumentIdentityTests: XCTestCase {
    private let observed = AXUIElementCreateApplication(101)
    private let reported = AXUIElementCreateApplication(102)

    @MainActor func testAttachedWindowCannotSupplyTheObservedDocument() throws {
        let witness = try XCTUnwrap(NativeElementInspection.windowDocumentWitness(
            observed: observed, reported: reported,
            physicalIdentity: { CFEqual($0, self.observed) ? (42, 11) : (42, 12) }))
        XCTAssertTrue(CFEqual(witness, observed))
    }

    @MainActor func testCurrentProxyCanSupplyTheSamePhysicalWindowsDocument() throws {
        let witness = try XCTUnwrap(NativeElementInspection.windowDocumentWitness(
            observed: observed, reported: reported, physicalIdentity: { _ in (42, 11) }))
        XCTAssertTrue(CFEqual(witness, reported))
    }

    @MainActor func testExactWindowDoesNotNeedPhysicalIdentityReads() throws {
        let witness = try XCTUnwrap(NativeElementInspection.windowDocumentWitness(
            observed: observed, reported: observed, physicalIdentity: { _ in
                XCTFail("The original AX window is already known")
                return nil
            }))
        XCTAssertTrue(CFEqual(witness, observed))
    }

    @MainActor func testCurrentProxyNeedsEvidenceForItsWindowAndOwner() throws {
        let detached = try XCTUnwrap(NativeElementInspection.windowDocumentWitness(
            observed: observed, reported: reported,
            physicalIdentity: { CFEqual($0, self.observed) ? (42, 11) : (43, 11) }))
        XCTAssertTrue(CFEqual(detached, observed))

        let unknown = try XCTUnwrap(NativeElementInspection.windowDocumentWitness(
            observed: observed, reported: reported, physicalIdentity: { _ in nil }))
        XCTAssertTrue(CFEqual(unknown, observed))
        XCTAssertNil(NativeElementInspection.windowDocumentWitness(
            observed: nil, reported: reported, physicalIdentity: { _ in (42, 11) }))
    }
}
