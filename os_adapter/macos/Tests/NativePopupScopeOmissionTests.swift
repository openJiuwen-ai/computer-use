// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePopupScopeOmissionTests: XCTestCase {
    func testPartialDiscoveryDoesNotReportRetainedPopupClosed() throws {
        try checkPopupScope(incomplete: true, expected: .observationIncomplete)
    }

    func testCompleteDiscoveryCanRejectTheMissingPopup() throws {
        try checkPopupScope(incomplete: false, expected: .staleTarget)
    }

    func testMissingWorkingRootStillReportsStale() throws {
        try checkPopupScope(incomplete: true, rootMissing: true, expected: .staleTarget)
    }

    func testEndedPhysicalPopupStillReportsStale() throws {
        try checkPopupScope(incomplete: true, physicalEnded: true, expected: .staleTarget)
    }

    func testDiscoveredPopupRemainsUsableWithPartialDescendantCoverage() throws {
        try checkPopupScope(incomplete: true, popupPresent: true, expected: nil)
    }

    private func checkPopupScope(
        incomplete: Bool, rootMissing: Bool = false, physicalEnded: Bool = false,
        popupPresent: Bool = false, expected: FailureCode?
    ) throws {
        let owner = NSRunningApplication.current
        // AX tokens stand in for distinct provider objects. The test replaces
        // only the native query adapters that derive their current catalogue.
        let app = AXUIElementCreateApplication(701)
        let document = AXUIElementCreateApplication(702)
        let popup = AXUIElementCreateApplication(703)
        var declared = [document,popup]
        var childDiscoveryUnavailable = false
        var query = NativeWindowQueryAPI(attribute: { node, key in
            switch key {
            case kAXRoleAttribute:
                return (CFEqual(node, document) || CFEqual(node, popup) ? kAXWindowRole : kAXApplicationRole) as CFString
            case kAXSubroleAttribute:
                return (CFEqual(node, document) ? kAXStandardWindowSubrole : "AXFloatingWindow") as CFString
            case kAXParentAttribute where CFEqual(node, popup):
                return document
            default:
                return nil
            }
        })
        query.trusted = { true }
        query.application = { _ in app }
        query.read = { node, key in
            key == kAXWindowsAttribute && CFEqual(node, app) ? .value(declared as CFArray) : .unsupported
        }
        query.element = { node, key in
            key == kAXParentAttribute && CFEqual(node, popup) ? document : nil
        }
        query.pid = { _ in (.success, owner.processIdentifier) }
        query.inputWindow = { _, _, _ in nil }
        query.presentedWindow = { element, _, _ in element }
        query.hint = { _, _ in nil }
        query.nativeID = { _ in nil }
        query.relations.count = { node, key in
            if key == kAXChildrenAttribute && CFEqual(node, document) && childDiscoveryUnavailable {
                return (.cannotComplete,0)
            }
            return (.attributeUnsupported,0)
        }
        query.relations.single = { node, key in
            if key == kAXChildrenAttribute && CFEqual(node, document) && childDiscoveryUnavailable {
                return (.cannotComplete,nil)
            }
            return (.attributeUnsupported,nil)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let state = NativeDesktopState(applications: access, appSelections: AppSelections(validateOwner: { _ in }))
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 0, seconds: 1,
                                            microseconds: 0, executable: "/owned-fixture")
        let directory = NativeDirectory(state: state, session: "popup", windowServices: .init(
            process: { _ in process }, presence: { _ in .absent }))
        let captures = NativeCapture(directory: directory, sharing: state.sharing)
        let resolver = NativeScopeResolver(
            session: "popup", applications: access, appSelections: state.appSelections, sharing: state.sharing,
            desktop: { state.desktop }, directory: directory, captures: captures, pointer: state.pointer)
        let first = try access.windows(owner)
        let host = try XCTUnwrap(first.first { CFEqual($0.element, document) })
        let retained = try XCTUnwrap(first.first { CFEqual($0.element, popup) })
        let instance = state.appSelections.get(owner: owner, root: host.ref)
        directory.remember(.init(owner: owner, window: host.ref, scope: "document",
                                           parent: nil, element: document, native: nil))
        let physical = NativeWindows.Window(application: owner, process: process, mapping: .init(
            id: 77, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0), onScreen: true)
        directory.remember(.init(owner: owner, window: retained.ref, scope: "original-menu-popup",
                                 parent: host.ref, element: popup, native: physicalEnded ? physical : nil))
        let binding: [String: Any] = ["session":"popup", "instance":instance.id, "rootWindow":host.ref,
                                     "surface":"original-menu-popup", "node":NSNull(), "capture":NSNull()]
        declared = rootMissing ? [] : (popupPresent ? [document, popup] : [document])
        childDiscoveryUnavailable = incomplete
        var coverage = [String]()
        let later = try access.windows(owner,contentRoot:document,purpose:.inputValidation,
                                       reportIssue:{ coverage.append($0.detail) })
        XCTAssertEqual(later.map(\.ref),rootMissing ? [] : (popupPresent ? [host.ref, retained.ref] : [host.ref]))
        XCTAssertEqual(coverage.isEmpty,!incomplete || rootMissing)

        guard let expected else {
            let scope = try resolver.inputScope(binding)
            XCTAssertEqual(scope.window.map { CFEqual($0, popup) }, true)
            return
        }
        XCTAssertThrowsError(try resolver.inputScope(binding)) { error in
            XCTAssertEqual((error as? DriverError)?.code,expected,String(describing:error))
            if expected == .staleTarget {
                XCTAssertEqual(String(describing:error), "the original working window or surface closed")
            }
        }
    }
}
