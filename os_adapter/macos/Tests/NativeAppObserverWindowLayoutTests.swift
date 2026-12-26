// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class NativeAppObserverWindowLayoutTests: XCTestCase {
    func testEventSourceMustBeUniqueSinceWaitToken() async throws {
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 1,
                                            seconds: 1, microseconds: 0, executable: "/fixture")
        var services = NativeAppObserver.Services()
        services.process = { _ in process }
        services.register = { _, _ in .init(observer: nil, notifications: ["AXValueChanged", "AXFocusedUIElementChanged"], stop: {}) }
        let observer = NativeAppObserver(services: services, watchTermination: false)
        defer { observer.stop() }
        let field = AXUIElementCreateApplication(102)
        observer.resolveSource = { element, _ in CFEqual(element, field) ? "first" : "second" }
        let stamp = try XCTUnwrap(observer.status(
            owner: owner, application: "app", session: "test", expected: process).stamp)
        observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: "AXValueChanged", element: field)
        let first = try await observer.wait(owner: owner, application: "app", session: "test",
                                            after: stamp.token, timeoutMs: 10)
        XCTAssertEqual(first.sourceNode, "first")
        observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: "AXValueChanged",
                             element: AXUIElementCreateApplication(103))
        let mixed = try await observer.wait(owner: owner, application: "app", session: "test",
                                            after: stamp.token, timeoutMs: 10)
        XCTAssertNil(mixed.sourceNode)
        XCTAssertEqual(mixed.valueSourceNodes, ["first", "second"])
        observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation,
                             name: "AXFocusedUIElementChanged", element: field)
        let next = try await observer.wait(owner: owner, application: "app", session: "test",
                                           after: XCTUnwrap(first.stamp).token, timeoutMs: 10)
        XCTAssertEqual(next.focusSourceNode, "first")
        XCTAssertEqual(next.valueSourceNodes, ["second"])
    }

    func testArmedValueObservationOnlyTracksTheExactPendingField() throws {
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 1,
                                            seconds: 1, microseconds: 0, executable: "/fixture")
        var services = NativeAppObserver.Services()
        services.process = { _ in process }
        services.register = { _, _ in
            .init(observer: nil, notifications: ["AXValueChanged", "AXLayoutChanged"], stop: {})
        }
        let observer = NativeAppObserver(services: services, watchTermination: false)
        let field = AXUIElementCreateApplication(102)
        let sibling = AXUIElementCreateApplication(103)
        XCTAssertNil(observer.observeField(owner, field))
        let stamp = try XCTUnwrap(observer.status(
            owner: owner, application: "app", session: "test", expected: process).stamp)
        let watch = try XCTUnwrap(observer.observeField(owner, field))
        XCTAssertNil(watch.changedAt)
        for (name, target) in [("AXValueChanged", sibling), ("AXLayoutChanged", field)] {
            observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: name, element: target)
        }
        XCTAssertNil(watch.changedAt)
        observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: "AXValueChanged", element: field)
        let matched = try XCTUnwrap(watch.changedAt)
        observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: "AXValueChanged", element: sibling)
        XCTAssertEqual(watch.changedAt, matched)
        XCTAssertTrue(watch.active)
        observer.stop()
        XCTAssertFalse(watch.active)
        XCTAssertNil(observer.observeField(owner, field))
    }

    func testHeldDragRechecksAnObservedWindowChangeBeforeTheNextMoveAndReleasesOnce() async throws {
        enum Case: CaseIterable { case sheet, sibling, layout }
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 1,
                                            seconds: 1, microseconds: 0, executable: "/fixture")
        for scenario in Case.allCases {
            var services = NativeAppObserver.Services()
            services.process = { _ in process }
            services.register = { _, _ in
                .init(observer: nil, notifications: ["AXLayoutChanged", "AXWindowCreated", "AXSheetCreated"], stop: {})
            }
            let observer = NativeAppObserver(services: services, watchTermination: false)
            defer { observer.stop() }
            let armed = try XCTUnwrap(observer.status(owner: owner, application: "app", session: "s", expected: process).stamp)
            let scope = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "root", surface: "surface")
            let session = NativeDragSession()
            let id = UUID().uuidString
            var events = [CGEventType](), positions = [CGPoint](), checks = 0, leases = 0
            try await session.begin(
                parameters: ["gestureId": id, "timeoutMs": 5_000, "x": 100, "y": 120],
                source: Input.source(), takeDesktop: { { leases += 1 } }, check: {}, onDispatch: {},
                post: { event in
                    events.append(event.type)
                    if event.type == .leftMouseDragged {
                        positions.append(event.location)
                        if positions.count == 3 {
                            let name = scenario == .sheet ? "AXSheetCreated" :
                                scenario == .sibling ? "AXWindowCreated" : "AXLayoutChanged"
                            observer.recordEvent(pid: process.pid, incarnation: armed.incarnation, name: name)
                        }
                    }
                    if event.type == .leftMouseUp { XCTAssertEqual(positions.last, event.location) }
                }, postRelease: { _ in XCTFail("unexpected deadline release") }, onPosted: {}, scope: scope, windowID: 72)
            let boundary = NativeScopeResolver.heldDragBoundary(
                sample: { observer.windowScopeEpoch(owner: owner, session: "s") },
                blockers: { checks += 1; return scenario == .sheet ? ["sheet"] : [] })
            var failure: FailureCode?
            do {
                try await session.move(
                    parameters: ["gestureId": id, "x": 148, "y": 120], check: { try boundary?() }, onDispatch: {},
                    onPosted: {}, scope: scope, windowID: 72)
            } catch let error as DriverError { failure = error.code }
            let explicit = try await session.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
            XCTAssertEqual(explicit, scenario != .sheet)
            XCTAssertEqual(checks, scenario == .layout ? 0 : 1)
            XCTAssertEqual(failure, scenario == .sheet ? .blockedByModal : nil)
            XCTAssertEqual(positions.count, scenario == .sheet ? 3 : 7)
            XCTAssertEqual(events.filter { $0 == .leftMouseDown }.count, 1)
            XCTAssertEqual(events.filter { $0 == .leftMouseUp }.count, 1)
            XCTAssertEqual(leases, 1)
        }
    }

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
