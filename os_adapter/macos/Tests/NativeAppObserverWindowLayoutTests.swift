// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class NativeAppObserverWindowLayoutTests: XCTestCase {
    func testLayoutTokenRequiresTheExactTrackedRootAndAppStamp() throws {
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 1,
                                            seconds: 1, microseconds: 0, executable: "/fixture")
        var services = NativeAppObserver.Services()
        services.process = { _ in process }
        services.register = { _, _ in .init(observer: nil, notifications: ["AXLayoutChanged"], stop: {}) }
        let observer = NativeAppObserver(services: services, watchTermination: false)
        defer { observer.stop() }
        func stamp(session: String = "session") throws -> NativeAppObserver.Stamp {
            try XCTUnwrap(observer.status(owner: owner, application: "app", session: session, expected: process).stamp)
        }

        let initial = try stamp()
        let scope = NativeAppObserver.WindowLayoutScope(instance: "instance", surface: "surface", window: "window",
                                                       id: 81)
        let alias = NativeAppObserver.WindowLayoutScope(instance: "alias", surface: "other-surface",
                                                       window: "other-window", id: 82)
        let root = AXUIElementCreateApplication(802)
        let unrelated = AXUIElementCreateApplication(803)
        let replacement = AXUIElementCreateApplication(804)
        observer.trackWindowLayout(initial, process: process, scope: scope, root: root)
        func layout(_ element: AXUIElement) {
            observer.recordEvent(pid: process.pid, incarnation: initial.incarnation, name: "AXLayoutChanged",
                                 element: element)
        }
        layout(unrelated)
        let afterUnrelated = try stamp()
        XCTAssertNotEqual(afterUnrelated.token, initial.token)
        XCTAssertNil(observer.windowLayoutToken(afterUnrelated, process: process, scope: scope, root: root))

        layout(AXUIElementCreateApplication(802))
        let afterLayout = try stamp()
        XCTAssertEqual(observer.windowLayoutToken(afterLayout, process: process, scope: scope, root: root),
                       afterLayout.token)
        XCTAssertNil(observer.windowLayoutToken(afterUnrelated, process: process, scope: scope, root: root))
        XCTAssertNil(observer.windowLayoutToken(afterLayout, process: process, scope: alias, root: root))
        XCTAssertNil(observer.windowLayoutToken(afterLayout, process: process, scope: scope, root: replacement))

        observer.trackWindowLayout(afterLayout, process: process, scope: alias, root: root)
        layout(root)
        let ambiguous = try stamp()
        XCTAssertNotEqual(ambiguous.token, afterLayout.token)
        XCTAssertNil(observer.windowLayoutToken(ambiguous, process: process, scope: scope, root: root))
        XCTAssertNil(observer.windowLayoutToken(ambiguous, process: process, scope: alias, root: root))

        observer.trackWindowLayout(ambiguous, process: process, scope: scope, root: replacement)
        XCTAssertNil(observer.windowLayoutToken(ambiguous, process: process, scope: scope, root: replacement))
        layout(replacement)
        let afterReplacement = try stamp()
        XCTAssertEqual(observer.windowLayoutToken(afterReplacement, process: process, scope: scope, root: replacement),
                       afterReplacement.token)

        let nextSession = try stamp(session: "new-session")
        XCTAssertNotEqual(nextSession.incarnation, initial.incarnation)
        XCTAssertNil(observer.windowLayoutToken(nextSession, process: process, scope: scope, root: replacement))
    }
}
