// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativePasteReleaseTests: XCTestCase {
    @MainActor func testPasteObservationGetsPreciseWakeWithoutShorteningTheChord() async throws {
        for precise in [false, true] {
            var waits = [Int]()
            let start = DispatchTime.now()
            try await Input.sustainKey(preciseRelease: precise, waitPrecisely: { duration in
                waits.append(duration)
                try await NativeDirectedInputDelay.wait(duration)
            })
            XCTAssertEqual(waits, precise ? [15] : [])
            XCTAssertGreaterThanOrEqual(DispatchTime.now(), start + .milliseconds(15))
        }
    }

    @MainActor func testBorrowedWindowShortcutReleasesPromptlyWithoutObservingPaste() async throws {
        let app = NativeProcessIdentity(pid: 100, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let user = NativeForegroundWindow(element: AXUIElementCreateApplication(101), id: 1)
        let target = NativeForegroundWindow(element: AXUIElementCreateApplication(102), id: 2)
        let owner = NativeForegroundResponsibility(
            snapshot: { .init(foregroundPID: app.pid, activity: [0]) },
            process: { _ in app }, window: { _ in user }, watchActivation: false)
        try await NativeForegroundResponsibility.$current.withValue(owner) {
            let scope = NativeForegroundRestorationScope(
                target: app, onPreparation: { _ in }, onCleanupUnknown: { XCTFail() },
                afterInput: true, inputState: { .notDispatched }, presentation: { .absent })
            try scope.claimLocalWindowSelection(previous: user, selected: target)
            try await NativeForegroundRestorationScope.$current.withValue(scope) {
                var waits = [Int]()
                try await Input.sustainKey(
                    preciseRelease: false, opportunity: { _ in XCTFail("no editor observation for this key") },
                    waitPrecisely: { waits.append($0) })
                XCTAssertEqual(waits, [15])
            }
            _ = try await scope.finish()
        }
    }
}
