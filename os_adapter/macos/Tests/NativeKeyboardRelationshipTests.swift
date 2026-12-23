// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeKeyboardRelationshipTests: XCTestCase {
    func testInactiveDocumentNavigationResamplesAfterLocalActivityBeforeTheFirstKey() async throws {
        let document = AXUIElementCreateApplication(1061)
        let updated = AXUIElementCreateApplication(1062)
        for key in ["alt+Down", "alt+Up"] {
            var samples = 0
            var notices: [CGWindowID] = []
            let current = try await NativeKeyboardUnit.documentNavigationState(
                key: key, windowScope: true, sample: {
                    samples += 1
                    let receiver = notices.isEmpty ? document : updated
                    return .init(windowRoute: "yes", focus: receiver, ancestors: [], foreground: false,
                        rawFocus: receiver, rawLocalFocus: true, localReceiverWindowID: 14,
                        localApplicationActive: !notices.isEmpty)
                }, subrole: { _ in "AXSharedDocumentContainer" }, prepare: {
                    notices.append($0)
                    return true
                })
            XCTAssertEqual(notices, [14])
            XCTAssertEqual(samples, 2)
            XCTAssertEqual(current.focus, updated)
        }
    }

    func testDocumentNavigationDoesNotOverrideTextOrOtherKeyReceivers() async throws {
        let receiver = AXUIElementCreateApplication(1063)
        for (key, window, active, owner, role) in [
            ("alt+Down", true, false, 14, "AXTextArea"),
            ("alt+Up", true, false, 14, "AXSearchField"),
            ("Down", true, false, 14, "AXSharedDocumentContainer"),
            ("Page_Down", true, false, 14, "AXSharedDocumentContainer"),
            ("alt+Down", false, false, 14, "AXSharedDocumentContainer"),
            ("alt+Down", true, true, 14, "AXSharedDocumentContainer"),
            ("alt+Down", true, false, 0, "AXSharedDocumentContainer")
        ] {
            var samples = 0
            let current = try await NativeKeyboardUnit.documentNavigationState(
                key: key, windowScope: window, sample: {
                    samples += 1
                    return .init(windowRoute: "yes", focus: receiver, ancestors: [], foreground: false,
                        rawFocus: receiver, rawLocalFocus: true, localReceiverWindowID: owner == 0 ? nil : CGWindowID(owner),
                        localApplicationActive: active)
                }, subrole: { _ in role }, prepare: { _ in
                    XCTFail("unrelated receiver must not request a document notification")
                    return false
                })
            XCTAssertEqual(samples, 1)
            XCTAssertEqual(current.focus, receiver)
        }
    }

    func testCountedDocumentPageIsNeitherFilteredNorTruncatedBeforeUniqueFocusSearch() {
        let window = AXUIElementCreateApplication(1101), document = AXUIElementCreateApplication(1102)
        let raw = [NSNull(), document] as CFArray
        var visited = 0
        let match = NativeChromiumDocumentFocus.findDocument(
            in: window, withinBudget: { true }, classify: { node in
                visited += 1
                return CFEqual(node, document) ? .document(ownsContentFocus: true) : .container
            }, children: { node, _ in
                CFEqual(node, window) ? AXAccess.completeElements(raw, count: 2) : []
            })
        XCTAssertNil(match)
        XCTAssertEqual(visited, 0)
        XCTAssertNil(AXAccess.completeElements(raw, count: 1))
        XCTAssertNil(AXAccess.completeElements([document] as CFArray, count: 2))
        XCTAssertNil(AXAccess.completeElements([document, window] as CFArray, count: 1))
        XCTAssertEqual(AXAccess.completeElements([document] as CFArray, count: 1), [document])
    }

    func testWindowPeerAndRestorationNeedOnlyTypedEdgesForTheObservedWindowIDs() throws {
        let peer = AXUIElementCreateApplication(1104)
        let raw = [NSNumber(value: 7), peer, NSNull()] as CFArray
        let members = try XCTUnwrap(AXAccess.forwardMembers(raw))
        XCTAssertEqual(members, [peer])
        var probes = 0
        let facts = members.compactMap { node -> NativeForegroundResult.Window? in
            probes += 1
            guard CFGetTypeID(node) == AXUIElementGetTypeID() else { return nil }
            return .init(id: 17, role: kAXWindowRole, subrole: kAXStandardWindowSubrole, modal: false)
        }
        XCTAssertEqual(probes, 1)
        XCTAssertEqual(NativeForegroundResult.decide(before: [1], after: [1, 17], windows: facts,
                                                      knownTransient: false), .persistentResult)
        XCTAssertEqual(NativeForegroundResult.decide(before: [1], after: [1, 17, 18], windows: facts,
                                                      knownTransient: false), .unknownResult)
    }

    func testCompleteRelationsKeepOrderAndNeverTurnMalformedSlotsIntoElements() {
        let first = AXUIElementCreateApplication(1101), second = AXUIElementCreateApplication(1102)
        XCTAssertNil(AXAccess.completeElements(nil))
        XCTAssertNil(AXAccess.completeElements(first))
        XCTAssertEqual(AXAccess.completeElements([] as CFArray), [])
        XCTAssertEqual(AXAccess.completeElements([first, second, first] as CFArray), [first, second, first])
        for invalid in [NSNull(), NSNumber(value: 7), "bad" as NSString] as [AnyObject] {
            let raw = [first, invalid, second] as CFArray
            XCTAssertNil(AXAccess.completeElements(raw))
            var probes = 0
            let match = NativeChromiumPasteFocus.uniqueFocusedField(
                pageSize: 64, withinBudget: { true }, page: { _, _ in AXAccess.completeElements(raw) },
                focused: { _ in probes += 1; return probes == 1 })
            XCTAssertNil(match)
            XCTAssertEqual(probes, 0)
        }
    }

    func testEditorEvidenceRetainsValidLinksWithoutInspectingInvalidSiblings() throws {
        let window = AXUIElementCreateApplication(1101), area = AXUIElementCreateApplication(1102)
        let editor = AXUIElementCreateApplication(1103), sibling = AXUIElementCreateApplication(1104)
        XCTAssertNil(AXAccess.forwardMembers(nil))
        XCTAssertNil(AXAccess.forwardMembers([NSNull()] as CFArray))
        XCTAssertEqual(AXAccess.forwardMembers([] as CFArray), [])
        let large = Array(repeating: sibling as AnyObject, count: 2049) + [NSNull(), editor]
        let members = try XCTUnwrap(AXAccess.forwardMembers(large as CFArray))
        XCTAssertTrue(members.allSatisfy { CFGetTypeID($0) == AXUIElementGetTypeID() })
        XCTAssertEqual(members.count, 2050)
        XCTAssertEqual(members.last, editor)
        let result = try NativeContainment.check(
            leaf: editor, within: [window, area], same: { CFEqual($0, $1) }, parent: { _ in nil },
            children: { parent in
                if CFEqual(parent, window) {
                    return AXAccess.typedElements([NSNumber(value: 9), area] as CFArray)
                }
                XCTAssertEqual(parent, area)
                return (members, false)
            }, check: {})
        XCTAssertEqual(result, .confirmed)
    }

    func testPathDistinguishesMissingEvidenceFromACompleteConflictingPage() throws {
        let window = AXUIElementCreateApplication(1201), group = AXUIElementCreateApplication(1202)
        let target = AXUIElementCreateApplication(1203), sibling = AXUIElementCreateApplication(1204)
        func check(_ values: [AnyObject], count: Int? = nil, nested: Bool = false,
                   within: [AXUIElement]? = nil) throws -> NativeContainment.Evidence {
            try NativeContainment.check(
                leaf: target, within: within ?? [window], same: { CFEqual($0, $1) }, parent: { _ in nil },
                children: { node in
                    guard CFGetTypeID(node) == AXUIElementGetTypeID() else {
                        XCTFail("Do not issue AX queries on invalid siblings")
                        return ([], true)
                    }
                    if CFEqual(node, window) {
                        return NativeScopeResolver.pathChildren(values as CFArray, count: count ?? values.count)
                    }
                    return (nested && CFEqual(node, group) ? [target] : [], true)
                }, check: {})
        }
        XCTAssertEqual(try check([NSNull(), target]), .confirmed)
        XCTAssertEqual(try check([group, NSNull()], nested: true), .confirmed)
        XCTAssertEqual(try check([sibling, NSNull()]), .unavailable)
        XCTAssertEqual(try check([sibling]), .changed)
        XCTAssertEqual(try check([target], count: 2), .unavailable)
        XCTAssertEqual(try check([group, NSNull()], within: [window, group]), .changed,
                       "an incomplete earlier page cannot hide the next complete conflicting link")
    }
}
