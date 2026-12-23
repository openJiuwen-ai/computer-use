// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeSelectionSetterTests: XCTestCase {
    func testAlreadyExpiredRequestDoesNotSampleOrMarkAnEdit() {
        let element = AXUIElementCreateApplication(101)
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "native_text_edit", intent: "replace", target: [:],
            globalInputAllowed: false, snapshot: { [:] }, emit: { records.append($0) })
        XCTAssertThrowsError(try RequestDiagnostics.$deadline.withValue(0) {
            try NativeInputActivity.$current.withValue(activity) {
                try NativeSelectionSetter.set(
                    element, attribute: kAXSelectedTextAttribute, value: "fixture" as CFString,
                    check: { XCTFail("expired selection was sampled") },
                    onDispatch: { _ in XCTFail("expired dispatch was recorded") },
                    configure: { _ in .success }, invoke: { _, _, _ in XCTFail("expired setter ran"); return .success })
            }
        }) { error in XCTAssertTrue(error is RequestDeadlineExceeded) }
        XCTAssertFalse(records.contains { $0["phase"] as? String == "willCall" })
    }

    func testSelectionAndContentUseTheLastLiveRangeBeforeRecordingDispatch() throws {
        let element = AXUIElementCreateApplication(101)
        for attribute in [kAXSelectedTextRangeAttribute, kAXSelectedTextAttribute] {
            for mode in ["ready", "sample", "scope", "configure", "nativeError"] {
                var phases = [String](), records = [[String: Any]]()
                var current = true
                let activity = NativeInputActivity(
                    operation: "operation", step: 1, command: "native_text_edit", intent: "replace",
                    target: [:], globalInputAllowed: false, snapshot: {
                        if mode == "sample" { current = false }
                        return [:]
                    }, emit: { records.append($0) })
                // Ignore the operation's initial read, which precedes the live selection.
                current = true
                let result = Result {
                    try NativeInputActivity.$current.withValue(activity) {
                        try NativeSelectionSetter.set(
                            element, attribute: attribute, value: "fixture" as CFString,
                            check: {
                                phases.append("selection")
                                guard current else { throw NativeRouteUnavailable(description: "range changed") }
                            },
                            onDispatch: { final in
                                phases.append("scope")
                                if mode == "scope" { current = false }
                                try final()
                                phases.append("dispatch")
                            }, configure: { checked in
                                phases.append("configure")
                                XCTAssertTrue(CFEqual(checked, element))
                                return mode == "configure" ? .cannotComplete : .success
                            }, invoke: { receiver, key, _ in
                                phases.append("invoke")
                                XCTAssertTrue(CFEqual(receiver, element))
                                XCTAssertEqual(key as String, attribute)
                                return mode == "nativeError" ? .cannotComplete : .success
                            })
                    }
                }
                let posted = mode == "ready" || mode == "nativeError"
                if posted {
                    XCTAssertEqual(try result.get(), mode == "nativeError" ? .cannotComplete : .success)
                    XCTAssertEqual(phases, ["scope", "selection", "configure", "dispatch", "invoke"])
                } else {
                    XCTAssertThrowsError(try result.get()) { error in XCTAssertTrue(error is NativeRouteUnavailable) }
                    XCTAssertFalse(phases.contains("invoke"), mode)
                    XCTAssertFalse(phases.contains("dispatch"), mode)
                }
                let began = records.filter { $0["phase"] as? String == "willCall" }
                let ended = records.filter { $0["phase"] as? String == "didReturn" }
                XCTAssertEqual(began.count, 1, mode)
                XCTAssertEqual(ended.count, 1, mode)
                XCTAssertEqual(ended.first?["nativeInvoked"] as? Bool, posted, mode)
            }
        }
    }
}
