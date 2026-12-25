// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowReadIdentityTests: XCTestCase {
    func testOnlyALiveDeclaredRootCanConfirmAnObservationWithoutAnOrderedList() throws {
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(
            pid: owner.processIdentifier, parent: 0, seconds: 1, microseconds: 0, executable: "/fixture")
        let native = NativeWindows.Window(
            application: owner, process: process,
            mapping: .init(id: 801, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0), onScreen: true)
        let root = AXUIElementCreateApplication(process.pid)
        var surface = NativeDirectory.Surface(
            owner: owner, window: "win", scope: "scope", parent: nil, element: root, native: native,
            declaredCaptureWindowID: 801)
        let state = NativeDesktopState(appSelections: AppSelections(validateOwner: { _ in }))
        let instance = state.appSelections.get(owner: owner, root: surface.window).id
        var current: NativeProcessIdentity? = process
        var number: CGWindowID? = 801
        var provider = process.pid
        var role: String? = kAXWindowRole
        var calls = 0
        var row: [String: Any]? = [kCGWindowOwnerPID as String: process.pid]
        let directory = NativeDirectory(
            state: state, session: "test",
            windowServices: .init(
                owner: { _ in }, process: { _ in current },
                info: { _ in
                    calls += 1
                    return row
                }, axWindow: { _ in number.map { (provider, $0) } }, role: { _ in role }))
        directory.remember(surface)
        func read() throws {
            _ = try directory.windowScope(instance: instance, root: "win", surface: "scope", preferAX: true)
        }
        // Global input permission alone does not select the foreground read profile.
        state.configureInputAuthorization(globalInputAllowed: true)
        try read()
        XCTAssertEqual(calls, 1)
        surface.foregroundObservation = true
        directory.remember(surface)
        try read()
        XCTAssertEqual(calls, 1)
        try directory.validateWindow(surface)
        XCTAssertEqual(calls, 2)  // Delivery still checks the native window.
        role = nil
        try read()
        role = kAXWindowRole
        number = 802
        try read()
        number = nil
        try read()
        XCTAssertEqual(calls, 5)
        row = nil
        XCTAssertThrowsError(try read())
        number = 801
        provider += 1
        XCTAssertThrowsError(try read())
        provider = process.pid
        surface.declaredCaptureWindowID = nil
        XCTAssertThrowsError(try directory.validateWindow(surface, preferAX: true))
        current = nil
        XCTAssertThrowsError(try read())
    }
}
