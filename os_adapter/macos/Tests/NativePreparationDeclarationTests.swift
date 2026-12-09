// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativePreparationDeclarationTests: XCTestCase {
    func testUnresolvedReceiverAloneDoesNotOfferActivation() {
        let unresolved = NativeReadiness([("receiver", "unknown")])
        let local = NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
        let foreground = NativeReadiness([("foreground", "unknown")])
        let unit = NativeInputUnit.keyboard(.key)

        let noPreparation = unit.declaration(id: "none", supported: true, readiness: unresolved)
        XCTAssertEqual(noPreparation["preparationOptions"] as? [String], [])
        XCTAssertEqual(noPreparation["readiness"] as? String, "unknown")
        XCTAssertEqual(noPreparation["supported"] as? String, "yes")
        let backgroundPreparation = unit.declaration(id: "local", supported: true, readiness: local)
        XCTAssertEqual(backgroundPreparation["preparationOptions"] as? [String], ["background"])
        let foregroundPreparation = unit.declaration(id: "foreground", supported: true, readiness: foreground)
        XCTAssertEqual(foregroundPreparation["preparationOptions"] as? [String], [])
    }

    func testObjectWriteEnvelopeNeverAuthorizesRealForeground() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "w",
            "surface": "scope", "node": "editor", "capture": NSNull()]).wire
        for kind in ["native_action", "pointer_sequence", "prepare_receiver", "key_sequence", "clipboard_paste"] {
            let request: [String: Any] = ["kind": kind, "primitiveId": "id", "target": target]
            XCTAssertNoThrow(try NativeUnitCommand(request.merging(["foreground": false]) { _, b in b }))
            XCTAssertThrowsError(try NativeUnitCommand(request.merging(["foreground": true]) { _, b in b }))
        }
    }

    func testRouteSpecificBlockerRemovesPreparation() {
        let readiness = NativeReadiness(
            [("receiver", "unknown")], preparationOptions: [.background]
        ).requiringEnabled(false)
        let wire = NativeInputUnit.keyboard(.key).declaration(id: "disabled", supported: true, readiness: readiness)
        XCTAssertEqual(wire["supported"] as? String, "yes")
        XCTAssertEqual(wire["preparationOptions"] as? [String], [])
        XCTAssertEqual(wire["pending"] as? [String], ["receiver", "enabled"])
    }

    func testReadyDirectedPointerOffersItsClickAsLocalEditorPreparation() {
        let unit = NativeInputUnit.pointerFocus(.editor)
        let focus = NativeReadiness().awaitingReceiver()
        let wire = unit.declaration(id: "focus-editor", supported: true, readiness: focus)
        XCTAssertEqual(wire["unit"] as? String, "prepare_receiver")
        XCTAssertEqual(wire["channel"] as? String, "pointer")
        XCTAssertEqual(wire["globalInput"] as? String, "no")
        XCTAssertEqual(wire["supported"] as? String, "yes")
        XCTAssertEqual(wire["pending"] as? [String], ["receiver"])
        XCTAssertEqual(wire["preparationOptions"] as? [String], ["background"])

        let unresolved = NativeReadiness([("geometry", "unknown")]).awaitingReceiver()
        XCTAssertFalse(unresolved.preparationAllowed)
        XCTAssertEqual(unresolved.pending, ["geometry", "receiver"])
    }

    @MainActor func testContextualReplacementPublishesItsOriginalEditorPreparation() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "scope", "node": "editor", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "new value"]], mode: "write")
        let scope = NativeInputQueryScope(binding: (target, [], "editor"),
            selection: NativeSelectionBasis(access: NativeApplicationAccess()), scope: "scope")
        let entry = NativeKeyboardTextEntry(role: kAXTextFieldRole, subrole: nil)
        for (negotiated, contextual, supported) in [(true, true, true), (true, false, true), (false, true, true), (true, true, false)] {
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                intentEvidence: negotiated, release: {}, cancelActive: {})
            let declarations = NativePrimitiveDeclarations(previous: [], op: op, query: scope, within: [],
                actuator: nil, receiver: nil, basis: [])
            declarations.declare(.keyboard(.replace, .keyboardSelectAll(entry, contextualValue: contextual)),
                supported: supported, enabled: true) { _ in
                NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
            }
            let offer = try XCTUnwrap(declarations.primitives.first)
            XCTAssertEqual(offer["textRoute"] as? String, negotiated && contextual && supported ? "contextualReplacement" : nil)
            XCTAssertEqual(offer["preparationOptions"] as? [String], supported ? ["background"] : [])
            XCTAssertEqual(offer["readiness"] as? String, "unknown")
        }
    }
}
