// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeOpenChoiceTests: XCTestCase {
    func testAComboDisclosureBelongsToItsControlEvenWithAnotherKeyDocument() {
        func disclosure(parent: String = kAXComboBoxRole, expanded: Bool? = false,
                        children: [Int]? = [6], liveParent: Int? = 5) -> Bool {
            NativeComboListChoice.isDisclosure(
                6, parent: 5, same: ==, role: { $0 == 5 ? parent : $0 == 7 ? kAXScrollAreaRole : kAXButtonRole },
                expanded: { _ in expanded }, owner: { _ in liveParent }, children: { _ in children })
        }
        XCTAssertTrue(disclosure())
        XCTAssertTrue(disclosure(expanded: true, children: [6, 7]))
        XCTAssertFalse(disclosure(parent: kAXGroupRole))
        XCTAssertFalse(disclosure(expanded: nil))
        XCTAssertFalse(disclosure(children: nil))
        XCTAssertFalse(disclosure(children: [8]))
        XCTAssertFalse(disclosure(children: [6, 8]))
        XCTAssertFalse(disclosure(liveParent: 9))
    }

    func testPopUpMenuWindowDoesNotTakeAButtonDownAddressedToTheDocument() {
        func separate(_ path: [Int], owner: String = kAXPopUpButtonRole,
                      window: CGWindowID? = 51) -> Bool {
            NativePopupClickPolicy.buttonMenu(
                path, role: { _ in owner }, popup: { $0 == 5 ? window : nil }).map { $0 != 33 } ?? false
        }
        XCTAssertTrue(separate([1, 2, 5]))
        XCTAssertFalse(separate([1, 2, 5], window: 33))
        XCTAssertFalse(separate([1, 2, 5], window: nil))
        XCTAssertFalse(separate([1, 2, 5], owner: kAXMenuBarItemRole))
        XCTAssertFalse(separate([1, 2, 6]))
        XCTAssertFalse(separate([]))
    }

    func testMenuItemKeepsTheOriginalPresentedButtonMenuForReadback() {
        let matches = NativePopupClickPolicy.buttonMenu(
            [1, 2, 5], role: { $0 == 2 ? kAXPopUpButtonRole : kAXMenuRole }, popup: { $0 == 5 ? 51 : nil })
        XCTAssertEqual(matches, 51)
        XCTAssertNil(NativePopupClickPolicy.buttonMenu(
            [1, 2, 5], role: { _ in kAXMenuBarItemRole }, popup: { _ in XCTFail("unrelated menu"); return 51 }))
        XCTAssertNil(NativePopupClickPolicy.buttonMenu(
            [1, 2, 5], role: { _ in kAXPopUpButtonRole }, popup: { _ -> Int? in nil }))
    }

    func testMenuSelectionEndsAtItsOwnDismissalAndDoesNotAssertBusinessSuccess() async throws {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        let evidence = NativeClickEvidence(target: [:])
        evidence.markCall("nativeAction")
        evidence.markReturned()
        var count = 0, time = 0.0
        try await CompleteNativeMenuPressPass.run(
            windowID: 51, pid: 87, receipt: receipt, evidence: evidence, deadline: 10,
            check: { XCTAssertEqual(receipt.dispatch, "dispatched") },
            query: {
                count += 1
                let other = [kCGWindowNumber as String: 52, kCGWindowOwnerPID as String: 87]
                let original = [kCGWindowNumber as String: 51, kCGWindowOwnerPID as String: 87]
                return count < 3 ? [original, other] : [other]
            }, now: { time }, pause: { time += $0 })
        XCTAssertEqual(count, 3)
        XCTAssertEqual(time, 0.1, accuracy: 0.001)
        XCTAssertNotEqual(receipt.confirmation, "confirmed")
        XCTAssertFalse(evidence.permitsReselection)
    }

    func testDisclosureIsLocalWhenPhysicalWindowResolutionIsDeferred() throws {
        let fixed = NativeFixedInputWindow(application: .current, window: AXUIElementCreateApplication(301))
        for disclosure in [false, true] {
            var facts = NativeElementControl.ActionFacts(
                role: kAXButtonRole, actions: [.init(name: kAXPressAction, description: nil)], enabled: true,
                applicationMenuContext: false, foreground: true)
            facts.observeDocument(nil, application: .current) { disclosure }
            var resolutions = 0
            let live = try facts.resolvingDocument({ resolutions += 1; return fixed },
                                                   subrole: { _ in kAXStandardWindowSubrole })
            XCTAssertEqual(resolutions, disclosure ? 0 : 1)
            XCTAssertEqual(live.document == nil, disclosure)
        }
    }
}
