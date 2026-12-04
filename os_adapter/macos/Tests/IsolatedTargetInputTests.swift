// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class IsolatedTargetInputTests: XCTestCase {
    func testForegroundOnlyElementOperationsNeedAnExplicitGlobalIntentAndAnOriginalObject() throws {
        for kind in ["replace", "action", "focus", "openMenu"] {
            var request: [String: Any] = ["kind": kind, "parameters": [:], "globalInput": true]
            XCTAssertThrowsError(try NativeIntent(request, mode: "write"))
            request["parameters"] = ["isolatedTarget": ["scope": "element"]]
            XCTAssertTrue(try NativeIntent(request, mode: "write").globalInput)
            request["globalInput"] = false
            XCTAssertThrowsError(try NativeIntent(request, mode: "write"))
        }
    }

    @MainActor func testEmptyObjectInputStillBelongsToItsOriginalDesktopAndSession() async throws {
        let intent = try NativeIntent(["kind": "paste", "parameters": ["text": ""], "globalInput": true], mode: "write")
        let global = ["session": "current", "global": true] as [String: Any]
        let operation = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: global,
                                        release: {}, cancelActive: {})
        defer { _ = operation.finish() }
        for (route, session, expected): (NativeDesktopEventEndpoint.Route, String, FailureCode?) in [
            (.shared, "current", .invalidRequest), (.isolated {}, "expired", .staleTarget), (.isolated {}, "current", nil)
        ] {
            let ref: [String: Any] = ["session": session, "instance": "app", "rootWindow": "window",
                                      "surface": "scope", "node": "field", "capture": NSNull()]
            let receipt = NativeExecutionReceipt(target: global, onEffect: { XCTFail("empty input recorded an effect") })
            let endpoint = NativeDesktopEventEndpoint(route, submit: { _, _ in XCTFail("empty input submitted a packet") })
            let gesture = NativeGlobalGesture(operation: operation, receipt: receipt, endpoint: endpoint)
            var failure: FailureCode?
            do {
                try await IsolatedTargetInput.run(
                    ["scope": "element", "target": ref], kind: "paste", parameters: ["text": ""], gesture: gesture,
                    resolve: { _ in throw DriverError("resolved a receiver for empty text") })
            } catch let error as DriverError { failure = error.code }
            XCTAssertEqual(failure, expected)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertEqual(receipt.confirmation == "confirmed", expected == nil)
        }
    }

    @MainActor func testOnlyNamedActionsWithAKnownPrimaryClickGestureCanSendAPointerEvent() {
        XCTAssertTrue(IsolatedClickAction.primaryClick(for: kAXPressAction, role: kAXButtonRole))
        XCTAssertTrue(IsolatedClickAction.primaryClick(for: kAXShowMenuAction, role: kAXPopUpButtonRole))
        XCTAssertFalse(IsolatedClickAction.primaryClick(for: kAXShowMenuAction, role: kAXTextFieldRole))
        XCTAssertFalse(IsolatedClickAction.primaryClick(for: kAXIncrementAction, role: kAXIncrementorRole))
    }

    func testOpenMenuKeepsAnAlreadyExpandedOriginalOpener() throws {
        let action = try IsolatedClickAction.resolve(requestedName: nil) { _ in XCTFail(); return nil }
        XCTAssertTrue(try action.alreadySatisfied(role: kAXMenuButtonRole, resolveName: { _ in nil }, menuPresented: { true }))
        XCTAssertFalse(try action.alreadySatisfied(role: kAXMenuButtonRole, resolveName: { _ in nil }, menuPresented: { false }))
    }

    func testNamedActionAliasKeepsItsOriginalDeclarationThroughPreparation() throws {
        let action = try IsolatedClickAction.resolve(requestedName: "按下") { $0 == "按下" ? kAXPressAction : nil }
        XCTAssertEqual(action.name, kAXPressAction)
        XCTAssertFalse(try action.alreadySatisfied(role: kAXButtonRole, resolveName: { _ in kAXPressAction },
                                                   menuPresented: { XCTFail(); return true }))
        XCTAssertThrowsError(try action.alreadySatisfied(role: kAXMenuButtonRole, resolveName: { _ in kAXShowMenuAction },
                                                         menuPresented: { true }))
    }
}
