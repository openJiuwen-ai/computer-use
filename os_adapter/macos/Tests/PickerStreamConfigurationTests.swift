// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class PickerStreamConfigurationTests: XCTestCase {
    @MainActor func testNextReadRestoresItsSizeAfterAConfirmedUpdateAndCancelledRead() async throws {
        let configuration = PickerStreamConfiguration(width: 1024, height: 768)
        var actualWidth = 1024
        do {
            try await configuration.ensure(width: 640, height: 480, prepare: {}, update: {
                actualWidth = 640
            }, validate: { throw CancellationError() })
            XCTFail("the first image read was cancelled")
        } catch is CancellationError {}

        try await configuration.ensure(width: 1024, height: 768, prepare: {}, update: {
            actualWidth = 1024
        }, validate: {})
        XCTAssertEqual(actualWidth, 1024, "the next read must restore its native stream dimensions")
    }

    @MainActor func testNextReadReconfiguresAfterANativeUpdateWithUnknownEffect() async throws {
        let configuration = PickerStreamConfiguration(width: 1024, height: 768)
        var actualWidth = 1024
        do {
            try await configuration.ensure(width: 640, height: 480, prepare: {}, update: {
                actualWidth = 640
                throw DriverError("the stream did not acknowledge the change")
            }, validate: { XCTFail("an unacknowledged update cannot validate delivery") })
            XCTFail("the update failed")
        } catch is DriverError {}

        try await configuration.ensure(width: 1024, height: 768, prepare: {}, update: {
            actualWidth = 1024
        }, validate: {})
        XCTAssertEqual(actualWidth, 1024, "the last confirmed size no longer proves the native configuration")
    }

    @MainActor func testFailureBeforeUpdateKeepsTheConfirmedConfiguration() async throws {
        let configuration = PickerStreamConfiguration(width: 1024, height: 768)
        do {
            try await configuration.ensure(width: 640, height: 480, prepare: {
                throw RequestDeadlineExceeded()
            }, update: { XCTFail("budget expired before update") }, validate: {})
            XCTFail("the update was never attempted")
        } catch is RequestDeadlineExceeded {}
        try await configuration.ensure(width: 1024, height: 768, prepare: {}, update: {
            XCTFail("the confirmed configuration still matches the requested size")
        }, validate: {})
    }
}
