// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest

@testable import ComputerUseDriver

final class NativeObservedChildWindowTests: XCTestCase {
    private let windows: [AppSelection.Window] = [
        .init(ref: "document", parent: nil, modal: false),
        .init(ref: "panel", parent: "document", modal: false),
        .init(ref: "child", parent: "panel", modal: false),
        .init(ref: "other-document", parent: nil, modal: false),
        .init(ref: "other-child", parent: "other-document", modal: false),
    ]

    func testWitnessedChildCanNarrowOriginalScope() throws {
        XCTAssertEqual(
            try NativeWindowBoundary.witnessedChild("child", of: "document", windows: windows, unknownParents: []),
            "child")
    }

    func testWitnessedChildCannotFallBackToDocumentOrAnotherWindow() {
        let closed = windows.filter { $0.ref != "child" }
        XCTAssertThrowsError(
            try NativeWindowBoundary.witnessedChild("child", of: "document", windows: closed, unknownParents: []))
        XCTAssertThrowsError(
            try NativeWindowBoundary.witnessedChild("child", of: "document", windows: windows, unknownParents: ["panel"]))
        XCTAssertThrowsError(
            try NativeWindowBoundary.witnessedChild("other-child", of: "document", windows: windows, unknownParents: []))
    }

    @MainActor func testNewWitnessCannotRetargetAnOldElementAndMissingEvidenceKeepsTheChild() {
        let registry = ApplicationElements()
        let application = NSRunningApplication.current
        let element = AXUIElementCreateApplication(application.processIdentifier)
        let scope = "document"
        let key = ApplicationElements.Identity(
            pid: application.processIdentifier, launched: application.launchDate, element: element, scope: scope)
        let identity = ElementIdentity(facts: .init(values: [kAXRoleAttribute: kAXButtonRole]))
        let evidence = ApplicationElements.Evidence(identity: identity, provider: nil, context: [])

        func observe(_ witness: ApplicationElements.InputWindowWitness?) -> String {
            let target = ApplicationElements.Target(
                application: application, launched: application.launchDate, element: element,
                scope: scope, role: kAXButtonRole, identity: identity, inputWindowWitness: witness)
            return registry.observe(key, evidence: evidence, value: target)
        }
        let original = observe(.source)
        let attached = observe(.attached("child"))
        XCTAssertNotEqual(original, attached)
        XCTAssertNil(registry.target(original))
        XCTAssertEqual(observe(nil), attached)
        XCTAssertEqual(registry.target(attached)?.observedChildWindow, "child")
        let returned = observe(.source)
        XCTAssertNotEqual(attached, returned)
        XCTAssertNil(registry.target(attached))
        XCTAssertNil(registry.target(returned)?.observedChildWindow)
    }
}
