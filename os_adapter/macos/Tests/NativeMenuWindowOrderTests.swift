// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeMenuWindowOrderTests: XCTestCase {
    func testContextMenuCleanupRequiresConfirmedPopupForAnyProvider() {
        let trigger = NativeMenuWindowOrder.Trigger.confirmedContextMenu
        XCTAssertTrue(trigger.requiresExactOrder)
        XCTAssertFalse(trigger.acceptsObservation(false, dispatch: "dispatched"))
        XCTAssertFalse(trigger.acceptsObservation(true, dispatch: "unknown"))
        XCTAssertTrue(trigger.acceptsObservation(true, dispatch: "dispatched"))
    }

    func testCapturedContextOrderRequiresAnExactStandardDocumentForTheImageWindow() {
        let app = NSRunningApplication.current
        let window = AXUIElementCreateApplication(app.processIdentifier)
        let mapping = WindowGeometry.WindowMapping(
            id: 6819, pid: app.processIdentifier, frame: CGRect(x: 20, y: 25, width: 100, height: 80),
            title: nil, width: 100, height: 80)
        func qualified(_ element: AXUIElement?, subrole: String?, owner: pid_t?, id: CGWindowID?) -> CGWindowID? {
            let pointer = NativePointerUnit(application: app, window: mapping, nativeWindow: element)
            return NativeMenuWindowOrder.capturedContextDocument(
                pointer, subrole: { _ in subrole }, nativeID: { _ in id }, ownerPID: { _ in owner })?.id
        }
        let pid = app.processIdentifier
        XCTAssertEqual(qualified(window, subrole: kAXStandardWindowSubrole, owner: pid, id: 6819), 6819)
        XCTAssertNil(qualified(nil, subrole: kAXStandardWindowSubrole, owner: pid, id: 6819))
        XCTAssertNil(qualified(window, subrole: kAXStandardWindowSubrole, owner: pid + 1, id: 6819))
        XCTAssertNil(qualified(window, subrole: kAXDialogSubrole, owner: pid, id: 6819))
        XCTAssertNil(qualified(window, subrole: kAXStandardWindowSubrole, owner: pid, id: 6820))
    }

    func testOrdinaryMenuOpenReportsOneTimedOutActionWhenExactPopupIsObserved() throws {
        let window = AXUIElementCreateApplication(71), menu = AXUIElementCreateApplication(72)
        let process = NativeProcessIdentity(pid: 71, parent: 1, seconds: 1, microseconds: 0, executable: "/owner")
        let proof = NativePresentedMenu.Proof(process: process, document: window, menu: menu, popup: 6819)
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var calls = 0
        try NativeObjectActionPipeline.dispatchMenuOpen(receipt: receipt, observe: { proof }) {
            calls += 1
            receipt.dispatch = "unknown"
            throw DriverError(
                "native action returned AX error -25204; effect unknown, not retried",
                code: .executionUnknown, effect: .possible, nativeMenuOpenStatus: .cannotComplete)
        }
        XCTAssertEqual(calls, 1)
        XCTAssertEqual(receipt.dispatch, "dispatched")
        XCTAssertEqual(receipt.confirmation, "confirmed")
    }

    func testMenuOpenWithoutTypedReturnOrNewPopupPreservesUncertainty() {
        for (dispatch, status, expectedObservations) in [
            ("unknown", nil as AXError?, 0),
            ("unknown", .failure, 0),
            ("unknown", .cannotComplete, 1),
            ("notDispatched", .cannotComplete, 0),
        ] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var calls = 0, observations = 0
            receipt.dispatch = dispatch
            XCTAssertThrowsError(try NativeObjectActionPipeline.dispatchMenuOpen(receipt: receipt, observe: {
                observations += 1
                return nil
            }) {
                calls += 1
                throw DriverError("uncertain", code: .executionUnknown, effect: .possible, nativeMenuOpenStatus: status)
            }) { error in
                XCTAssertEqual((error as? DriverError)?.effect, .possible)
            }
            XCTAssertEqual(calls, 1)
            XCTAssertEqual(observations, expectedObservations)
            XCTAssertEqual(receipt.dispatch, dispatch)
        }
    }

    func testOpenerContainerPathRequiresFreshForwardEdgesAndExactDocument() {
        let opener = AXUIElementCreateApplication(71), outline = AXUIElementCreateApplication(72)
        let document = AXUIElementCreateApplication(73), sibling = AXUIElementCreateApplication(74)
        var query = NativeMenuSurfaces.Query()
        query.configure = { _ in }
        query.role = { _ in kAXOutlineRole }
        query.parent = { $0 == opener ? outline : ($0 == outline ? document : nil) }
        query.children = { $0 == outline ? [opener] : ($0 == document ? [outline] : nil) }
        XCTAssertEqual(NativeMenuOpenObservation.openerContainers(opener, document: document, query: query), [opener, outline])
        XCTAssertNil(NativeMenuOpenObservation.openerContainers(opener, document: sibling, query: query))
        query.children = { $0 == outline ? [sibling] : [$0] }
        XCTAssertNil(NativeMenuOpenObservation.openerContainers(opener, document: document, query: query))
        query.parent = { $0 == opener ? outline : opener }
        XCTAssertNil(NativeMenuOpenObservation.openerContainers(opener, document: document, query: query))
    }

    func testContextMenuActionRequiresTheExactStandardDocument() {
        let field = AXUIElementCreateApplication(71), window = AXUIElementCreateApplication(72)
        let sibling = AXUIElementCreateApplication(73)
        func qualified(parent: AXUIElement?, subrole: String, id: CGWindowID?) -> NativeMenuWindowOrder.Document? {
            NativeMenuWindowOrder.contextualDocument(field, in: window, subrole: { _ in subrole },
                parentWindow: { _ in parent }, nativeID: { _ in id })
        }
        XCTAssertEqual(qualified(parent: window, subrole: kAXStandardWindowSubrole, id: 6819)?.id, 6819)
        XCTAssertNil(qualified(parent: sibling, subrole: kAXStandardWindowSubrole, id: 6819))
        XCTAssertNil(qualified(parent: window, subrole: kAXDialogSubrole, id: 6819))
        XCTAssertNil(qualified(parent: window, subrole: kAXStandardWindowSubrole, id: nil))
    }

    func testContextMenuOrderRequiresTheMatchingLivePopupAndOriginalDocument() {
        typealias Window = NativeMenuWindowOrder.Window
        let owner = NativeProcessIdentity(pid: 90, parent: 1, seconds: 1, microseconds: 0, executable: "/owner")
        let frame = CGRect(x: 20, y: 25, width: 760, height: 430)
        let user = Window(id: 106, pid: 70, frame: frame), opener = Window(id: 6819, pid: owner.pid, frame: frame)
        let window = AXUIElementCreateApplication(71), sibling = AXUIElementCreateApplication(72)
        let menu = AXUIElementCreateApplication(73)
        let document = NativeMenuWindowOrder.Document(id: opener.id, element: window)
        func row(_ id: CGWindowID, _ pid: pid_t, layer: Int = 0) -> [String: Any] {
            [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid, kCGWindowLayer as String: layer,
             kCGWindowBounds as String: frame.dictionaryRepresentation]
        }
        let crossing = [row(opener.id, opener.pid), row(user.id, user.pid)]
        let popupLayer = Int(CGWindowLevelForKey(.popUpMenuWindow))
        let popup = row(29380, owner.pid, layer: popupLayer)
        func checked(_ presenter: AXUIElement, _ rows: [[String: Any]], pid: pid_t = 90) -> [Window]? {
            let process = NativeProcessIdentity(pid: pid, parent: 1, seconds: 1, microseconds: 0, executable: "/owner")
            let proof = NativePresentedMenu.Proof(process: process, document: presenter, menu: menu, popup: 29380)
            return NativeMenuWindowOrder.restorationOrder(for: proof, owner: owner, document: document,
                original: [user, opener], rows: rows, nativeID: { _ in opener.id })?.expected
        }
        XCTAssertEqual(checked(window, [popup] + crossing), [user, opener])
        XCTAssertNil(checked(sibling, [popup] + crossing))
        XCTAssertNil(checked(window, crossing))
        XCTAssertNil(checked(window, [row(29381, owner.pid, layer: popupLayer)] + crossing))
        XCTAssertNil(checked(window, [popup] + crossing.reversed()))
        XCTAssertNil(checked(window, [popup] + crossing, pid: 91))
    }

    func testPossibleNativeActionChecksMenuCleanupWithoutReplayingOrChangingReceipt() async {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        let nativeError = DriverError("native AXPress effect unknown", code: .executionUnknown, effect: .possible)
        var calls: [String] = []
        do {
            try await NativeMenuWindowOrder.dispatch(receipt: receipt, checkPossibleAction: true, cleanup: {
                XCTAssertEqual(receipt.dispatch, "unknown")
                calls.append("check menu cleanup")
            }) {
                calls.append("AXPress")
                receipt.dispatch = "unknown"
                throw nativeError
            }
            XCTFail("expected the native action error")
        } catch {
            XCTAssertEqual((error as? DriverError)?.description, nativeError.description)
            XCTAssertEqual((error as? DriverError)?.effect, .possible)
        }
        XCTAssertEqual(calls, ["AXPress", "check menu cleanup"])
        XCTAssertEqual(receipt.dispatch, "unknown")
    }

    func testPossibleCleanupDoesNotRunBeforeDispatchOrForPointerFailure() async {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        for (dispatch, action, effect) in [
            ("notDispatched", true, FailureEffect.possible), ("unknown", false, .possible), ("unknown", true, .none),
        ] {
            receipt.dispatch = dispatch
            do {
                try await NativeMenuWindowOrder.dispatch(receipt: receipt, checkPossibleAction: action, cleanup: {
                    XCTFail("unexpected menu cleanup for \(dispatch), \(action), \(effect)")
                }) {
                    throw DriverError("input failed", code: .executionUnknown, effect: effect)
                }
                XCTFail("expected the input error")
            } catch {
                XCTAssertEqual((error as? DriverError)?.effect, effect)
            }
        }
    }

    func testVisualOpenerOwnsOnlyTheMenuOfTheBoundCaptureWindow() {
        let owner = AXUIElementCreateApplication(170), sibling = AXUIElementCreateApplication(171)
        let visual = NativeMenuWindowOrder.Document(id: 37, element: nil)
        XCTAssertTrue(visual.owns(owner) { _ in 37 })
        XCTAssertFalse(visual.owns(sibling) { _ in 38 })
        XCTAssertFalse(visual.owns(owner) { _ in nil })
        let semantic = NativeMenuWindowOrder.Document(id: 37, element: owner)
        XCTAssertTrue(semantic.owns(owner) { _ in 37 })
        XCTAssertFalse(semantic.owns(sibling) { _ in 37 })
    }

    func testTextPopupMayPromoteItsPresenterPastTheEditor() {
        let frame = CGRect(x: 10, y: 20, width: 550, height: 425)
        let user = NativeMenuWindowOrder.Window(id: 106, pid: 70, frame: frame)
        let editor = NativeMenuWindowOrder.Window(id: 25, pid: 90, frame: frame)
        let presenter = NativeMenuWindowOrder.Window(id: 24, pid: 90, frame: frame)
        let other = NativeMenuWindowOrder.Window(id: 33, pid: 120, frame: frame)
        let moved = NativeMenuWindowOrder.Window(id: 24, pid: 90, frame: frame.offsetBy(dx: 15, dy: 0))
        let original = [user, editor, presenter]
        func restoration(_ current: [NativeMenuWindowOrder.Window]) -> [NativeMenuWindowOrder.Window]? {
            NativeUserWindowOrder.expectedOrder(original: original, current: current, owner: presenter.pid, opener: presenter.id)
        }
        XCTAssertEqual(restoration([presenter, user, editor, other]), [user, presenter, editor])
        XCTAssertNil(restoration(original))
        XCTAssertNil(restoration([editor, user, presenter]))
        XCTAssertNil(restoration([other, presenter, user, editor]))
        XCTAssertNil(restoration([presenter, other, user, editor]))
        XCTAssertNil(restoration([moved, user, editor]))
        XCTAssertNil(restoration([presenter, user]))
    }

    func testRestoringTheUserWindowDoesNotReorderAnInterveningProcess() {
        typealias Window = NativeMenuWindowOrder.Window
        let frame = CGRect(x: 30, y: 35, width: 500, height: 400)
        let user = Window(id: 106, pid: 70, frame: frame)
        let presenter = Window(id: 32, pid: 90, frame: frame)
        let editor = Window(id: 31, pid: 90, frame: frame)
        let intervening = Window(id: 44, pid: 99, frame: frame)
        let spare = Window(id: 55, pid: 102, frame: frame)
        let initial = [user, editor, intervening, presenter, spare]
        for opener: CGWindowID? in [nil, presenter.id] {
            func result(_ current: [Window]) -> [Window]? {
                NativeUserWindowOrder.expectedOrder(original: initial, current: current, owner: presenter.pid, opener: opener)
            }
            XCTAssertEqual(result([presenter, user, editor, intervening]), [user, presenter, editor, intervening])
            XCTAssertNil(result([presenter, intervening, user, editor]))
            XCTAssertNil(result([intervening, user, editor, presenter]))
            XCTAssertNil(result([presenter, user, intervening, editor]))
        }
    }

    func testRaiseOnlyReversesAnOverlappingSwapOfTheOriginalTwoWindows() {
        typealias Window = NativeMenuWindowOrder.Window
        let frame = CGRect(x: 20, y: 25, width: 760, height: 430)
        let user = Window(id: 106, pid: 70, frame: frame)
        let document = Window(id: 6819, pid: 301, frame: frame)
        let other = Window(id: 501, pid: 70, frame: frame)
        let moved = Window(id: document.id, pid: document.pid, frame: frame.offsetBy(dx: 2, dy: 2))
        let sameProcess = Window(id: document.id, pid: user.pid, frame: frame)
        let separate = Window(id: document.id, pid: document.pid, frame: frame.offsetBy(dx: 850, dy: 0))
        let original = [user, document]
        func restoration(_ before: [Window], _ after: [Window]) -> [Window]? {
            NativeUserWindowOrder.expectedOrder(original: before, current: after, owner: document.pid, opener: document.id)
        }
        XCTAssertEqual(restoration(original, [document, user]), original)
        for current in [original, [document, other], [other, user], [moved, user], [document], []] {
            XCTAssertNil(restoration(original, current))
        }
        XCTAssertNil(restoration([user, sameProcess], [sameProcess, user]))
        XCTAssertNil(restoration([user, separate], [separate, user]))
        let companion = Window(id: 506, pid: document.pid, frame: frame.insetBy(dx: 200, dy: 150))
        let group = [user, companion, document]
        XCTAssertEqual(restoration(group, [companion, document, user, other]), group)
        XCTAssertNil(restoration(group, [document, companion, user]))
        XCTAssertNil(restoration(group, [companion, document, other, user]))
        XCTAssertNil(restoration(group, [companion, user, document]))
    }

    func testAddressedContextRestoresOnlyTheExactOriginalOrdinaryStack() {
        typealias Window = NativeMenuWindowOrder.Window
        let frame = CGRect(x: 20, y: 25, width: 760, height: 430)
        let user = Window(id: 19350, pid: 828, frame: frame)
        let document = Window(id: 24251, pid: 431, frame: frame)
        let auxiliary = Window(id: 24253, pid: 431, frame: CGRect(x: 36, y: 41, width: 66, height: 20))
        let other = Window(id: 400, pid: 55, frame: frame)
        let original = [user, auxiliary, document, other]
        func restoration(_ before: [Window], _ current: [Window]) -> [Window]? {
            NativeUserWindowOrder.expectedOrder(
                original: before, current: current, owner: document.pid, opener: document.id, exactOriginal: true)
        }
        XCTAssertEqual(restoration(original, [auxiliary, document, user, other]), original)
        XCTAssertNil(restoration(original, [auxiliary, document, user]))
        XCTAssertNil(restoration([user, other, auxiliary, document], [auxiliary, document, user, other]))
        XCTAssertNil(restoration(original, [other, auxiliary, document, user]))
    }

    func testAddressedContextRequiresThePresentedMenuForwardPathThroughItsOutline() throws {
        let host = AXUIElementCreateApplication(101), outline = AXUIElementCreateApplication(102)
        let menu = AXUIElementCreateApplication(103), item = AXUIElementCreateApplication(104)
        let other = AXUIElementCreateApplication(105)
        let process = NativeProcessIdentity(pid: 431, parent: 1, seconds: 1, microseconds: 0, executable: "fixture")
        let frame = CGRect(x: 1477, y: 721, width: 230, height: 557)
        let row: [String: Any] = [
            kCGWindowNumber as String: CGWindowID(24262), kCGWindowOwnerPID as String: process.pid,
            kCGWindowLayer as String: Int(CGWindowLevelForKey(.popUpMenuWindow)),
            kCGWindowBounds as String: frame.dictionaryRepresentation,
        ]
        var attached = true
        var owner = host
        func probe(_ expected: AXUIElement?) -> NativePresentedMenu.Proof? {
            var query = NativeMenuSurfaces.Query()
            query.application = { _ in other }
            query.configure = { _ in }
            query.hit = { _, _ in item }
            query.frame = { _, _ in frame }
            query.role = {
                if CFEqual($0, item) { return kAXMenuItemRole }
                if CFEqual($0, menu) { return kAXMenuRole }
                if CFEqual($0, outline) { return kAXOutlineRole }
                return kAXWindowRole
            }
            query.parent = {
                if CFEqual($0, item) { return menu }
                if CFEqual($0, menu) { return outline }
                return CFEqual($0, outline) ? owner : nil
            }
            query.children = { CFEqual($0, outline) ? (attached ? [menu] : []) : [outline] }
            return NativePresentedMenu.current(
                pid: process.pid, localDocument: expected, rows: { [row] }, query: query, process: { _ in process })
        }
        XCTAssertNil(probe(nil), "The older direct-owner mechanism still requires AXWindow as the menu parent")
        let proof = try XCTUnwrap(probe(host))
        XCTAssertEqual(proof.popup, 24262)
        XCTAssertTrue(CFEqual(proof.document, host))
        XCTAssertTrue(CFEqual(proof.menu, menu))
        attached = false
        XCTAssertNil(probe(host))
        attached = true
        owner = other
        XCTAssertNil(probe(host))
    }
}
