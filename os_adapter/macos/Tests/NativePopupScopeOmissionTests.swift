// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePopupScopeOmissionTests: XCTestCase {
    func testClosedOrdinaryModalDoesNotBlockItsReplacement() throws {
        let result = try replacementBoundary()
        XCTAssertTrue(result.unresolvedModalHints.isEmpty)
        XCTAssertTrue(result.windows.contains { $0.modal == true })
    }

    func testOrdinaryModalRequiresExactInvalidationAndNativeDetachment() throws {
        XCTAssertEqual(try replacementBoundary(onScreen: [810, 811]).unresolvedModalHints, ["previous"])
        XCTAssertEqual(try replacementBoundary(onScreen: nil).unresolvedModalHints, ["previous"])
        XCTAssertEqual(try replacementBoundary(parent: 812).unresolvedModalHints, ["previous"])
        XCTAssertEqual(try replacementBoundary(invalid: false).unresolvedModalHints, ["previous"])
    }

    private func replacementBoundary(
        onScreen: Set<CGWindowID>? = [811], parent: CGWindowID = 0, invalid: Bool = true
    ) throws -> NativeApplicationReader.InputBoundary {
        let owner = NSRunningApplication.current
        let app = AXUIElementCreateApplication(801), document = AXUIElementCreateApplication(802)
        let previous = AXUIElementCreateApplication(803), current = AXUIElementCreateApplication(804)
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 0, seconds: 1,
                                            microseconds: 0, executable: "/owned-fixture")
        var query = NativeWindowQueryAPI(attribute: { element, key in
            if key == kAXRoleAttribute { return (CFEqual(element, app) ? kAXApplicationRole : kAXWindowRole) as CFString }
            if key == kAXSubroleAttribute { return kAXStandardWindowSubrole as CFString }
            if key == kAXFocusedWindowAttribute && CFEqual(element, app) { return current }
            return nil
        })
        query.trusted = { true }
        query.application = { _ in app }
        query.pid = { _ in (.success, owner.processIdentifier) }
        query.read = { element, key in
            if CFEqual(element, app), key == kAXWindowsAttribute { return .value([document, current] as CFArray) }
            if CFEqual(element, current), key == kAXModalAttribute { return .value(kCFBooleanTrue) }
            if CFEqual(element, previous) { return invalid ? .invalid : .unavailable(.cannotComplete) }
            return .unsupported
        }
        query.element = { element, key in
            guard key == kAXParentAttribute else { return nil }
            return CFEqual(element, current) ? document : app
        }
        query.nativeID = { element in CFEqual(element, current) ? 811 : nil }
        query.inputWindow = { _, _, _, _ in current }
        query.presentedWindow = { element, _, _, _ in element }
        query.relations.count = { _, _ in (.attributeUnsupported, 0) }
        query.relations.single = { _, _ in (.attributeUnsupported, nil) }
        let access = NativeApplicationAccess(windowQuery: query)
        let state = NativeDesktopState(applications: access, appSelections: AppSelections(validateOwner: { _ in }))
        let directory = NativeDirectory(state: state, session: "modal", windowServices: .init(
            process: { _ in process }, presence: { id in
                .present([kCGWindowNumber as String: id, kCGWindowOwnerPID as String: process.pid])
            }, onScreenWindows: { onScreen }, parents: { ids in
                Dictionary(uniqueKeysWithValues: ids.map { ($0, parent) })
            }))
        let mapping = WindowGeometry.WindowMapping(id: 810, pid: process.pid, frame: CGRect(x: 0, y: 0, width: 80, height: 80),
                                                   title: nil, width: 80, height: 80)
        directory.remember(.init(owner: owner, window: "previous", scope: "previous-scope", parent: nil,
                                 element: previous, native: .init(application: owner, process: process,
                                                                  mapping: mapping, onScreen: true),
                                 queryHint: .observedModal(isSheet: false)))
        let hints = try directory.retainedModalHints(owner: owner, native: [])
        return try access.inputBoundary(owner, nativeWindows: [], contentRoot: document, required: [current],
                                        modalHints: hints)
    }

    func testInputBoundaryReadsAnAcceptedWindowOnceAndCollectsANewSheetOnTheNextCall() throws {
        let owner = NSRunningApplication.current
        let app = AXUIElementCreateApplication(701), document = AXUIElementCreateApplication(702)
        let sheet = AXUIElementCreateApplication(703)
        var attached = false
        var documentRoleReads = 0
        var query = NativeWindowQueryAPI(attribute: { element, key in
            if key == kAXRoleAttribute, CFEqual(element, document) {
                documentRoleReads += 1
                return kAXWindowRole as CFString
            }
            if key == kAXRoleAttribute, CFEqual(element, sheet) { return kAXSheetRole as CFString }
            if CFEqual(element, app), key == kAXMainWindowAttribute || key == kAXFocusedWindowAttribute { return document }
            return nil
        })
        query.trusted = { true }
        query.application = { _ in app }
        query.read = { node, key in
            if CFEqual(node, app), key == kAXWindowsAttribute { return .value([document] as CFArray) }
            if CFEqual(node, document), key == "AXSheets", attached { return .value([sheet] as CFArray) }
            if CFEqual(node, sheet), key == kAXModalAttribute { return .value(kCFBooleanTrue) }
            return .unsupported
        }
        query.element = { node, key in CFEqual(node, document) && key == kAXParentAttribute ? app : nil }
        query.pid = { _ in (.success, owner.processIdentifier) }
        query.inputWindow = { _, _, _, _ in document }
        query.presentedWindow = { element, _, _, _ in element }
        query.nativeID = { _ in nil }
        query.relations.count = { _, _ in (.attributeUnsupported, 0) }
        query.relations.single = { _, _ in (.attributeUnsupported, nil) }
        let access = NativeApplicationAccess(windowQuery: query)
        let first = try access.inputBoundary(owner, nativeWindows: [], contentRoot: document, required: [document])
        XCTAssertEqual(first.windows.count, 1)
        XCTAssertEqual(documentRoleReads, 1)
        attached = true
        let next = try access.inputBoundary(owner, nativeWindows: [], contentRoot: document, required: [document])
        let newSheet = try XCTUnwrap(next.windows.first { CFEqual($0.element, sheet) })
        XCTAssertEqual(newSheet.modal, true)
        XCTAssertEqual(newSheet.parent, first.windows[0].ref)
        XCTAssertEqual(documentRoleReads, 2)
    }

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

    func testMissingAXRootUsesTheRetainedNativeWindowsLifetime() throws {
        let owner = NSRunningApplication.current
        let app = AXUIElementCreateApplication(701)
        var query = NativeWindowQueryAPI(attribute: { _, key in
            key == kAXRoleAttribute ? kAXApplicationRole as CFString : nil
        })
        query.trusted = { true }
        query.application = { _ in app }
        query.read = { _, key in key == kAXWindowsAttribute ? .unavailable(.cannotComplete) : .unsupported }
        query.element = { _, _ in nil }
        query.pid = { _ in (.success, owner.processIdentifier) }
        let access = NativeApplicationAccess(windowQuery: query)
        let state = NativeDesktopState(applications: access, appSelections: AppSelections(validateOwner: { _ in }))
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 0, seconds: 1,
                                            microseconds: 0, executable: "/owned-fixture")
        let mapping = WindowGeometry.WindowMapping(id: 810, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0)
        var presence = WindowServerInfo.Presence.present([
            kCGWindowNumber as String: mapping.id, kCGWindowOwnerPID as String: process.pid,
        ])
        let directory = NativeDirectory(state: state, session: "native-root", windowServices: .init(
            process: { _ in process }, presence: { _ in presence }))
        let captures = NativeCapture(directory: directory, sharing: state.sharing)
        let resolver = NativeScopeResolver(
            session: "native-root", applications: access, appSelections: state.appSelections, sharing: state.sharing,
            desktop: { state.desktop }, directory: directory, captures: captures, pointer: state.pointer)
        let instance = state.appSelections.get(owner: owner, root: "document")
        directory.remember(.init(owner: owner, window: "document", scope: "document", parent: nil, element: nil,
                                 native: .init(application: owner, process: process, mapping: mapping, onScreen: false)))
        let binding: [String: Any] = ["session":"native-root", "instance":instance.id, "rootWindow":"document",
                                      "surface":"document", "node":NSNull(), "capture":NSNull()]

        XCTAssertThrowsError(try resolver.inputScope(binding)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
        }
        presence = .unavailable
        XCTAssertThrowsError(try resolver.inputScope(binding)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .observationIncomplete)
        }
        presence = .absent
        XCTAssertThrowsError(try resolver.inputScope(binding)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
    }

    func testVisualRootReadsUseASeparateBudgetOnlyWithOnScreenNativeWindows() throws {
        let owner = NSRunningApplication.current
        let root = AXUIElementCreateApplication(owner.processIdentifier)
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 0, seconds: 1,
                                            microseconds: 0, executable: "/owned-fixture")
        let mapping = WindowGeometry.WindowMapping(id: 801, pid: process.pid,
            frame: CGRect(x: 0, y: 0, width: 120, height: 100), title: nil, width: 120, height: 100)
        let native = NativeWindows.Window(application: owner, process: process, mapping: mapping, onScreen: true)
        var timeouts = [Float]()
        var query = NativeWindowQueryAPI(attribute: { _, _ in nil })
        query.application = { _ in root }
        query.trusted = { true }
        query.read = { _, _ in .unavailable(.cannotComplete) }
        query.inputWindow = { _, _, _, _ in nil }
        query.element = { _, _ in nil }
        query.configureMessaging = { element, timeout in
            XCTAssertTrue(CFEqual(element, root))
            timeouts.append(timeout)
            return .success
        }
        let access = NativeApplicationAccess(windowQuery: query)

        var incomplete = false
        XCTAssertTrue(try access.windows(owner, nativeWindows: [native], profile: .visual, reportIssue: {
            incomplete = incomplete || $0.scope == .roots
        }).isEmpty)
        XCTAssertTrue(incomplete)
        let probeTimeouts = timeouts.filter { $0 != AXMessaging.timeoutSeconds }
        XCTAssertEqual(probeTimeouts.count, 3)
        XCTAssertTrue(probeTimeouts.allSatisfy { $0 > 0 && $0 <= 0.15 })
        XCTAssertEqual(probeTimeouts, probeTimeouts.sorted(by: >))
        XCTAssertEqual(timeouts.last, AXMessaging.timeoutSeconds)

        timeouts.removeAll()
        _ = try access.windows(owner, profile: .visual)
        _ = try access.windows(owner, nativeWindows: [native], profile: .accessibility)
        XCTAssertTrue(timeouts.isEmpty)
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
        query.inputWindow = { _, _, _, _ in nil }
        query.presentedWindow = { element, _, _, _ in element }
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
