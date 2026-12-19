// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeBoundInputReuseTests: XCTestCase {
    func testBoundElementRetainsItsReferenceBeforeTheLeaseWithoutScanningTheWindow() throws {
        var collections = 0
        var query = NativeWindowQueryAPI(attribute: { _, _ in nil })
        query.trusted = {
            collections += 1
            return false
        }
        let owner = NSRunningApplication.current
        let registry = ApplicationElements()
        let state = NativeDesktopState(
            applications: NativeApplicationAccess(windowQuery: query, registry: registry),
            appSelections: AppSelections(validateOwner: { _ in }))
        let runtime = NativeExecution(state: state, session: "test", cancelActive: {}, cancelForSharingStop: {})
        runtime.directory = NativeDirectory(state: state, session: "test", windowServices: .init(list: { _ in [] }))
        let access = runtime.resourceAccess
        let instance = state.appSelections.get(owner: owner, root: "first")
        let element = AXUIElementCreateApplication(1101)
        access.directory.remember(
            .init(owner: owner, window: "first", scope: "surface", parent: nil, element: element, native: nil))
        let identity = ElementIdentity(facts: .init(values: [kAXRoleAttribute: kAXButtonRole]))
        let ref = registry.observe(
            .init(pid: owner.processIdentifier, launched: owner.launchDate, element: element, scope: "surface"),
            evidence: .init(identity: identity, provider: nil, context: []),
            value: .init(
                application: owner, launched: owner.launchDate, element: element, scope: "surface", role: kAXButtonRole,
                identity: identity))
        let target: [String: Any] = [
            "session": "test", "instance": instance.id, "rootWindow": "first", "surface": "surface", "node": ref,
            "capture": NSNull()
        ]
        let begin = try NativeBeginRequest([
            "mode": "write", "intent": ["kind": "key", "parameters": ["key": "Tab"], "globalInput": false],
            "target": target
        ])
        let retained = try ResolveNativeResourceTargetPass.run(begin, access: access)
        defer { retained.releaseNode() }
        XCTAssertTrue(NSDictionary(dictionary: retained.initial).isEqual(to: target))
        XCTAssertEqual(collections, 0)
        // Retention is not authorization. The live boundary must reject this unavailable window.
        XCTAssertThrowsError(try NativeResourceScope.prepareAndCheck(begin, resolved: retained, access: access))
        XCTAssertFalse(state.effectPossible)
    }

    func testFixedDocumentConsumesOnlyTheCurrentExactWindowSample() throws {
        var collections = 0
        var query = NativeWindowQueryAPI(attribute: { _, _ in nil })
        query.trusted = {
            collections += 1
            return false
        }
        let owner = NSRunningApplication.current
        let state = NativeDesktopState(
            applications: NativeApplicationAccess(windowQuery: query),
            appSelections: AppSelections(validateOwner: { _ in }))
        let runtime = NativeExecution(state: state, session: "test", cancelActive: {}, cancelForSharingStop: {})
        let access = runtime.resourceAccess
        let instance = state.appSelections.get(owner: owner, root: "first")
        let window = AXUIElementCreateApplication(1101)
        let other = AXUIElementCreateApplication(1102)
        access.directory.remember(
            .init(owner: owner, window: "first", scope: "surface", parent: nil, element: window, native: nil))
        let wire: [String: Any] = [
            "session": "test", "instance": instance.id, "rootWindow": "first", "surface": "surface", "node": NSNull(),
            "capture": NSNull()
        ]
        let expected = NativeApplicationReader.Window(ref: "first", title: "", element: window)
        func fixed(_ rows: [NativeApplicationReader.Window], receiver: AXUIElement) throws -> AXUIElement? {
            let binding = NativeInputBinding(
                NativeInputScope(
                    wire: wire, application: owner, window: receiver, menuRoot: nil, blocked: [],
                    windowEvidence: .init(windows: rows)))
            return try access.scopes.fixedInputWindow(binding.unit)?.window
        }
        XCTAssertEqual(try fixed([expected], receiver: window), window)
        XCTAssertEqual(collections, 0)
        XCTAssertNil(try fixed([], receiver: window))
        XCTAssertNil(try fixed([expected, expected], receiver: window))
        XCTAssertNil(try fixed([expected], receiver: other))
        XCTAssertNil(try fixed([.init(ref: "first", title: "", element: other)], receiver: other))
        XCTAssertNil(try access.scopes.fixedInputWindow(.live(wire)))
        XCTAssertEqual(collections, 5, "A later explicit query always takes its own live sample")
    }
}
