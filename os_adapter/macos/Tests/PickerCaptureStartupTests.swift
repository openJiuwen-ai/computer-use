// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

final class PickerCaptureStartupTests: XCTestCase {
    @available(macOS 15.2, *)
    @MainActor private final class Presentation: PickerWindowPresentation {
        var displayed = 0
        var deactivated = 0

        func begin(observing observer: any SCContentSharingPickerObserver, maximumWindows: Int) {}
        func presentWindow() { displayed += 1 }
        func finishPreparing() {}
        func end(observing observer: any SCContentSharingPickerObserver) { deactivated += 1 }
    }

    @MainActor private final class Stream: WindowSharingStream {
        var stops = 0

        func startCapture() async throws {}
        func stopCapture() async throws { stops += 1 }
    }

    func testOnlyExplicitHostModeParsesExactOrderedWindowIdentities() throws {
        let ordinary = try PickerCaptureStartup(["--connect-stdio", "/example"])
        XCTAssertFalse(ordinary.enabled)
        XCTAssertTrue(ordinary.windows.isEmpty)
        let prepared = try PickerCaptureStartup([
            "--capture-picker-only", "--capture-picker-window", "467:92", "--capture-picker-window", "785:213",
        ])
        XCTAssertTrue(prepared.enabled)
        XCTAssertEqual(prepared.windows, [.init(id: 467, pid: 92), .init(id: 785, pid: 213)])
        let reconnected = try PickerCaptureStartup(["--capture-picker-only"])
        XCTAssertTrue(reconnected.enabled)
        XCTAssertTrue(reconnected.windows.isEmpty)
        XCTAssertThrowsError(try PickerCaptureStartup(["--capture-picker-window", "467:92"]))
        for bad in ["0:92", "467:1", "467:+92", "467:92:14", "467:2147483648", "467:", "467: 92"] {
            XCTAssertThrowsError(try PickerCaptureStartup(["--capture-picker-only", "--capture-picker-window", bad]))
        }
        XCTAssertThrowsError(try PickerCaptureStartup([
            "--capture-picker-only", "--capture-picker-window", "467:92", "--capture-picker-window", "467:213",
        ]))
    }

    @MainActor func testAnUnselectedWindowHasALocalImageGap() async throws {
        let sharing = WindowSharing(pickerOnly: true)
        let owner = NSRunningApplication.current
        let mapping = WindowGeometry.WindowMapping(
            id: 467, pid: owner.processIdentifier, frame: CGRect(x: 0, y: 0, width: 640, height: 400),
            title: nil, width: 640, height: 400)
        do {
            _ = try await sharing.pickerImage(mapping, owner: owner)
            XCTFail("a picker-only session has no pixels for a window the user did not authorize")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
            XCTAssertEqual((error as? DriverError)?.captureAccessUnavailable, false)
        }
    }

    @available(macOS 15.2, *)
    @MainActor func testSystemStopCancelsAPendingPickerWithoutWaitingForAnotherSelection() async throws {
        let sharing = WindowSharing(pickerOnly: true)
        let picker = Presentation()
        let app = NSRunningApplication.current
        let owner = NativeProcessIdentity(pid: 92, parent: 1, seconds: 2, microseconds: 0, executable: "/example/test-app")
        var receipts = [[String: Any]]()
        let setup = PickerCaptureSetup(sharing: sharing, picker: picker, windowOwner: { _ in owner }, report: {
            receipts.append($0)
        })
        let selected = Stream(), other = Stream()
        try await sharing.start(selected, in: 467, owner: app)
        try await sharing.start(other, in: 785, owner: app)
        setup.begin([.init(id: 851, pid: owner.pid)])
        XCTAssertEqual(picker.displayed, 1)
        XCTAssertTrue(receipts.isEmpty)

        let stopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
        await sharing.streamStopped(selected, with: stopped)

        XCTAssertEqual(picker.deactivated, 1)
        XCTAssertEqual(receipts.map { $0["status"] as? String }, ["failed"])
        XCTAssertTrue((receipts.first?["reason"] as? String)?.contains("stopped by the user") == true)
        XCTAssertEqual(other.stops, 1)
        await setup.close()
        XCTAssertEqual(picker.deactivated, 1, "closing the driver must not deactivate the picker twice")
        XCTAssertEqual(receipts.count, 1)
    }

    @available(macOS 15.2, *)
    @MainActor func testStoppedSharingDoesNotOpenAnotherPicker() async throws {
        let sharing = WindowSharing(pickerOnly: true)
        let stream = Stream()
        try await sharing.start(stream, in: 467, owner: .current)
        await sharing.streamStopped(stream, with: NSError(domain: SCStreamErrorDomain,
                                                         code: SCStreamError.Code.userStopped.rawValue))
        let picker = Presentation()
        var receipts = [[String: Any]]()
        let setup = PickerCaptureSetup(sharing: sharing, picker: picker, windowOwner: { _ in
            XCTFail("do not look up a window after authorization was revoked")
            return nil
        }, report: { receipts.append($0) })
        setup.begin([.init(id: 467, pid: 92)])
        XCTAssertEqual(picker.displayed, 0)
        XCTAssertEqual(receipts.map { $0["status"] as? String }, ["failed"])
    }

    @available(macOS 15.2, *)
    @MainActor func testLosingAnEarlierRequiredStreamEndsThePendingSelection() async throws {
        let sharing = WindowSharing(pickerOnly: true)
        let picker = Presentation()
        let owner = NativeProcessIdentity(pid: 92, parent: 1, seconds: 2, microseconds: 0, executable: "/example/test-app")
        var receipts = [[String: Any]]()
        let setup = PickerCaptureSetup(sharing: sharing, picker: picker, windowOwner: { _ in owner }, report: {
            receipts.append($0)
        })
        let required = Stream(), unrelated = Stream()
        try await sharing.start(required, in: 467, owner: .current)
        try await sharing.start(unrelated, in: 785, owner: .current)
        setup.begin([.init(id: 467, pid: owner.pid), .init(id: 851, pid: owner.pid)])
        let ended = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.noCaptureSource.rawValue,
                            userInfo: [NSLocalizedDescriptionKey: "the selected window closed"])

        await sharing.streamStopped(unrelated, with: ended)
        XCTAssertEqual(picker.deactivated, 0)
        XCTAssertTrue(receipts.isEmpty)

        await sharing.streamStopped(required, with: ended)
        XCTAssertEqual(picker.deactivated, 1)
        XCTAssertEqual(receipts.map { $0["status"] as? String }, ["failed"])
        XCTAssertTrue((receipts.first?["reason"] as? String)?.contains("the selected window closed") == true)
        XCTAssertNoThrow(try sharing.checkAvailable())
        await setup.close()
    }
}
