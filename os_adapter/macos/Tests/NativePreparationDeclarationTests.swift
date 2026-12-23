// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativePreparationDeclarationTests: XCTestCase {
    func testQualifiedTextAreaCanEstablishOnlyAWritableNumericRangeAndKeepTheMarkerContract() {
        let area = NativeKeyboardTextEntry(role: kAXTextAreaRole, subrole: nil)
        let original = NativeReplacementUnit.Selection.selectAll
        for length in [0, 2] {
            let live = NativeTextSelection(count: 4, location: 1, length: length)
            let recipe = original.usingSelectedArea(area, writable: { true }) { _ in live }
            XCTAssertEqual(recipe.axContract, original)
            XCTAssertEqual(recipe.selectionAction, .range)
            XCTAssertFalse(recipe.usesWindowCommand)
            XCTAssertEqual(original.usingSelectedArea(area, writable: { false }) { _ in live }, original)
        }
        func unexpected() -> Bool { XCTFail("Only an eligible partial area needs a writable range"); return false }
        let full = NativeTextSelection(count: 4, location: 0, length: 4)
        XCTAssertEqual(original.usingSelectedArea(area, writable: unexpected) { _ in full }, .selectedArea)
        XCTAssertEqual(original.usingSelectedArea(area, writable: unexpected) { _ in nil }, original)
        let nested = NativeKeyboardTextEntry(role: kAXTextAreaRole, subrole: "AXOther")
        XCTAssertEqual(original.usingSelectedArea(nested, writable: unexpected) { _ in full }, original)
        let field = NativeKeyboardTextEntry(role: kAXTextFieldRole, subrole: nil)
        XCTAssertEqual(original.usingSelectedArea(field, writable: unexpected) { _ in full }, original)
        XCTAssertEqual(original.selectionAction, .selectAll)
    }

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

    @MainActor func testMissedSelectAllCanSetOneVerifiedOriginalCaretRangeWithinTheObservationBudget() async throws {
        let text = Array("A😀Z".utf16)
        let caret = NativeTextSelection(count: text.count, location: 1, length: 0)
        for mode in ["unchanged", "moved", "changed", "partial", "unavailable", "late", "unconfirmed"] {
            var remaining = 12, samples = 0, writes = 0
            var full = false
            let confirmed = try await NativeReplacementUnit.observeFullSelection(
                remaining: &remaining, validate: {}, selected: {
                    samples += 1
                    return full || (mode == "late" && samples == 3)
                }, refresh: { false }, repair: {
                    _ = try await NativeReplacementUnit.restoreCollapsedRange(
                        original: text, fullObserved: false, originalCaret: caret,
                        readText: { mode == "changed" ? Array("B😀Z".utf16) : text },
                        readRange: {
                            if mode == "unavailable" { return nil }
                            if mode == "partial" { return .init(count: text.count, location: 0, length: 1) }
                            if mode == "moved" { return .init(count: text.count, location: 4, length: 0) }
                            return caret
                        }, validateReceiver: {}, restore: { extent in
                            XCTAssertEqual(extent, 4)
                            writes += 1
                            full = mode != "unconfirmed"
                        })
                }, pause: {})
            XCTAssertEqual(writes, ["unchanged", "unconfirmed"].contains(mode) ? 1 : 0, mode)
            XCTAssertEqual(confirmed, ["unchanged", "late"].contains(mode), mode)
            XCTAssertEqual(samples + remaining, 12)
        }
    }

    @MainActor func testPendingRendererSelectionRefreshesOnceAndRequiresAFreshOriginalSample() async throws {
        var remaining = 12
        var samples = ["partial", "full"]
        var history = [String]()
        let confirmed = try await NativeReplacementUnit.observeFullSelection(
            remaining: &remaining, validate: { history.append("receiver") },
            selected: {
                let sample = samples.removeFirst()
                history.append(sample)
                return sample == "full"
            }, refresh: { history.append("refresh"); return true },
            pause: { history.append("ordinary") }, pauseAfterRefresh: { history.append("publication") })
        XCTAssertTrue(confirmed)
        XCTAssertEqual(history, ["receiver", "partial", "refresh", "publication", "receiver", "full"])
        XCTAssertEqual(remaining, 10)
        let retry = try await NativeReplacementUnit.observeFullSelection(
            remaining: &remaining, validate: {}, selected: { false },
            refresh: { XCTFail("Cannot refresh again during recovery"); return false },
            pause: {}, pauseAfterRefresh: { XCTFail("Recovery must use the normal interval") })
        XCTAssertFalse(retry)
        XCTAssertEqual(remaining, 0)
        remaining = 12
        var published = false
        let applied = try await NativeReplacementUnit.observeFullSelection(
            remaining: &remaining, validate: {}, selected: { published },
            refresh: { false }, pause: { published = true },
            pauseAfterRefresh: { XCTFail("No publication was requested") })
        XCTAssertTrue(applied)
        remaining = 12
        let already = try await NativeReplacementUnit.observeFullSelection(
            remaining: &remaining, validate: {}, selected: { true },
            refresh: { XCTFail("No refresh when the initial range is complete"); return false },
            pause: { XCTFail() }, pauseAfterRefresh: { XCTFail() })
        XCTAssertTrue(already)
    }

    @MainActor func testOriginalPlainRangeCanPublishSelectionAfterReceiverPreparation() {
        let field = NativeKeyboardTextEntry(role: kAXTextFieldRole, subrole: nil)
        let area = NativeKeyboardTextEntry(role: kAXTextAreaRole, subrole: nil)
        let pending = [("receiver", "no"), ("selection", "unknown")]
        let cold = NativeReadiness(pending, preparationOptions: [.background])
        XCTAssertTrue(SampleNativeInputRoutesPass.contextualRange(.range, readiness: cold, phase: .prepare) { field })
        XCTAssertTrue(SampleNativeInputRoutesPass.contextualRange(.selectedArea, readiness: cold, phase: .prepare) { area })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.selectedArea, readiness: cold, phase: .prepare) { field })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.selectAll, readiness: cold, phase: .prepare) { area })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: NativeReadiness(pending), phase: .prepare) { field })
        let other = NativeReadiness(pending + [("foreground", "unknown")], preparationOptions: [.background])
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: other, phase: .prepare) { field })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: cold) { field })
        let focused = NativeReadiness([("selection", "unknown")], preparationOptions: [.background])
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: focused) { field })
    }

    @MainActor func testPreparingAnAreaDoesNotTrustTheRangeFromItsLastFocus() {
        let field = NativeKeyboardTextEntry(role: kAXTextFieldRole, subrole: nil)
        let area = NativeKeyboardTextEntry(role: kAXTextAreaRole, subrole: nil)
        let valueRange = SampleNativeInputRoutesPass.valueRange(_:phase:area:writable:read:)
        XCTAssertEqual(valueRange(.selectAll, .prepare, area, { true }) { _ in XCTFail(); return nil }, .selectedArea)
        XCTAssertEqual(valueRange(.selectAll, .prepare, area, { false }) { _ in
            XCTFail(); return .init(count: 2, location: 0, length: 2)
        }, .selectAll)
        XCTAssertEqual(valueRange(.selectAll, .prepare, field, { true }) { _ in XCTFail(); return nil }, .selectAll)
        XCTAssertEqual(valueRange(.selectAll, .current, area, { true }) { _ in nil }, .selectAll)
        XCTAssertEqual(valueRange(.selectAll, .current, area, { true }) { _ in
            .init(count: 4, location: 1, length: 2)
        }, .selectedArea)
    }

    @MainActor func testOnlyTheFirstIssuedPublicationUsesThePreciseSelectionPause() async throws {
        var remaining = 12, regular = 0, precise = 0, reads = 0
        let ok = try await NativeReplacementUnit.observeFullSelection(
            remaining: &remaining, validate: { reads += 1 }, selected: { reads == 4 }, refresh: { true },
            pause: { regular += 1 }, pauseAfterRefresh: { precise += 1 })
        XCTAssertTrue(ok)
        XCTAssertEqual(precise, 1)
        XCTAssertEqual(regular, 2)
        XCTAssertEqual(remaining, 8)

        remaining = 12
        do {
            _ = try await NativeReplacementUnit.observeFullSelection(
                remaining: &remaining, validate: {}, selected: { false }, refresh: { true },
                pause: { throw CancellationError() }, pauseAfterRefresh: { throw CancellationError() })
            XCTFail("Cancellation must end selection observation")
        } catch is CancellationError {}
        XCTAssertEqual(remaining, 11)
    }

    @MainActor func testFocusedRangeKeepsItsEditingEvidenceAfterPreparationWithoutSelectAll() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "scope", "node": "editor", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "LakeP"]], mode: "write")
        let scope = NativeInputQueryScope(binding: .init(wire: target, blocked: [], node: "editor"),
            selection: NativeSelectionBasis(access: NativeApplicationAccess()), scope: "scope")
        let field = NativeKeyboardTextEntry(role: kAXTextFieldRole, subrole: nil)
        let area = NativeKeyboardTextEntry(role: kAXTextAreaRole, subrole: nil)
        let cold = NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
        let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
            intentEvidence: true, release: {}, cancelActive: {})
        defer { op.stop("test") }
        var previous = [NativePrimitiveContract]()
        for readiness in [cold, NativeReadiness()] {
            let declarations = NativePrimitiveDeclarations(previous: previous, op: op, query: scope, within: [],
                actuator: nil, receiver: nil, basis: [])
            let contextual = SampleNativeInputRoutesPass.contextualRange(.range, readiness: readiness) { field }
            declarations.declare(.keyboard(.replace, .range), supported: true, enabled: true,
                contextualRange: contextual) { _ in readiness }
            let offer = try XCTUnwrap(declarations.primitives.first)
            XCTAssertEqual(offer["textRoute"] as? String, "contextualReplacement")
            XCTAssertEqual(offer["keyboardEditing"] as? String, "replace")
            XCTAssertEqual(offer["readiness"] as? String, readiness.state)
            if let old = previous.first { XCTAssertEqual(offer["id"] as? String, old.id) }
            previous = declarations.current
        }
        let areaDeclarations = NativePrimitiveDeclarations(previous: [], op: op, query: scope, within: [],
            actuator: nil, receiver: nil, basis: [])
        let original = NativeReplacementUnit.Selection.selectAll
        let areaRecipe = original.usingSelectedArea(area) { _ in .init(count: 4, location: 0, length: 4) }
        XCTAssertFalse(areaRecipe.usesWindowCommand)
        XCTAssertEqual(areaRecipe.axContract, original)
        XCTAssertFalse(original.usingSelectedArea(area) { _ in .init(count: 0, location: 0, length: 0) }.usesWindowCommand)
        XCTAssertTrue(original.usingSelectedArea(area) { _ in .init(count: 4, location: 1, length: 2) }.usesWindowCommand)
        XCTAssertTrue(original.usingSelectedArea(field) { _ in .init(count: 4, location: 0, length: 4) }.usesWindowCommand)
        XCTAssertTrue(original.usingSelectedArea(nil) { _ in XCTFail(); return nil }.usesWindowCommand)
        let eligible = SampleNativeInputRoutesPass.contextualRange(areaRecipe, readiness: cold) { area }
        areaDeclarations.declare(.keyboard(.replace, areaRecipe), supported: true, enabled: true,
            contextualRange: eligible) { _ in cold }
        let areaOffer = try XCTUnwrap(areaDeclarations.primitives.first)
        XCTAssertEqual(areaOffer["textRoute"] as? String, "contextualReplacement")
        XCTAssertEqual(areaOffer["keyboardEditing"] as? String, "replace")
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.shortcut, readiness: cold) { area })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: cold) { nil })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.selectAll, readiness: cold) { field })
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: cold) {
            .init(role: kAXTextFieldRole, subrole: kAXSecureTextFieldSubrole)
        })
        let unavailable = NativeReadiness([("receiver", "unknown")])
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: unavailable) { field })
        let selection = NativeReadiness([("selection", "unknown")], preparationOptions: [.background])
        XCTAssertFalse(SampleNativeInputRoutesPass.contextualRange(.range, readiness: selection) { field })
    }

    @MainActor func testContextualReplacementPublishesItsOriginalEditorPreparation() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "scope", "node": "editor", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "new value"]], mode: "write")
        let scope = NativeInputQueryScope(binding: .init(wire: target, blocked: [], node: "editor"),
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
