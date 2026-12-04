// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class WindowCaptureDeclarationTests: XCTestCase {
    private let original = AXUIElementCreateApplication(7101)
    private let reopened = AXUIElementCreateApplication(7102)
    private let originalID: CGWindowID = 7861
    private let rebuiltID: CGWindowID = 7865

    // The archived CP-REV-9 sample still had a same-process SC/CG entry
    // and PNG for 7861. Its complete AX declaration contained only 7865.
    func testOldOffscreenFrameCannotOutliveDeclaredWindow() async {
        XCTAssertThrowsError(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([self.reopened] as CFArray) },
            readMinimized: { .value(kCFBooleanFalse) }, nativeID: { _ in self.rebuiltID }
        )) { error in
            XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
        }
        XCTAssertThrowsError(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([] as CFArray) },
            readMinimized: { .invalid }
        ))
    }

    func testLiveAndUnknownMembershipRetainPixels() async {
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([self.original] as CFArray) },
            readMinimized: { XCTFail("declaration already confirmed"); return .unsupported },
            nativeID: { _ in XCTFail("exact AX element already confirmed"); return nil }
        ))
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([self.reopened] as CFArray) },
            readMinimized: { .value(kCFBooleanFalse) }, nativeID: { _ in self.originalID }
        ))
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .unavailable(.cannotComplete) },
            readMinimized: { XCTFail("failed AX list proves nothing"); return .unsupported }
        ))
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value(["malformed row"] as CFArray) },
            readMinimized: { XCTFail("malformed AX list proves nothing"); return .unsupported }
        ))
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([self.reopened] as CFArray) },
            readMinimized: { .value(kCFBooleanFalse) }, nativeID: { _ in nil }
        ))
    }

    func testHiddenAndMinimizedKeepTheirGeometry() async {
        for (onScreen, hidden): (Bool?, Bool) in [(true, false), (nil, false), (false, true)] {
            XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
                originalID, target: original, onScreen: onScreen, hidden: hidden,
                readWindows: { XCTFail("this state does not require a declaration query"); return .unsupported },
                readMinimized: { XCTFail("this state does not require a minimized query"); return .unsupported }
            ))
        }
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([self.reopened] as CFArray) },
            readMinimized: { .value(kCFBooleanTrue) }, nativeID: { _ in self.rebuiltID }
        ))
        XCTAssertNoThrow(try WindowCaptureDeclaration.requireCurrent(
            originalID, target: original, onScreen: false, hidden: false,
            readWindows: { .value([] as CFArray) },
            readMinimized: { .unavailable(.cannotComplete) }
        ))
    }

    func testExplicitOmittedWindowReadRequiresFreshPositiveDeclaration() async {
        XCTAssertNoThrow(try NativeDirectory.confirmCaptureDeclaration(
            originalID, target: original, readWindows: { .value([self.original] as CFArray) },
            nativeID: { _ in XCTFail("exact retained window already confirmed"); return nil }
        ))
        XCTAssertNoThrow(try NativeDirectory.confirmCaptureDeclaration(
            originalID, target: nil, readWindows: { .value([self.original] as CFArray) },
            nativeID: { _ in self.originalID }
        ))
        // A closed panel keeps its original SCK/Quartz row, but only the
        // rebuilt physical window is still in the current declaration.
        XCTAssertThrowsError(try NativeDirectory.confirmCaptureDeclaration(
            originalID, target: original, readWindows: { .value([self.reopened] as CFArray) },
            nativeID: { _ in self.rebuiltID }
        )) { error in
            XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
        }
        XCTAssertThrowsError(try NativeDirectory.confirmCaptureDeclaration(
            originalID, target: original, readWindows: { .unavailable(.cannotComplete) }
        ))
    }
}
