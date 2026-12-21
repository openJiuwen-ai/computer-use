// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest

@testable import ComputerUseDriver

@MainActor final class NativePendingDragDocumentTests: XCTestCase {
    func testOnlyItsObservedWindowCanDeclareTheMovementDocument() throws {
        let window = AXUIElementCreateApplication(28)
        let other = AXUIElementCreateApplication(29)
        let element = AXUIElementCreateApplication(30)
        func identity(_ role: String, _ value: String) -> ElementIdentity {
            ElementIdentity(facts: .init(values: [kAXRoleAttribute: role, kAXDocumentAttribute: value]))
        }
        func context(_ member: AXUIElement, _ role: String, _ value: String) -> ApplicationElements.Context {
            .init(native: .init(pid: 28, launched: nil, element: member), identity: identity(role, value))
        }
        var target = ApplicationElements.Target(
            application: .current, launched: nil, element: element, scope: "scope",
            role: kAXButtonRole, identity: identity(kAXButtonRole, "file:///leaf"))
        target.context = [context(other, kAXWindowRole, "file:///other"),
                          context(window, kAXSheetRole, "file:///sheet"),
                          context(window, "AXWebArea", "https://example.test")]
        let root = ApplicationElements.Target(
            application: .current, launched: nil, element: window, scope: "scope",
            role: kAXWindowRole, identity: identity(kAXWindowRole, "file:///direct"))
        XCTAssertEqual(NativeApplicationAccess.windowDocument(of: root, matching: window), "file:///direct")
        XCTAssertNil(NativeApplicationAccess.windowDocument(of: root, matching: other))
        XCTAssertNil(NativeApplicationAccess.windowDocument(of: target, matching: window))
        target.context.insert(context(window, kAXWindowRole, "file:///original"), at: 0)
        XCTAssertEqual(NativeApplicationAccess.windowDocument(of: target, matching: window), "file:///original")
        XCTAssertEqual(NativeApplicationAccess.windowDocument(of: target, matching: other), "file:///other")
        XCTAssertNil(NativePointerUnit.pendingElementDocument(nil, window: window, observed: { _, _ in
            XCTFail("an image has its own scope")
            return "file:///unexpected"
        }))
    }

    func testOneShotNamedDragStopsAtTheSamePositiveDocumentChange() async throws {
        let window = AXUIElementCreateApplication(8114)
        let source: [String: Any] = ["session": "s", "instance": "app", "rootWindow": "w",
                                     "surface": "v", "node": "grip", "capture": NSNull()]
        var destination = source
        destination["node"] = "dock"
        for image in [false, true] {
            let from: [String: Any] = image ? ["x": 54, "y": 108] : ["element": source]
            let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag",
                parameters: ["from": from, "to": ["element": destination]], foreground: false)
            let drag = try XCTUnwrap(intent.addressedDrag)
            var moves = [CGPoint](), releases = [CGPoint](), checks = 0
            let document = NativePointerUnit.pendingElementDocument(
                drag.to.target?.node, window: window,
                observed: { ref, _ in ref == "dock" ? "file:///A" : nil },
                read: { _ in checks += 1; return .value(moves.count == 3 ? "file:///B" : "file:///A") })
            let check = NativeAddressedDrag.heldCheck(for: drag, observed: { _ in nil }, checkCapture: {
                if moves.count == 3 { throw DriverError("image document changed", code: .staleTarget) }
            }, checkDestination: document, checkOperation: {})
            let events = try NativePointerEvents(
                request: intent, from: CGPoint(x: 54, y: 108), to: CGPoint(x: 94, y: 108),
                viewport: CGSize(width: 240, height: 160), source: Input.source(), windowID: 89,
                positionBeforeGesture: true)
            do {
                try await events.deliver(
                    check: { _, held in if held { try check() } },
                    post: { event, point in
                        if event.type == .leftMouseDragged { moves.append(point) }
                        if event.type == .leftMouseUp { releases.append(point) }
                    }, canRelease: { true }, skipped: { XCTFail("held pair lost release") },
                    onDispatch: {}, onPosted: {}, sleep: { _ in })
                XCTFail("sent past a changed destination document")
            } catch let error as DriverError { XCTAssertEqual(error.code, .staleTarget) }
            XCTAssertEqual(moves.count, 3)
            XCTAssertEqual(releases, [try XCTUnwrap(moves.last)])
            XCTAssertEqual(checks, image ? 0 : 4)
        }
    }

    func testImagePressAndElementMoveKeepOnlyThePendingDestinationDocument() async throws {
        enum Change { case during, between, untouched, unavailable, undeclared }
        for change in [Change.during, .between, .untouched, .unavailable, .undeclared] {
            let window = AXUIElementCreateApplication(8114)
            let mapping = WindowGeometry.WindowMapping(
                id: 89, pid: 8114, frame: CGRect(x: 0, y: 0, width: 240, height: 160),
                title: nil, width: 480, height: 320)
            let scope = NativeDragSession.Scope(session: "s", instance: "app", rootWindow: "w", surface: "v")
            let session = NativeDragSession()
            let id = UUID().uuidString
            var actual: AXRead<String> = .value("file:///A")
            let observer = CapturedWindowIdentity(readDocument: { _, _ in actual })
            try observer.beginCapture(window)
            var drag = 0, presses = 0, releases = [CGPoint](), movedTo = 0
            try await session.begin(
                parameters: ["gestureId": id, "x": 54, "y": 108, "timeoutMs": 5000],
                source: Input.source(), takeDesktop: { {} },
                check: { try observer.validateObservation() }, onDispatch: {},
                post: { event in
                    switch event.type {
                    case .leftMouseDown: presses += 1
                    case .leftMouseDragged:
                        drag += 1
                        if drag == 3 {
                            if change == .during || change == .undeclared { actual = .value("file:///B") }
                            if change == .unavailable { actual = .unavailable(.cannotComplete) }
                        }
                    case .leftMouseUp: releases.append(event.location)
                    default: break
                    }
                }, postRelease: { _ in }, onPosted: {}, scope: scope, windowID: mapping.id)
            var reads = 0
            func move(to x: Int, document: String?) async throws {
                let check = NativePointerUnit.pendingElementDocument(
                    "target", window: window, observed: { _, _ in document },
                    read: { _ in reads += 1; return actual })
                try await session.move(
                    parameters: ["gestureId": id, "x": x, "y": 108], check: { try check?() },
                    onDispatch: { movedTo += 1 }, onPosted: {}, scope: scope, windowID: mapping.id)
            }
            var failure: Error?
            do {
                if change == .between {
                    try await move(to: 70, document: "file:///A")
                    // A fresh observation authorizes a new endpoint on the same original window.
                    actual = .value("file:///B")
                }
                try await move(to: 94, document: change == .undeclared ? nil : change == .between ? "file:///B" : "file:///A")
            } catch { failure = error }
            _ = try await session.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
            XCTAssertEqual(presses, 1)
            XCTAssertEqual(movedTo, change == .between ? 2 : 1)
            XCTAssertEqual(drag, change == .during ? 3 : 6)
            XCTAssertEqual(releases, [CGPoint(x: change == .during ? 70 : 94, y: 108)])
            if change == .during { XCTAssertEqual((failure as? ClassifiedFailure)?.code, .staleTarget) }
            else { XCTAssertNil(failure) }
            if change == .undeclared { XCTAssertEqual(reads, 0) }
        }
    }
}
