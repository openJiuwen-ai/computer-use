// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class AddressedPointerTests: XCTestCase {
    @MainActor func testChangingAXActionsOrValueSettersDoesNotDemandFocusForTheSameAddressedLeaf() throws {
        func requirement(_ receiver: NativeAddressedPointerReceiver, local: Bool = true, popup: Bool = false,
                         hit: NativeElementHitSelection.Basis = .exactHit, exact: Bool = true)
            -> NativePointerReadiness.Requirement? {
            receiver.retainedElementQualification(basis: hit, preparation: .geometryReady, exactOriginalHit: exact,
                popup: popup, mouseButton: "left", singleLocalClick: local, rendererButton: { false })?.requirement(captured: false)
        }
        for receiver in [NativeAddressedPointerReceiver(role: kAXButtonRole, actions: []),
                         .init(role: kAXButtonRole, actions: [kAXPressAction]),
                         .init(role: kAXIncrementorRole, actions: []),
                         .init(role: kAXIncrementorRole, actions: [kAXIncrementAction], valueWritable: true)] {
            let route = try XCTUnwrap(requirement(receiver))
            XCTAssertEqual(route, .addressedWindow)
            XCTAssertTrue(NativePointerReadiness.ready(kind: .click, foreground: false, windowKind: .keyRequiring,
                focus: .otherWindow, backgroundPrepared: false, backgroundReportedActive: false, requirement: route))
        }
        let button = NativeAddressedPointerReceiver(role: kAXButtonRole, actions: [kAXPressAction])
        XCTAssertEqual(requirement(button, local: false), .contentReceiver)
        XCTAssertEqual(requirement(button, popup: true), .contentReceiver)
        XCTAssertEqual(requirement(button, hit: .ownedControlPart, exact: false), .contentReceiver)
        XCTAssertNil(requirement(button, hit: .rejected, exact: false))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(.ownedControlPart, requirement: .addressedWindow,
            exactOriginalHit: false, hasMember: false, hitRequirement: .exactElement))
    }

    @MainActor func testHeldDragUsesOneForegroundSampleOnlyForImageRecipientResolution() throws {
        let window: CGWindowID = 36
        let leaf = AXUIElementCreateApplication(21)
        let local = NativeInputWindowHit(windowServer: .failed(1), accessibility: .window(window),
                                         accessibilityElement: leaf)
        let other = NativeInputWindowHit(windowServer: .window(37), accessibility: nil)
        var reads = 0, frontReads = 0
        func resolve(_ element: AXUIElement? = nil, foreground: pid_t? = 20) -> NativeInputWindowHit? {
            NativeAppDragUnit.foregroundHit(application: 20, window: window, element: element, front: {
                frontReads += 1
                return foreground
            }) {
                reads += 1
                return reads == 1 ? local : other
            }
        }
        XCTAssertNil(resolve(leaf))
        XCTAssertEqual(frontReads, 0)
        XCTAssertNil(resolve(foreground: 31))
        XCTAssertNil(resolve(foreground: nil))
        XCTAssertEqual(reads, 0)
        reads = 0
        let first = try XCTUnwrap(resolve())
        XCTAssertEqual(reads, 1)
        XCTAssertEqual(first.windowID, window)
        XCTAssertTrue(first.accessibilityElement.map { CFEqual($0, leaf) } == true)
        // A later check must see the new window at this same point.
        XCTAssertNil(resolve())
        XCTAssertEqual(reads, 2)
    }

    @MainActor func testOptionalDragActivityKeepsUnrelatedWindowsOutsideItsScope() {
        let hostFrame = CGRect(x: -420, y: 30, width: 400, height: 240)
        let host = WindowGeometry.WindowMapping(
            id: 36, pid: 20, frame: hostFrame, title: "Document", width: 400, height: 240)
        let target = NativeWindowOrder.Window(id: host.id, pid: host.pid, frame: hostFrame)
        let user = NativeWindowOrder.Window(id: 2, pid: 12, frame: CGRect(x: 0, y: 30, width: 700, height: 540))
        let overlap = NativeWindowOrder.Window(id: 2, pid: 12, frame: hostFrame.offsetBy(dx: 100, dy: 100))
        let indicator = NativeWindowOrder.Window(id: 37, pid: host.pid, frame: CGRect(
            x: hostFrame.minX + 6, y: hostFrame.minY + 6, width: 66, height: 20))
        func qualifies(_ rows: [NativeWindowOrder.Window], auxiliaries: Set<CGWindowID> = []) -> Bool {
            NativePointerReadiness.isolatedExposedDrag(host, foreground: user.pid, ordered: rows, auxiliaries: auxiliaries)
        }
        XCTAssertTrue(qualifies([user, indicator, target], auxiliaries: [indicator.id]))
        XCTAssertFalse(qualifies([user, indicator, target]))
        XCTAssertFalse(qualifies([overlap, target]))
        XCTAssertFalse(qualifies([target, user]))
        XCTAssertTrue(NativePointerReadiness.ready(
            kind: .drag, foreground: false, windowKind: .keyRequiring, focus: .absent,
            backgroundPrepared: false, requirement: .addressedWindow))
    }

    func testRightClickOnAnExactPassiveCheckboxCaptionUsesTheOwnersDeclaredInteraction() throws {
        func qualify(
            owner: String = kAXCheckBoxRole, member: String = "AXHeading",
            actions: [String]? = [kAXPressAction], exact: Bool = true, button: String = "right", count: Int = 1
        ) throws -> NativeAddressedPointerReceiver.Qualification? {
            let intent = try NativeIntent(
                ["kind": "click", "parameters": ["button": button, "count": count]], mode: "write")
            return NativeAddressedPointerReceiver.passiveCaptionContextQualification(
                intent: intent, ownerRole: owner, ownerActions: actions, memberRole: member, exactMemberHit: exact)
        }

        let receiver = try qualify()
        XCTAssertEqual(receiver, .declaredInteraction)
        XCTAssertEqual(receiver?.requirement(captured: false), .contentReceiver)
        XCTAssertEqual(receiver?.requiresForegroundGeometry, false)
        XCTAssertEqual(try qualify(member: kAXStaticTextRole), .declaredInteraction)
        XCTAssertEqual(try qualify(owner: kAXStaticTextRole), .declaredInteraction)
        XCTAssertNil(try qualify(owner: kAXButtonRole))
        XCTAssertNil(try qualify(member: "AXLink"))
        XCTAssertNil(try qualify(actions: []))
        XCTAssertNil(try qualify(exact: false))
        XCTAssertNil(try qualify(button: "left"))
        XCTAssertNil(try qualify(count: 2))
    }

    func testCoveredUIKitButtonFindsAnExactHitAfterAValidCaptionHit() throws {
        let center = NativeElementHitSelection.Candidate(point: CGPoint(x: 50, y: 25), source: .center)
        let caption = NativeElementHitSelection.Candidate(point: CGPoint(x: 4, y: 25), source: .edge)
        let exact = NativeElementHitSelection.Candidate(point: CGPoint(x: 96, y: 25), source: .edge)
        func select(confirmedUIKitCover: Bool, exactStillAvailable: Bool = true)
            -> NativeElementHitSelection.Selection<String>?
        {
            NativeElementHitSelection.select(
                [center, caption, exact], canContinue: { _ in true }, searchPastOwnedPart: { confirmedUIKitCover }
            ) { candidate in
                let relation: NativeElementHitEvidence.Relation =
                    candidate == caption ? .ownedControlPart
                    : candidate == exact && exactStillAvailable ? .target : .otherControl
                return NativeElementHitSelection.Observation<String>(
                    evidence: .result(.success, relation: relation), hit: relation.rawValue, foreground: false)
            }
        }
        let selected = try XCTUnwrap(select(confirmedUIKitCover: true))
        XCTAssertEqual(selected.basis, .exactHit)
        XCTAssertEqual(selected.candidate, exact)
        XCTAssertEqual(select(confirmedUIKitCover: false)?.candidate, caption)
        XCTAssertEqual(select(confirmedUIKitCover: true, exactStillAvailable: false)?.candidate, caption)

        let generic = NativeClickContract(
            routeFamily: "macos.windowDirected.v1", delivery: .windowDirected, admission: .ready,
            reason: nil, preparationOptions: [], pointerRequirement: .addressedWindow,
            requiresExactElementHit: true)
        var bound = generic
        bound.exposedButtonCandidate = selected.candidate
        XCTAssertNotEqual(bound, generic)
        XCTAssertEqual(bound.exposedButtonCandidate, exact)
        XCTAssertEqual(bound.wire as NSDictionary, generic.wire as NSDictionary)
    }

    @MainActor func testSameWindowObscuredButtonUsesReadyAddressedRoute() throws {
        let frame = CGRect(x: 1190, y: 483, width: 121, height: 45)
        let activation = CGPoint(x: frame.midX, y: frame.midY)
        let candidates = NativeElementHitSelection.candidates(bounds: frame, activationPoint: activation)
        let selected = try XCTUnwrap(NativeElementHitSelection.select(candidates, canContinue: { _ in true }) {
            let original = $0.point == CGPoint(x: 1307, y: 505.5)
            return NativeElementHitSelection.Observation(
                evidence: .result(.success, relation: original ? .target : .otherControl),
                hit: original ? "button" : "suggestion", foreground: false)
        })
        XCTAssertEqual(candidates.first?.source, .center)
        XCTAssertEqual(selected.candidate.point, CGPoint(x: 1307, y: 505.5))
        let receiver = NativeAddressedPointerReceiver(role: kAXButtonRole, actions: [kAXPressAction])
        let qualified = try XCTUnwrap(receiver.retainedElementQualification(
            basis: selected.basis, preparation: .geometryReady, exactOriginalHit: selected.observation.hit == "button",
            popup: false, mouseButton: "left", coveredUIKitActivation: true))
        XCTAssertEqual(qualified, .exposedButtonPoint)
        let requirement = try XCTUnwrap(qualified.requirement(captured: false))
        XCTAssertTrue(NativePointerReadiness.ready(
            kind: .click, foreground: false, windowKind: .keyRequiring, focus: .otherWindow,
            backgroundPrepared: false, requirement: requirement))
        XCTAssertTrue(NativeElementPointerUnit.allowsDispatchBasis(
            .exactHit, requirement: requirement, exactOriginalHit: true, hasMember: false, hitRequirement: .exactElement))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .rejected, requirement: requirement, exactOriginalHit: false, hasMember: false, hitRequirement: .exactElement))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .ownedControlPart, requirement: requirement, exactOriginalHit: false, hasMember: false, hitRequirement: .exactElement))
    }

    func testSameWindowObscuredButtonRequiresAnIndependentControlAndAnExactAlternateHit() {
        let targetPath = ["button", "card", "uiContent", "window"]
        let parent = [
            "suggestion": "row", "row": "suggestionsGroup", "suggestionsGroup": "uiContent",
            "otherToolkitButton": "otherContent", "otherContent": "window",
            "caption": "button", "outsideButton": "otherWindow", "unknown": "unknownGroup",
            "cycle": "cycleGroup", "cycleGroup": "cycle"
        ]
        func sharedUIKit(_ hit: String, contentRoot: String?) -> Bool {
            NativeElementHitSelection.sharesIndependentContentBranch(
                hit, targetPath: targetPath, same: ==, parent: { parent[$0] }, isContentRoot: { $0 == contentRoot })
        }
        XCTAssertTrue(sharedUIKit("suggestion", contentRoot: "uiContent"))
        for unrelated in ["button", "caption", "card", "outsideButton", "unknown", "cycle", "otherToolkitButton"] {
            XCTAssertFalse(sharedUIKit(unrelated, contentRoot: "uiContent"))
        }
        let appKitCover = sharedUIKit("suggestion", contentRoot: nil)
        XCTAssertFalse(appKitCover)
        let receiver = NativeAddressedPointerReceiver(role: kAXButtonRole, actions: [kAXPressAction])
        func qualify(
            _ basis: NativeElementHitSelection.Basis = .exactHit, exact: Bool = true, popup: Bool = false,
            mouseButton: String = "left", coveredUIKitActivation: Bool = true
        ) -> NativeAddressedPointerReceiver.Qualification? {
            receiver.retainedElementQualification(
                basis: basis, preparation: .geometryReady, exactOriginalHit: exact, popup: popup,
                mouseButton: mouseButton, coveredUIKitActivation: coveredUIKitActivation, rendererButton: { false })
        }
        XCTAssertEqual(qualify(coveredUIKitActivation: appKitCover), .declaredInteraction)
        XCTAssertEqual(qualify(.ownedControlPart, exact: false), .declaredInteraction)
        XCTAssertEqual(qualify(mouseButton: "right"), .declaredInteraction)
        XCTAssertEqual(qualify(popup: true), .declaredInteraction)
        XCTAssertNil(qualify(.rejected, exact: false))
    }

    func testSelectableTextPressNeedsItsActivationPointInsideTheWindow() {
        let window = CGRect(x: 439, y: 199, width: 1024, height: 768)
        let clipped = CGRect(x: 655, y: 946.5, width: 282, height: 107)
        XCTAssertEqual(NativeClippedTextPress.exposed(point: CGPoint(x: 796, y: 1000), frame: clipped, window: window), false)
        XCTAssertEqual(NativeClippedTextPress.exposed(point: CGPoint(x: 796, y: 954), frame: clipped, window: window), true)
        XCTAssertEqual(NativeClippedTextPress.exposed(point: CGPoint(x: 796, y: 840), frame: clipped.offsetBy(dx: 0, dy: -160), window: window), true)
        XCTAssertNil(NativeClippedTextPress.exposed(point: .zero, frame: .null, window: window))
        XCTAssertNil(NativeClippedTextPress.exposed(point: .zero, frame: clipped, window: .zero))
    }

    func testCapturedPointDoesNotRequireTheUsersKeyWindow() throws {
        for receiver in [NativeAddressedPointerReceiver.Qualification.originalWindowPoint, .sameWindowPoint] {
            let requirement = try XCTUnwrap(receiver.requirement(captured: true))
            XCTAssertTrue(NativePointerReadiness.ready(
                kind: .click, foreground: false, windowKind: .keyRequiring, focus: .otherWindow,
                backgroundPrepared: false, requirement: requirement))
            XCTAssertFalse(NativePointerReadiness.ready(
                kind: .click, foreground: false, windowKind: .identityConflict, focus: .target,
                backgroundPrepared: true, requirement: requirement))
        }
        XCTAssertNil(NativeAddressedPointerReceiver.Qualification.originalWindowPoint.requirement(captured: false))
        XCTAssertNil(NativeAddressedPointerReceiver.Qualification.unconfirmed.requirement(captured: false))
    }

    func testExactOriginalButtonCanPreferAnAlreadyReadyMouseRoute() throws {
        let button = NativeAddressedPointerReceiver(role: kAXButtonRole, actions: [kAXPressAction])
        let exact = try XCTUnwrap(button.retainedElementQualification(
            basis: .exactHit, preparation: .geometryReady, exactOriginalHit: true, popup: false,
            mouseButton: "left", singleLocalClick: true))
        XCTAssertEqual(exact.requirement(captured: false), .addressedWindow)
        XCTAssertFalse(exact.prefersReadyDirectedClick())
        XCTAssertFalse(NativeAddressedPointerReceiver.Qualification.declaredInteraction.prefersReadyDirectedClick(
            ordinaryButton: true))

        var offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
            admission: .ready, reason: nil, preparationOptions: [])
        offer.prefersReadyWindowDirected = exact.prefersReadyDirectedClick(ordinaryButton: true)
        XCTAssertEqual(offer.wire["preferenceProfile"] as? String, "windowDirectedPreferred")
    }

    func testRecreatedOpaqueElementPrefersReadyPointerOnlyWithOriginalSlotProof() throws {
        func qualification(
            _ receiver: NativeAddressedPointerReceiver, recreated: Bool = true, popup: Bool = false,
            preparation: NativeElementHitSelection.Preparation = .geometryReady, mouseButton: String = "left"
        ) -> NativeAddressedPointerReceiver.Qualification? {
            receiver.retainedElementQualification(
                basis: .ownedControlPart, preparation: preparation, exactOriginalHit: false,
                popup: popup, mouseButton: mouseButton, singleLocalClick: true, recreatedOriginalHit: recreated,
                rendererButton: { false })
        }
        let group = NativeAddressedPointerReceiver(role: kAXGroupRole, actions: [kAXPressAction])
        let original = try XCTUnwrap(qualification(group))
        XCTAssertEqual(original, .recreatedOriginalPoint)
        XCTAssertEqual(original.requirement(captured: false), .addressedWindow)
        XCTAssertTrue(original.prefersReadyDirectedClick())
        XCTAssertEqual(qualification(group, recreated: false), .originalElementPoint)
        XCTAssertEqual(qualification(group, preparation: .foreground), .originalElementPoint)
        XCTAssertEqual(qualification(group, mouseButton: "right"), .originalElementPoint)
        XCTAssertNil(qualification(group, popup: true))
        let toggle = NativeAddressedPointerReceiver(role: kAXCheckBoxRole, actions: [kAXPressAction])
        XCTAssertEqual(qualification(toggle), .declaredInteraction)
        let custom = NativeAddressedPointerReceiver(role: kAXGroupRole, actions: [kAXPressAction, kAXShowMenuAction])
        XCTAssertEqual(qualification(custom), .originalElementPoint)
    }

    func testOwnedPartRetainsElementBindingWithoutDesktopExposure() throws {
        let control = NativeAddressedPointerReceiver(role: nil, actions: [])
        let qualification = try XCTUnwrap(control.retainedElementQualification(
            basis: .ownedControlPart, preparation: .geometryReady, exactOriginalHit: false, popup: false, mouseButton: "left"))
        XCTAssertEqual(qualification.requirement(captured: false), .addressedWindow)
        XCTAssertFalse(qualification.requiresForegroundGeometry)
        XCTAssertNil(try control.retainedElementQualification(
            basis: .rejected, preparation: .unavailable, exactOriginalHit: false, popup: false, mouseButton: "left"))
    }

    @MainActor func testTranslatedRetinaCaptureKeepsTopOriginLocalPoint() throws {
        let original = WindowGeometry.WindowMapping(id: 9, pid: 21,
            frame: CGRect(x: -820, y: 52, width: 390, height: 320), title: nil, width: 780, height: 640)
        let moved = WindowGeometry.WindowMapping(id: 9, pid: 21,
            frame: original.frame.offsetBy(dx: 72, dy: -13), title: nil, width: 780, height: 640)
        let plan = try NativeCapturedPointerPlan.resolve(original: original, current: moved)
        let screen = try plan.point(CGPoint(x: 546, y: 122))
        XCTAssertEqual(screen, CGPoint(x: -475, y: 100))
        XCTAssertEqual(BackgroundEvents.pointerLocation(screen, window: moved), CGPoint(x: 273, y: 61))
    }

    @MainActor func testWindowMouseEncodesOriginalEventNumberAndUnmodifiedClick() throws {
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [
            "x": 24, "y": 36, "button": "right", "count": 2], foreground: false)
        let sequence = try NativePointerEvents(request: request, from: CGPoint(x: 24, y: 36), to: nil,
            viewport: CGSize(width: 100, height: 80), source: Input.source(), windowID: 827, positionBeforeGesture: false)
        let downs = sequence.items.compactMap(\.event)
        let ups = sequence.items.compactMap(\.release)
        XCTAssertEqual(downs.map(\.type), [.rightMouseDown, .rightMouseDown])
        XCTAssertEqual(ups.map(\.type), [.rightMouseUp, .rightMouseUp])
        XCTAssertEqual(downs.map { $0.getIntegerValueField(.mouseEventClickState) }, [1, 2])
        let group = try XCTUnwrap(downs.first).getIntegerValueField(.mouseEventNumber)
        XCTAssertGreaterThan(group, 0)
        for e in downs + ups {
            XCTAssertEqual(e.getIntegerValueField(.mouseEventNumber), group)
            XCTAssertEqual(e.getIntegerValueField(CGEventField(rawValue: 51)!), 827)
            XCTAssertEqual(e.getIntegerValueField(.mouseEventButtonNumber), 1)
            XCTAssertEqual(e.getIntegerValueField(.mouseEventSubtype), 3)
            XCTAssertTrue(e.flags.isEmpty)
        }
    }

    @MainActor func testOnlyQualifiedLocalButtonsUseTheCoveredPressSequence() throws {
        func qualifies(_ hit: NativeAddressedPointerReceiver.Qualification? = .exactLocalElementPoint,
                       role: String = kAXButtonRole, action: String? = kAXPressAction, enabled: Bool? = true,
                       foreground: Bool = false) -> Bool {
            let facts = NativeElementControl.ActionFacts(
                role: role, actions: action.map { [.init(name: $0, description: nil)] },
                enabled: enabled, applicationMenuContext: false, foreground: foreground)
            return SampleNativeClickOffersPass.backgroundButtonPress(hit, facts)
        }
        XCTAssertTrue(qualifies())
        XCTAssertTrue(qualifies(role: kAXCheckBoxRole))
        XCTAssertFalse(qualifies(role: kAXCheckBoxRole, action: kAXShowMenuAction))
        XCTAssertFalse(qualifies(role: kAXCheckBoxRole, foreground: true))
        XCTAssertFalse(qualifies(.originalElementPoint, role: kAXCheckBoxRole))
        XCTAssertFalse(qualifies(nil))
        XCTAssertFalse(qualifies(.rendererButtonPoint, role: kAXCheckBoxRole))
        XCTAssertFalse(qualifies(.exposedButtonPoint))
        XCTAssertFalse(qualifies(role: kAXStaticTextRole))
        XCTAssertFalse(qualifies(role: kAXTextFieldRole))
        XCTAssertFalse(qualifies(action: nil))
        XCTAssertFalse(qualifies(enabled: nil))
        XCTAssertFalse(qualifies(enabled: false))
        XCTAssertFalse(qualifies(foreground: true))

        func numbers(_ button: Bool, image: Bool = false, count: Int = 1) throws -> [Int64] {
            let point = CGPoint(x: 24, y: 36)
            var options: [String: Any] = ["count": count]
            if image { options["x"] = point.x; options["y"] = point.y }
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: options,
                                                  foreground: false, element: !image)
            let sequence = try NativePointerEvents(
                request: request, from: point, to: nil, viewport: CGSize(width: 100, height: 80),
                source: Input.source(), windowID: 827, backgroundButtonPress: button)
            return sequence.items.flatMap { [$0.event, $0.release].compactMap { $0?.getIntegerValueField(.mouseEventNumber) } }
        }
        XCTAssertEqual(try numbers(qualifies()), [-1, -1, -1])
        XCTAssertEqual(try numbers(false), [0, 0, 0])
        XCTAssertEqual(try numbers(true, image: true), [0, 0, 0])
        XCTAssertEqual(try numbers(true, count: 2), [0, 0, 0, 0, 0])
        try NativeInputActivity.$stage.withValue(.preparation) {
            XCTAssertEqual(try numbers(true), [0, 0, 0])
        }
        try NativeInputAuthorization.$globalInputRequested.withValue(true) {
            XCTAssertEqual(try numbers(true), [0, 0, 0])
        }
    }

    @MainActor func testOrdinaryDirectedLeftClickDoesNotClaimAnEventNumberInTheDesktopSequence() throws {
        let point = CGPoint(x: 24, y: 36)
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [
            "x": point.x, "y": point.y, "button": "left", "count": 1], foreground: false)
        let size = CGSize(width: 100, height: 80)
        let source = try Input.source()
        let directed = try NativePointerEvents(
            request: request, from: point, to: nil, viewport: size, source: source, windowID: 827,
            positionBeforeGesture: false)
        let down = try XCTUnwrap(directed.items.first?.event)
        let up = try XCTUnwrap(directed.items.first?.release)
        XCTAssertEqual([down.type, up.type], [.leftMouseDown, .leftMouseUp])
        XCTAssertEqual([down, up].map { $0.getIntegerValueField(.mouseEventNumber) }, [0, 0])
        XCTAssertEqual([down, up].map { $0.getDoubleValueField(.mouseEventPressure) }, [1, 0])
        for event in [down, up] {
            XCTAssertEqual(event.getIntegerValueField(.mouseEventClickState), 1)
            XCTAssertEqual(event.getIntegerValueField(CGEventField(rawValue: 51)!), 827)
            XCTAssertEqual(event.getIntegerValueField(.mouseEventSubtype), 3)
            XCTAssertTrue(event.flags.isEmpty)
        }

        let global = try NativePointerEvents(
            request: request, from: point, to: nil, viewport: size, source: source, positionBeforeGesture: false)
        let globalDown = try XCTUnwrap(global.items.first?.event)
        let globalUp = try XCTUnwrap(global.items.first?.release)
        let group = globalDown.getIntegerValueField(.mouseEventNumber)
        XCTAssertGreaterThan(group, 0)
        XCTAssertEqual(globalUp.getIntegerValueField(.mouseEventNumber), group)
    }

    @MainActor private func addressedDoubleClick(positionBeforeGesture: Bool = false) throws -> NativePointerEvents {
        let point = CGPoint(x: 24, y: 36)
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [
            "x": point.x, "y": point.y, "count": 2], foreground: false)
        return try NativePointerEvents(request: request, from: point, to: nil, viewport: CGSize(width: 100, height: 80),
            source: Input.source(), windowID: 827, positionBeforeGesture: positionBeforeGesture, doubleClickInterval: 0.5)
    }

    @MainActor func testDoubleClickDoesNotPostTheSecondPressAfterItsDeadline() async throws {
        let sequence = try addressedDoubleClick()
        for stallInDispatchGuard in [false, true] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let evidence = NativeClickEvidence(target: [:])
            var clock: TimeInterval = 20
            var posted = [CGEventType]()
            let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: {
                if posted.count == 2 && stallInDispatchGuard { clock += 0.6 }
                receipt.dispatch = "unknown"
            }, receipt: receipt, evidence: evidence)
            do {
                try await NativeClickEvidence.$pointerTransport.withValue(evidence) {
                    try await sequence.deliver(check: { _, _ in
                        if posted.count == 2 && !stallInDispatchGuard { clock += 0.6 }
                    }, post: { event, _ in posted.append(event.type) }, canRelease: { true },
                        skipped: { XCTFail("missing paired release") }, onDispatch: callbacks.dispatch,
                        onPosted: callbacks.posted, uptime: { clock })
                }
                XCTFail("an overdue second press was dispatched as a double-click")
            } catch let error as DriverError {
                XCTAssertEqual(error.code, .inputUnavailable)
                receipt.recordFailure(error)
            }
            XCTAssertEqual(posted, [.leftMouseDown, .leftMouseUp])
            XCTAssertEqual(receipt.dispatch, "partial")
            XCTAssertEqual(receipt.acceptedCount, 1)
            XCTAssertNil(receipt.retryReason)
            let transport = try XCTUnwrap(evidence.wire["transportEvidence"] as? [String: Any])
            XCTAssertEqual(transport["callEntered"] as? Bool, true)
            XCTAssertEqual(transport["callReturned"] as? Bool, true)
            XCTAssertEqual(transport["submitted"] as? Int, 2)
            XCTAssertEqual(transport["expected"] as? Int, 4)
        }
    }

    @MainActor func testDoubleClickReceiptCountsOnlySubmittedButtonPackets() async throws {
        let sequence = try addressedDoubleClick(positionBeforeGesture: true)
        let pair: [CGEventType] = [.leftMouseDown, .leftMouseUp]
        for cancelInPress in [false, true] {
            let task = Task { @MainActor in
                let evidence = NativeClickEvidence(target: [:])
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: {}, receipt: receipt, evidence: evidence)
                var posted = [CGEventType]()
                do {
                    try await NativeClickEvidence.$pointerTransport.withValue(evidence) {
                        try await sequence.deliver(check: { _, _ in }, post: { event, _ in
                            posted.append(event.type)
                            if cancelInPress && event.type == .leftMouseDown {
                                withUnsafeCurrentTask { $0?.cancel() }
                            }
                        }, canRelease: { true }, skipped: { XCTFail("missing paired release") },
                            onDispatch: callbacks.dispatch, onPosted: callbacks.posted, uptime: { 20 })
                    }
                    XCTAssertFalse(cancelInPress)
                } catch is CancellationError {
                    XCTAssertTrue(cancelInPress)
                }
                XCTAssertTrue(posted.contains(.mouseMoved))
                XCTAssertEqual(posted.filter { pair.contains($0) }, cancelInPress ? pair : pair + pair)
                let transport = try XCTUnwrap(evidence.wire["transportEvidence"] as? [String: Any])
                XCTAssertEqual(transport["kind"] as? String, "posted")
                XCTAssertEqual(transport["submitted"] as? Int, cancelInPress ? 2 : 4)
                XCTAssertEqual(transport["expected"] as? Int, 4)
            }
            try await task.value
        }

        let evidence = NativeClickEvidence(target: [:])
        evidence.markCall("nativeAction")
        evidence.markReturned()
        let transport = try XCTUnwrap(evidence.wire["transportEvidence"] as? [String: Any])
        XCTAssertTrue(transport["submitted"] is NSNull)
        XCTAssertTrue(transport["expected"] is NSNull)
    }

    @MainActor func testExpiredDoubleClickStopsBeforeStartingAnotherReceiverQuery() async throws {
        enum Expiry { case firstRelease, rendererRefresh, editorLookup }
        let sequence = try addressedDoubleClick()
        for expiry in [Expiry.firstRelease, .rendererRefresh, .editorLookup] {
            var clock: TimeInterval = 20
            var posted = [CGEventType](), queries = [String]()
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: { receipt.dispatch = "unknown" },
                receipt: receipt, evidence: NativeClickEvidence(target: [:]))
            let refresh: NativePointerEvents.ReleasedHitCheck? = expiry == .editorLookup ? nil : { _, _ in
                queries.append("renderer")
                clock += 0.6
            }
            let editor: ((CGPoint) throws -> Bool)? = expiry == .editorLookup ? { _ in
                queries.append("editor")
                clock += 0.6
                return false
            } : nil
            do {
                try await sequence.deliver(check: { _, _ in queries.append("original") }, post: { event, _ in
                    posted.append(event.type)
                    if event.type == .leftMouseUp && expiry == .firstRelease { clock += 0.6 }
                }, canRelease: { true }, skipped: { XCTFail("missing first release") }, onDispatch: callbacks.dispatch,
                    onPosted: callbacks.posted, refreshReleasedHit: refresh, validateSecondDown: editor, uptime: { clock })
                XCTFail("second press expired")
            } catch let error as DriverError {
                XCTAssertEqual(error.code, .inputUnavailable)
                receipt.recordFailure(error)
            }
            switch expiry {
            case .firstRelease: XCTAssertEqual(queries, ["original"])
            case .rendererRefresh: XCTAssertEqual(queries, ["original", "renderer"])
            case .editorLookup: XCTAssertEqual(queries, ["original", "editor"])
            }
            XCTAssertEqual(posted, [.leftMouseDown, .leftMouseUp])
            XCTAssertEqual(receipt.dispatch, "partial")
            XCTAssertEqual(receipt.acceptedCount, 1)
        }
    }

    @MainActor func testReleasedRendererHitIsRefreshedBeforeTheSecondPress() async throws {
        let sequence = try addressedDoubleClick()
        for coversOriginal in [true, false] {
            var cachedOriginal = true
            var posted = [CGEventType]()
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: { receipt.dispatch = "unknown" },
                receipt: receipt, evidence: NativeClickEvidence(target: [:]))
            do {
                try await sequence.deliver(check: { _, _ in
                    guard cachedOriginal else { throw DriverError("another control covers the point", code: .inputUnavailable) }
                }, post: { event, _ in posted.append(event.type) }, canRelease: { true },
                    skipped: { XCTFail("missing paired release") }, onDispatch: callbacks.dispatch, onPosted: callbacks.posted,
                    refreshReleasedHit: { deadline, _ in
                        XCTAssertEqual(posted, [.leftMouseDown, .leftMouseUp])
                        XCTAssertEqual(deadline, 20.5)
                        cachedOriginal = !coversOriginal
                    }, uptime: { 20 })
                XCTAssertFalse(coversOriginal)
            } catch let error as DriverError {
                XCTAssertTrue(coversOriginal)
                receipt.recordFailure(error)
                XCTAssertEqual(receipt.dispatch, "partial")
                XCTAssertNil(receipt.retryReason)
            }
            let pair = [CGEventType.leftMouseDown, .leftMouseUp]
            XCTAssertEqual(posted, coversOriginal ? pair : pair + pair)
        }
    }

    @MainActor func testUncalibratedDoubleClickChecksTheOriginalPointAfterALateRendererUpdate() async throws {
        let sequence = try addressedDoubleClick()
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        let pair: [CGEventType] = [.leftMouseDown, .leftMouseUp]
        for replacesOriginal in [true, false] {
            var clock: TimeInterval = 20
            var rendererUpdatedAt = TimeInterval.infinity
            var rejectedReplacement = false
            var posted = [CGEventType]()
            func receiver() -> String {
                replacesOriginal && clock >= rendererUpdatedAt ? "cover" : "original"
            }
            let query = NativeChromiumHitRefresh<String>(
                point: CGPoint(x: 24, y: 36), frame: frame, window: frame, same: ==,
                hit: { _ in receiver() }, bounds: { _ in frame },
                now: { clock }, pause: { clock += Double($0) / 1_000 })
            do {
                try await sequence.deliver(check: { _, _ in
                    clock += 0.010
                    guard receiver() == "original" else {
                        rejectedReplacement = true
                        throw DriverError("another control covers the point", code: .inputUnavailable)
                    }
                }, post: { event, _ in
                    posted.append(event.type)
                    if posted == pair { rendererUpdatedAt = clock + 0.430 }
                }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
                    refreshReleasedHit: { deadline, firstPressCheckDuration in
                        XCTAssertEqual(firstPressCheckDuration ?? -1, 0.010, accuracy: 0.0001)
                        _ = try await query.refresh(preferred: nil, deadline: deadline,
                            firstPressCheckDuration: firstPressCheckDuration)
                    }, uptime: { clock }, sleep: { duration in
                        let components = duration.components
                        clock += Double(components.seconds) + Double(components.attoseconds) / 1e18
                    })
                XCTAssertFalse(replacesOriginal)
            } catch let error as DriverError {
                XCTAssertTrue(replacesOriginal)
                XCTAssertEqual(error.code, .inputUnavailable)
            }
            XCTAssertEqual(rejectedReplacement, replacesOriginal)
            XCTAssertEqual(posted, replacesOriginal ? pair : pair + pair)
        }
    }

    @MainActor func testUncalibratedDoubleClickKeepsLegacyLeadTimeForSlowOrUnavailableFirstChecks() {
        let leadTime = NativeChromiumHitRefresh<String>.uncalibratedValidationLeadTime
        for duration in [nil, 0, -.infinity, .infinity, .nan, 0.030] as [TimeInterval?] {
            XCTAssertEqual(leadTime(duration), 0.067, accuracy: 0.0001)
        }
        XCTAssertEqual(leadTime(0.010), 0.040, accuracy: 0.0001)
        XCTAssertEqual(leadTime(0.020), 0.056, accuracy: 0.0001)
    }

    @MainActor func testUncalibratedDoubleClickKeepsAStableReceiverWhenOptionalProbesSlowDown() async throws {
        let sequence = try addressedDoubleClick()
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        let pair: [CGEventType] = [.leftMouseDown, .leftMouseUp]
        var clock: TimeInterval = 20
        var lateProbeCostStarts = TimeInterval.infinity
        var posted = [CGEventType]()
        let query = NativeChromiumHitRefresh<String>(
            point: CGPoint(x: 24, y: 36), frame: frame, window: frame, same: ==,
            hit: { _ in
                if clock >= lateProbeCostStarts { clock += 0.010 }
                return "original"
            }, bounds: { _ in frame }, now: { clock }, pause: { clock += Double($0) / 1_000 })
        try await sequence.deliver(check: { _, _ in
            clock += posted.isEmpty ? 0.010 : 0.021
        }, post: { event, _ in
            posted.append(event.type)
            if posted == pair { lateProbeCostStarts = clock + 0.380 }
        }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
            refreshReleasedHit: { deadline, firstPressCheckDuration in
                let result = try await query.refresh(preferred: nil, deadline: deadline,
                    firstPressCheckDuration: firstPressCheckDuration)
                XCTAssertEqual(result, .samePointRefresh)
            }, uptime: { clock }, sleep: { duration in
                let components = duration.components
                clock += Double(components.seconds) + Double(components.attoseconds) / 1e18
            })
        XCTAssertEqual(posted, pair + pair)
    }

    @MainActor func testChromiumDoubleClickWaitsForANewRendererHitWithinItsOriginalInterval() async throws {
        let point = CGPoint(x: 40, y: 30)
        var time = 0.0
        var cached = "original caption"
        var pending = cached
        var actual = cached
        var rendererAvailable = 0.0
        let cache = NativeChromiumHitRefresh<String>(
            point: point, frame: CGRect(x: 10, y: 10, width: 60, height: 40),
            window: CGRect(x: 0, y: 0, width: 130, height: 100), same: ==,
            hit: { p in pending = p == point ? actual : "page"; return cached },
            bounds: { $0 == "page" ? CGRect(x: 0, y: 0, width: 130, height: 100) : nil },
            now: { time }, pause: { milliseconds in
                time += Double(milliseconds) / 1000
                if time >= rendererAvailable { cached = pending }
            })
        let preferred = try await cache.calibrate()
        XCTAssertNotNil(preferred)
        actual = "new covering button"
        rendererAvailable = time + 0.260
        let outcome = try await cache.refresh(preferred: preferred, deadline: time + 0.45)
        XCTAssertEqual(outcome, .rendererHitChanged)
        XCTAssertEqual(cached, actual)
        rendererAvailable = time + 1
        let stalled = try await cache.refresh(preferred: preferred, deadline: time + 0.1)
        XCTAssertEqual(stalled, .intervalElapsed)
        let interval = time + 0.3
        let unmarked = try await cache.refresh(preferred: nil, deadline: interval)
        XCTAssertEqual(unmarked, .samePointRefresh)
        XCTAssertLessThan(time, interval)
    }

    @MainActor func testDoubleClickCanRefreshThroughAnOriginalCaptionThatMovedOffCenter() async throws {
        let point = CGPoint(x: 50, y: 40), frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        var caption = CGRect(x: 40, y: 37, width: 20, height: 6)
        var time = 0.0, responds = true, distinguishCenterReply = true
        var cached = "caption", pending = "caption"
        func bounds(_ node: String) -> CGRect { node == "caption" ? caption : frame }
        let cache = NativeChromiumHitRefresh<String>(
            point: point, frame: frame, window: frame, same: ==,
            hit: { at in
                pending = caption.contains(at) ? "caption" : "button"
                return bounds(cached).contains(at) ? cached : (distinguishCenterReply ? "document" : "button")
            }, bounds: bounds, now: { time }, pause: { ms in
                time += Double(ms) / 1000
                if responds { cached = pending }
            })
        let calibration = try await cache.calibrate()
        XCTAssertEqual(calibration?.nearHit, "button")
        caption.origin.x = 0
        var resolvedHit: String?
        let moved = try await cache.refresh(preferred: calibration, deadline: time + 0.40) { hit, source in
            XCTAssertEqual(source, .movedCaption)
            resolvedHit = hit
        }
        XCTAssertEqual(moved, .rendererHitChanged)
        XCTAssertEqual(cached, "button", "Leave the provider at the original business point")

        // A different AX client queries the edge before the final input check.
        cached = "edge cover"
        let hitForSecondPress = try resolvedHit ?? cache.hit(point)
        XCTAssertEqual(hitForSecondPress, "button")

        distinguishCenterReply = false
        let unmarked = try await cache.refresh(preferred: calibration, deadline: time + 0.40) { _, _ in
            XCTFail("An indistinguishable center reply cannot replace the final point check")
        }
        XCTAssertEqual(unmarked, .rendererHitChanged)
        responds = false
        let stalled = try await cache.refresh(preferred: calibration, deadline: time + 0.40)
        XCTAssertEqual(stalled, .intervalElapsed, "Movement alone cannot acknowledge a blocked renderer")
    }

    @MainActor func testMovedCaptionCanObserveAShortRendererReplyBetweenOrdinaryPolls() async throws {
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        let point = CGPoint(x: 50, y: 40), movedPoint = CGPoint(x: 10, y: 40)
        let caption = CGRect(x: 0, y: 37, width: 20, height: 6)
        var time = 0.0
        var firstDestinationRead: TimeInterval?
        let query = NativeChromiumHitRefresh<String>(
            point: point, frame: frame, window: frame, same: ==, hit: { at in
                time += 0.0001
                guard at == movedPoint else {
                    firstDestinationRead = nil
                    return "button"
                }
                guard let firstDestinationRead else {
                    firstDestinationRead = time
                    return "button"
                }
                // Another AX reader replaces this destination reply before the
                // ordinary 4 ms sample would see it.
                return (0.0002..<0.0007).contains(time - firstDestinationRead) ? "caption" : "button"
            }, bounds: { $0 == "caption" ? caption : frame },
            now: { time }, pause: { time += Double($0) / 1000 })
        let deadline = 0.15
        let outcome = try await query.refresh(
            preferred: .init(near: .init(x: 75, y: 40), nearHit: "button", centerHit: "caption"), deadline: deadline
        ) { _, _ in
            XCTFail("An unchanged center reply must still be checked at the frozen point")
        }
        XCTAssertEqual(outcome, .rendererHitChanged)
        XCTAssertLessThan(time, deadline)
    }

    @MainActor func testMovedCaptionAllowsTheRendererTimeToReturnToTheFrozenCenter() async throws {
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80), point = CGPoint(x: 50, y: 40)
        let movedCaption = CGRect(x: 0, y: 37, width: 20, height: 6)
        for (receiver, responds) in [("button", true), ("cover", true), ("button", false)] {
            var time = 0.0, cached = responds ? "button" : "geometry hit"
            var pending: (node: String, due: TimeInterval)?
            let query = NativeChromiumHitRefresh<String>(
                point: point, frame: frame, window: frame, same: ==, hit: { at in
                    time += 0.0001
                    if responds, let reply = pending, time >= reply.due {
                        cached = reply.node
                        pending = nil
                    }
                    let actual = at == point ? receiver : (movedCaption.contains(at) ? "caption" : "button")
                    if pending?.node != actual {
                        pending = (actual, time + (at == point ? 0.013 : 0.005))
                    }
                    if cached == "caption" && !movedCaption.contains(at) { return "geometry hit" }
                    return cached
                }, bounds: { $0 == "caption" ? movedCaption : frame },
                now: { time }, pause: { time += Double($0) / 1000 })
            var retained: String?
            let deadline = time + 0.40
            let outcome = try await query.refresh(
                preferred: .init(near: CGPoint(x: 75, y: 40), nearHit: "button", centerHit: "caption"),
                deadline: deadline
            ) { hit, source in
                XCTAssertEqual(source, .movedCaption)
                retained = hit
            }
            if responds {
                XCTAssertEqual(outcome, .rendererHitChanged)
                XCTAssertEqual(try retained ?? query.hit(point), receiver)
                if receiver == "button" { XCTAssertEqual(retained, receiver) }
                XCTAssertLessThan(time, deadline)
            } else {
                XCTAssertNil(retained)
                XCTAssertEqual(outcome, .intervalElapsed)
            }
        }
    }

    @MainActor func testChromiumCalibrationUsesAnAvailableMarkerInsideTheOriginalControl() async throws {
        let frame = CGRect(x: 20, y: 20, width: 80, height: 50)
        let window = CGRect(x: 0, y: 0, width: 160, height: 120)
        let center = CGPoint(x: frame.midX, y: frame.midY)
        let caption = frame.insetBy(dx: 33, dy: 20)
        var cached = "caption", pending = cached, time = 0.0
        func rect(_ node: String) -> CGRect { node == "caption" ? caption : node == "button" ? frame : window }
        let query = NativeChromiumHitRefresh<String>(
            point: center, frame: frame, window: window, same: ==, hit: { at in
                pending = caption.contains(at) ? "caption" : frame.contains(at) ? "button" : "page"
                return rect(cached).contains(at) ? cached : "page"
            }, bounds: rect, now: { time }, pause: { ms in time += Double(ms) / 1000; cached = pending })
        let calibration = try await query.calibrate()
        XCTAssertEqual(calibration?.nearHit, "button")
        XCTAssertEqual(calibration?.centerHit, "caption")
    }

    func testClippedButtonInteriorIsOnlyUsedAfterOrdinaryPointsMiss() throws {
        let bounds = CGRect(x: 20, y: 30, width: 260, height: 90)
        let candidates = NativeElementHitSelection.candidates(bounds: bounds, activationPoint: nil)
        let patches = [
            CGRect(x: 115, y: 30, width: 20, height: 90),
            CGRect(x: 20, y: 83, width: 260, height: 8),
            CGRect(x: 155, y: 37, width: 8, height: 8), // Neither centerline reaches this island.
            bounds
        ]
        for (index, patch) in patches.enumerated() {
            var points = [CGPoint]()
            let result: NativeElementHitSelection.Selection<Int>? = NativeElementHitSelection.select(
                candidates, canContinue: { _ in true }, interiorSearchBounds: bounds, query: { candidate in
                    points.append(candidate.point)
                    let relation: NativeElementHitEvidence.Relation = patch.contains(candidate.point) ? .target : .otherControl
                    return .init(evidence: .result(.success, relation: relation), hit: 1, foreground: false)
                })
            let chosen = try XCTUnwrap(result)
            if index == 2 {
                XCTAssertEqual(chosen.basis, .rejected)
            } else {
                XCTAssertEqual(chosen.basis, .exactHit)
                XCTAssertTrue(patch.contains(chosen.candidate.point))
            }
            if index == 3 { XCTAssertEqual(points.count, 1) }
            XCTAssertLessThanOrEqual(points.count, candidates.count + 12)
        }
    }

    @MainActor func testFirstPressUsesTheCurrentPointWhenAnotherAXReaderSeedsAnOverlappingHit() throws {
        let button = CGRect(x: 0, y: 0, width: 140, height: 70)
        let candidates = NativeElementHitSelection.candidates(bounds: button, activationPoint: nil)
        let center = CGPoint(x: button.midX, y: button.midY)
        for covered in [false, true] {
            var time = 0.0
            let selected: NativeElementHitSelection.Selection<String>? = NativeElementHitSelection.select(
                candidates, canContinue: { _ in true }, query: { candidate in
                    let actual = candidate.point == center && covered ? "cover" : "button"
                    let adjacent = covered ? "button" : "cover"
                    var reads = 0
                    let hit = NativeChromiumHitRefresh<String>.firstPressHit(
                        initial: adjacent, until: time + 0.05, same: ==, now: { time }, read: {
                            time += 0.0003
                            reads += 1
                            return reads < 3 ? adjacent : actual
                        })
                    return .init(evidence: .result(.success, relation: hit == "button" ? .target : .otherControl),
                                 hit: hit, foreground: true)
                })
            XCTAssertEqual(selected?.basis, .exactHit)
            XCTAssertEqual(selected?.candidate.point == center, !covered)
        }
    }

    @MainActor func testAnAlreadySelectedChromiumPointCanRecoverFromAnInconclusiveSample() {
        var reads = 0, time = 0.0
        let hit = NativeChromiumHitRefresh<String>.firstPressHit(
            initial: "neighbour", retryDisputed: true, until: 0.08, same: ==, now: { time }, read: {
                reads += 1
                time += 0.00015
                return reads < 49 && reads.isMultiple(of: 2) ? "neighbour" : "target"
            })
        XCTAssertEqual(hit, "target")
        XCTAssertLessThan(time, 0.08)
    }

    @MainActor func testReleasedChromiumHitRetainsTheCenterReplyWithAnotherAXReader() async throws {
        let point = CGPoint(x: 50, y: 40), frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        var time = 0.0, afterRelease = false, rendererResponds = true
        var cached = "caption", pending = "caption", reads = 0
        var center = "caption", edge = "cover"
        var alternating = false, intermittent = false, queriedNear = false, round = 0
        let query = NativeChromiumHitRefresh<String>(
            point: point, frame: frame, window: frame, same: ==,
            hit: { sample in
                time += 0.0002
                if !afterRelease {
                    pending = sample == point ? "caption" : "button"
                    return cached
                }
                if sample != point {
                    if !queriedNear { round += 1 }
                    queriedNear = true
                    reads = 0
                    return "document"
                }
                queriedNear = false
                reads += 1
                guard rendererResponds else { return "caption" }
                if reads == 2 { return "button" } // Delayed reply to the neighbour query.
                if reads <= 5 { return edge } // A concurrent reader at a different point.
                if intermittent, !round.isMultiple(of: 3) { return reads.isMultiple(of: 2) ? edge : center }
                return alternating && round.isMultiple(of: 2) ? edge : center
            }, bounds: { $0 == "caption" ? CGRect(x: 45, y: 36, width: 10, height: 8) : frame },
            now: { time }, pause: { ms in time += Double(ms) / 1000; cached = pending })
        let calibrated = try await query.calibrate()
        XCTAssertNotNil(calibrated)
        afterRelease = true
        for (atPoint, nearby) in [("cover", "caption"), ("caption", "cover")] {
            center = atPoint
            edge = nearby
            var observed: String?
            let outcome = try await query.refresh(preferred: calibrated, deadline: time + 0.3) { hit, source in
                XCTAssertEqual(source, .markedCenter)
                observed = hit
            }
            XCTAssertEqual(outcome, .rendererHitChanged)
            XCTAssertEqual(observed, atPoint)
        }
        intermittent = true
        var recovered: String?
        let available = try await query.refresh(preferred: calibrated, deadline: time + 0.3) { hit, source in
            XCTAssertEqual(source, .markedCenter)
            recovered = hit
        }
        XCTAssertEqual(available, .rendererHitChanged)
        XCTAssertEqual(recovered, center, "An inconclusive round between two matching center replies is recoverable")
        intermittent = false
        alternating = true
        let changing = try await query.refresh(preferred: calibrated, deadline: time + 0.3) { _, _ in
            XCTFail("Two different center replies cannot identify the second receiver")
        }
        XCTAssertEqual(changing, .intervalElapsed)
        rendererResponds = false
        let outcome = try await query.refresh(preferred: calibrated, deadline: time + 0.3) { _, _ in
            XCTFail("A stale caption cannot confirm a renderer response")
        }
        XCTAssertEqual(outcome, .intervalElapsed)
    }

    @MainActor func testReleasedChromiumHitDoesNotBeginAnotherAXReadAfterTheSystemDeadline() async throws {
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        let center = CGPoint(x: frame.midX, y: frame.midY)
        for overrun in [4, 8] {
            let deadline = 0.1
            var time = 0.0, lateReads = 0
            let query = NativeChromiumHitRefresh<String>(point: center, frame: frame, window: frame, same: ==,
                hit: { _ in
                    if time > deadline { lateReads += 1 }
                    return "button"
                }, bounds: { _ in frame }, now: { time }, pause: { ms in
                    time += ms == overrun ? 1 : Double(ms) / 1000
                })
            let result = try await query.refresh(preferred: nil, deadline: deadline)
            XCTAssertEqual(lateReads, 0)
            XCTAssertEqual(result, .intervalElapsed)
        }
    }

    @MainActor func testFlatButtonRefreshSeesAnInterceptorCreatedByTheFirstClick() async throws {
        var time = 0.0
        var cached = "original"
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80)
        let cache = NativeChromiumHitRefresh<String>(
            point: CGPoint(x: 50, y: 40), frame: frame, window: frame, same: ==,
            hit: { _ in cached }, bounds: { _ in frame }, now: { time }, pause: { ms in
                time += Double(ms) / 1000
                if time >= 0.260 { cached = "new interceptor" }
            })
        let deadline = 0.46
        _ = try await cache.refresh(preferred: nil, deadline: deadline)
        XCTAssertEqual(cached, "new interceptor")
        XCTAssertLessThan(time, deadline, "leave time for final validation and a legitimate second press")
    }

    @MainActor func testBeforeFirstPressAnInitialCoverCanYieldToTheRealHit() async throws {
        let frame = CGRect(x: 0, y: 0, width: 100, height: 80), point = CGPoint(x: 50, y: 40)
        let caption = CGRect(x: 40, y: 37, width: 20, height: 6)
        var time = 0.0, pending = "old cover", cached = "old cover"
        var currentOwner = "button"
        let query = NativeChromiumHitRefresh<String>(
            point: point, frame: frame, window: frame, same: ==,
            hit: { at in
                pending = at == point ? currentOwner + " caption" : currentOwner
                return cached.hasSuffix(" caption") && !caption.contains(at) ? "document" : cached
            }, bounds: { $0.hasSuffix(" caption") ? caption : frame }, now: { time }, pause: { ms in
                time += Double(ms) / 1000
                if time >= 0.11 { cached = pending }
            })
        // This models the first geometry sample while the renderer still has work queued.
        XCTAssertEqual(try query.hit(point), "old cover")
        let live = try await query.confirmInitialHit()
        XCTAssertEqual(live, "button caption")
        currentOwner = "cover"
        let stillCovered = try await query.confirmInitialHit()
        XCTAssertEqual(stillCovered, "cover caption")
    }

    func testButtonOwnsItsPassiveCaptionGroupButNotAnOverlayOrInteractiveChild() {
        let frame = CGRect(x: 10, y: 20, width: 80, height: 40)
        func matches(parent: String, passive: Bool, bounds: CGRect) -> Bool {
            NativeOwnedElementHit.matches("button", hit: "caption", frame: frame, same: ==,
                role: { $0 == "button" ? kAXButtonRole : kAXGroupRole },
                parent: { _ in parent }, inWindow: { _ in true }, passive: { _, _ in passive }, hitFrame: { _ in bounds })
        }
        let caption = frame.insetBy(dx: 2, dy: 2)
        XCTAssertTrue(matches(parent: "button", passive: true, bounds: caption))
        XCTAssertFalse(matches(parent: "sibling", passive: true, bounds: caption))
        XCTAssertFalse(matches(parent: "button", passive: false, bounds: caption))
        XCTAssertFalse(matches(parent: "button", passive: true, bounds: frame.offsetBy(dx: 20, dy: 0)))
    }

    func testEditableContentOwnsItsMouseHitWithoutAcceptingStepperOrDifferentEditor() {
        let frame = CGRect(x: 0, y: 0, width: 120, height: 26)
        func accepts(_ role: String, owner: String? = "field", plain: Bool = true,
                     action: Bool = false, target: String = kAXTextFieldRole) -> Bool {
            NativeOwnedElementHit.matches("field", hit: "content", frame: frame, click: plain ? .plain : .other, same: ==,
                role: { $0 == "field" ? target : role }, parent: { _ in nil }, inWindow: { _ in false },
                passive: { _, part in part == .editorContent && !action }, hitFrame: { _ in frame },
                editableOwner: { _ in owner })
        }
        XCTAssertTrue(accepts(kAXGroupRole))
        XCTAssertTrue(accepts(kAXStaticTextRole, target: kAXTextAreaRole))
        XCTAssertFalse(accepts(kAXIncrementorRole))
        XCTAssertFalse(accepts(kAXGroupRole, owner: "sibling"))
        XCTAssertFalse(accepts(kAXGroupRole, owner: nil))
        XCTAssertFalse(accepts(kAXGroupRole, action: true))
        XCTAssertFalse(accepts(kAXGroupRole, plain: false))
    }

    func testTogglePointerCanLandOnItsOwnWrappingWebLabel() {
        let bounds = CGRect(x: 10, y: 20, width: 80, height: 40)
        func matches(_ role: String, label: String? = "hit", parent: String = "hit",
                     hitRole: String = kAXGroupRole, sameWindow: Bool = true, plain: Bool = true) -> Bool {
            NativeOwnedElementHit.matches("control", hit: "hit", frame: bounds, click: plain ? .plain : .other, same: ==,
                role: { $0 == "control" ? role : hitRole }, parent: { _ in parent }, inWindow: { _ in sameWindow },
                passive: { _, _ in true }, hitFrame: { _ in bounds }, webControlLabel: { _ in sameWindow ? label : nil })
        }
        XCTAssertTrue(matches(kAXRadioButtonRole))
        XCTAssertTrue(matches(kAXCheckBoxRole))
        XCTAssertFalse(matches(kAXRadioButtonRole, label: "another"))
        XCTAssertFalse(matches(kAXRadioButtonRole, parent: "other container"))
        XCTAssertFalse(matches(kAXRadioButtonRole, label: nil))
        XCTAssertFalse(matches(kAXRadioButtonRole, hitRole: "AXLink"))
        XCTAssertFalse(matches(kAXCheckBoxRole, sameWindow: false))
        XCTAssertFalse(matches(kAXCheckBoxRole, plain: false))
    }

    func testTableRowCannotBorrowAPressOwnedByItsCell() {
        let roles = ["row": kAXRowRole, "cell": kAXCellRole, "table": kAXTableRole]
        let parents = ["cell": "row", "row": "table"]
        func matches(cellIsPassive: Bool) -> Bool {
            NativeOwnedElementHit.matches("row", hit: "cell", frame: .zero, same: ==, role: { roles[$0] },
                parent: { parents[$0] }, inWindow: { _ in true }, passive: { _, part in part == .directRowCell && cellIsPassive }, hitFrame: { _ in nil })
        }
        XCTAssertTrue(matches(cellIsPassive: true))
        XCTAssertFalse(matches(cellIsPassive: false))
    }

    func testButtonHitFollowsOnlyItsOwnPassivePresentation() {
        let frame = CGRect(x: 10, y: 20, width: 80, height: 40)
        func matches(_ owners: [String: String], wrapperRole: String = kAXGroupRole,
                     interactive: String? = nil, foreign: String? = nil) -> Bool {
            let roles = ["button": kAXButtonRole, "icon": kAXImageRole, "wrapper": wrapperRole]
            return NativeOwnedElementHit.matches("button", hit: "icon", frame: frame, same: ==,
                role: { roles[$0] }, parent: { owners[$0] }, inWindow: { $0 != foreign },
                passive: { object, _ in object != interactive }, hitFrame: { _ in frame.insetBy(dx: 2, dy: 2) })
        }
        let nested = ["icon": "wrapper", "wrapper": "button"]
        XCTAssertTrue(matches(["icon": "button"]))
        XCTAssertTrue(matches(nested))
        XCTAssertFalse(matches(nested, wrapperRole: "AXLink"))
        XCTAssertFalse(matches(nested, interactive: "wrapper"))
        XCTAssertFalse(matches(nested, interactive: "icon"))
        XCTAssertFalse(matches(nested, foreign: "wrapper"))
        XCTAssertFalse(matches(["icon": "wrapper", "wrapper": "icon"]))
    }

    @MainActor func testDoubleClickKeepsTimelyOriginalAndProvenEditorPairs() async throws {
        let sequence = try addressedDoubleClick()
        for handoff in [false, true] {
            var clock: TimeInterval = 5
            var endpoint = "cell"
            var endpoints = [String](), counts = [Int64](), numbers = [Int64](), windows = [Int64](), validations = 0
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let evidence = NativeClickEvidence(target: [:])
            let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: {
                if counts.isEmpty { clock += 2 } // The first dispatch guard is also outside the interval.
                receipt.dispatch = "unknown"
            }, receipt: receipt, evidence: evidence)
            let continueInEditor: ((CGPoint) throws -> Bool)? = handoff ? { _ in endpoint = "editor"; return true } : nil
            try await sequence.deliver(check: { _, _ in
                validations += 1
                if counts.isEmpty { clock += 10 } // Pre-press work is outside the interval.
            }, post: { event, _ in
                endpoints.append(endpoint)
                counts.append(event.getIntegerValueField(.mouseEventClickState))
                numbers.append(event.getIntegerValueField(.mouseEventNumber))
                windows.append(event.getIntegerValueField(CGEventField(rawValue: 51)!))
                if counts.count == 2 { clock += 0.5 } // Exactly at the system limit.
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: callbacks.dispatch,
                onPosted: callbacks.posted, validateSecondDown: continueInEditor, uptime: { clock })
            XCTAssertEqual(counts, [1, 1, 2, 2])
            XCTAssertEqual(numbers, [0, 0, 0, 0])
            XCTAssertEqual(windows, [827, 827, 827, 827])
            XCTAssertEqual(endpoints, ["cell", "cell", handoff ? "editor" : "cell", handoff ? "editor" : "cell"])
            XCTAssertEqual(validations, handoff ? 1 : 2)
            XCTAssertEqual(receipt.acceptedCount, 2)
            let transport = try XCTUnwrap(evidence.wire["transportEvidence"] as? [String: Any])
            XCTAssertEqual(transport["callEntered"] as? Bool, true)
            XCTAssertEqual(transport["callReturned"] as? Bool, true)
        }
    }

    @MainActor private func addressedDrag(
        from start: CGPoint, to end: CGPoint, capturedDrag: Bool = false
    ) throws -> NativePointerEvents {
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
            "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y], foreground: false)
        return try NativePointerEvents(request: request, from: start, to: end,
            viewport: CGSize(width: 100, height: 80), source: Input.source(), windowID: 827, positionBeforeGesture: false,
            capturedDrag: capturedDrag)
    }

    private enum NativeTargetFixture {
        static var element: [String: Any] { [
            "session": "s", "instance": "a", "rootWindow": "w", "surface": "window",
            "node": "node", "capture": NSNull(),
        ] }
    }

    @MainActor func testOnlyOriginalMovedDragElementsCanRefreshOnceBeforePress() throws {
        let window = AXUIElementCreateApplication(101)
        let grip = AXUIElementCreateApplication(102), dock = AXUIElementCreateApplication(103)
        let changed = DriverError("moved", code: .inputUnavailable)
        let blocked = DriverError("sheet", code: .blockedByModal)
        func endpoint(
            _ node: AXUIElement, _ x: CGFloat, id: CGWindowID = 827, owner: pid_t = 101,
            offset: CGFloat = 0, issue: Error? = nil
        ) -> NativeAddressedDrag.Endpoint {
            let mapping = WindowGeometry.WindowMapping(id: id, pid: owner,
                frame: CGRect(x: offset, y: 0, width: 640, height: 480), title: nil, width: 640, height: 480)
            let element = NativeElementPointerUnit(application: .current, window: window, element: node)
            return .init(point: CGPoint(x: x, y: 240), mapping: mapping, unit: element,
                         bounds: CGRect(x: x - 8, y: 232, width: 16, height: 16), recheck: {
                             if let issue { throw issue }
                         })
        }
        let start = endpoint(grip, 120), end = endpoint(dock, 440)
        let moved = endpoint(grip, 120, issue: changed)
        for (from, to, canRefresh) in [
            (start, end, true), (moved, end, false), (endpoint(grip, 120, issue: blocked), end, true),
        ] {
            do {
                let result = try NativeAddressedDrag.positioned(from: from, to: to, canRefresh: canRefresh) {
                    XCTFail("unexpected second sample")
                    return (start, end)
                }
                XCTAssertNil(result)
                XCTAssertTrue(canRefresh)
            } catch let error as DriverError {
                XCTAssertEqual(error.code, canRefresh ? .blockedByModal : .inputUnavailable)
            }
        }
        let local = endpoint(grip, 216), shifted = endpoint(grip, 216, offset: 96)
        let shiftedEnd = endpoint(dock, 536, offset: 96)
        let movedEnd = endpoint(dock, 536)
        var differentHitOnly = local
        differentHitOnly.bounds = start.bounds
        for (from, to, accepted) in [
            (local, end, true), (shifted, shiftedEnd, true),
            (start, end, false), (endpoint(dock, 216), end, false),
            (differentHitOnly, movedEnd, false),
            (endpoint(grip, 216, id: 828), endpoint(dock, 440, id: 828), false),
            (endpoint(grip, 216, owner: 202), endpoint(dock, 440, owner: 202), false),
            (shifted, end, false), (local, endpoint(dock, 216), false),
            (endpoint(grip, 216, issue: changed), end, false),
        ] {
            var samples = 0
            do {
                let result = try NativeAddressedDrag.positioned(from: moved, to: end, canRefresh: true) {
                    samples += 1
                    return (from, to)
                }
                XCTAssertTrue(accepted)
                XCTAssertEqual(result?.start, from.point)
                XCTAssertEqual(result?.end, to.point)
            } catch {
                XCTAssertFalse(accepted, String(describing: error))
            }
            XCTAssertEqual(samples, 1)
        }
        let oldEnd = endpoint(dock, 440, issue: ObservationChanged("dock moved"))
        let updated = try NativeAddressedDrag.positioned(from: start, to: oldEnd, canRefresh: true) {
            (start, movedEnd)
        }
        XCTAssertEqual(updated?.start, start.point)
        XCTAssertEqual(updated?.end, movedEnd.point)
    }

    @MainActor func testOriginalMixedDragUsesTheMovedFrameOfTheSameCapturedPixel() throws {
        let window = AXUIElementCreateApplication(101), grip = AXUIElementCreateApplication(102)
        let element = NativeElementPointerUnit(application: .current, window: window, element: grip)
        typealias Endpoint = NativeAddressedDrag.Endpoint
        func mapping(_ x: CGFloat, owner: pid_t = 101, width: CGFloat = 640) -> WindowGeometry.WindowMapping {
            .init(id: 827, pid: owner, frame: CGRect(x: x, y: -32, width: width, height: 480),
                  title: nil, width: 1280, height: 720)
        }
        func node(_ x: CGFloat, shifted: Bool, changed: Bool = false) -> Endpoint {
            .init(point: CGPoint(x: x, y: 202), mapping: mapping(shifted ? -96 : -192), unit: element,
                  bounds: CGRect(x: x - 8, y: 194, width: 16, height: 16), recheck: {
                      if changed { throw ObservationChanged("hover moved original member") }
                  })
        }
        let source = node(-72, shifted: false, changed: true)
        let pixel = CGPoint(x: 881, y: 361)
        func image(_ x: CGFloat, width: CGFloat = 640, owner: pid_t = 101, dx: CGFloat = 0) throws -> Endpoint {
            let plan = NativeCapturedPointerPlan(mapping: mapping(x, owner: owner, width: width))
            let current = CGPoint(x: pixel.x + dx, y: pixel.y)
            return Endpoint(point: try plan.point(current), mapping: plan.mapping, unit: nil, pixel: current)
        }
        let original = try image(-192), moved = try image(-96)
        let same = node(24, shifted: false), updated = node(24, shifted: true)
        for (member, picture, accepted) in [
            (same, original, true), (updated, moved, true), (updated, original, false),
            (updated, try image(-96, width: 720), false), (updated, try image(-96, owner: 202), false),
            (updated, try image(-96, dx: 1), false),
        ] {
            for fromImage in [true, false] {
                var samples = 0
                do {
                    let position = try NativeAddressedDrag.positioned(
                        from: fromImage ? original : source, to: fromImage ? source : original, canRefresh: true
                    ) {
                        samples += 1
                        return fromImage ? (picture, member) : (member, picture)
                    }
                    XCTAssertTrue(accepted)
                    XCTAssertEqual(position?.start, fromImage ? picture.point : member.point)
                    XCTAssertEqual(position?.end, fromImage ? member.point : picture.point)
                } catch {
                    XCTAssertFalse(accepted, String(describing: error))
                }
                XCTAssertEqual(samples, 1)
            }
        }
        let stale = DriverError("the original document was replaced", code: .staleTarget)
        XCTAssertThrowsError(try NativeAddressedDrag.positioned(from: source, to: original, canRefresh: true) {
            throw stale
        }) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        XCTAssertThrowsError(try NativeAddressedDrag.positioned(from: source, to: original, canRefresh: false) {
            XCTFail("a remote receiver cannot be resampled")
            return (updated, moved)
        })
    }

    @MainActor func testChangedElementDragRebuildsOnlyTheUnsentPressAndPath() async throws {
        let source = NativeTargetFixture.element
        var destination = source
        destination["node"] = "dock"
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
            "from": ["element": source], "to": ["element": destination],
        ], foreground: false)
        let size = CGSize(width: 680, height: 432)
        let original = CGPoint(x: 121, y: 240), moved = CGPoint(x: 217, y: 180)
        let end = CGPoint(x: 401, y: 240)
        func sequence(_ from: CGPoint, _ to: CGPoint, window: CGWindowID = 827) throws -> NativePointerEvents {
            try NativePointerEvents(request: intent, from: from, to: to, viewport: size,
                                    source: Input.source(), windowID: window)
        }
        enum Change { case source, window, stable, longer, lost, blocked, otherWindow }
        for change in [Change.source, .window, .stable, .longer, .lost, .blocked, .otherWindow] {
            let first = try sequence(original, end)
            let start = change == .stable ? original : moved
            let stop = change == .window ? CGPoint(x: 497, y: 180)
                : change == .longer ? CGPoint(x: 624, y: 397) : end
            var events = [CGEventType](), points = [CGPoint](), checks = [CGPoint]()
            var dx: Int64 = 0, dy: Int64 = 0, adjustments = 0, completed = 0
            let fails = change == .lost || change == .blocked || change == .otherWindow
            do {
                try await first.deliver(check: { at, held in
                    if !held { checks.append(at) }
                    if adjustments > 0, change == .blocked {
                        throw DriverError("new sheet", code: .blockedByModal)
                    }
                }, post: { event, point in
                    events.append(event.type)
                    points.append(point)
                    dx += event.getIntegerValueField(.mouseEventDeltaX)
                    dy += event.getIntegerValueField(.mouseEventDeltaY)
                }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
                willPostPointerPreparation: { _ in }, recheckAddressedDrag: {
                    XCTAssertEqual(events, [.mouseMoved])
                    adjustments += 1
                    if change == .lost { throw ObservationChanged("the original drag source disappeared") }
                    return change == .stable ? nil : try sequence(start, stop, window: change == .otherWindow ? 828 : 827)
                }, onPairedGestureDelivered: { completed += 1 }, sleep: { _ in })
                XCTAssertFalse(fails)
            } catch is ObservationChanged {
                XCTAssertEqual(change, .lost)
            } catch let error as DriverError {
                XCTAssertTrue(change == .blocked || change == .otherWindow)
                XCTAssertEqual(error.code, change == .blocked ? .blockedByModal : .staleTarget)
            }
            XCTAssertEqual(adjustments, 1)
            XCTAssertEqual(completed, fails ? 0 : 1)
            XCTAssertEqual(points.first, original)
            if fails {
                XCTAssertEqual(events.count, 1)
                continue
            }
            XCTAssertEqual(checks, [original, start])
            XCTAssertEqual(Array(events.prefix(3)), [.mouseMoved, .leftMouseDown, .leftMouseDragged])
            XCTAssertEqual(events.filter { $0 == .mouseMoved }.count, 1)
            XCTAssertEqual(events.filter { $0 == .leftMouseDown }.count, 1)
            XCTAssertEqual(events.filter { $0 == .leftMouseUp }.count, 1)
            XCTAssertEqual(events.last, .leftMouseUp)
            XCTAssertEqual(Array(points.dropFirst().prefix(2)), [start, start])
            XCTAssertEqual(points.last, stop)
            XCTAssertEqual(dx, Int64(stop.x - start.x))
            XCTAssertEqual(dy, Int64(stop.y - start.y))
            XCTAssertEqual(events.count, try sequence(start, stop).items.count)
        }
    }

    func testAddressedDragDecodesElementAndPixelEndpoints() throws {
        let binding = NativeTargetFixture.element
        let endpoints: [String: Any] = ["from": ["element": binding], "to": ["x": 62, "y": 35]]
        let intent = try NativePointerIntent(
            unit: "pointer_sequence", kind: "drag", parameters: endpoints, foreground: false)
        XCTAssertEqual(intent.kind, .drag)
        XCTAssertNil(intent.start)
        XCTAssertNil(intent.end)
        guard let drag = intent.addressedDrag, case .element(let element) = drag.from, case .pixel(let pixel) = drag.to else {
            return XCTFail("The drag endpoint kinds were lost")
        }
        XCTAssertEqual(element.node, "node")
        XCTAssertEqual(pixel, CGPoint(x: 62, y: 35))
        XCTAssertThrowsError(try NativePointerIntent(
            unit: "pointer_sequence", kind: "drag", parameters: endpoints, foreground: false, screen: true))
        XCTAssertThrowsError(try NativePointerIntent(
            unit: "pointer_sequence", kind: "drag", parameters: ["from": ["x": 12, "y": 12], "to": ["x": 62, "y": 35]],
            foreground: false))
    }

    @MainActor func testElementDragBorrowsOnlyTheBindingsFromItsCurrentCheck() throws {
        let element = ["element": NativeTargetFixture.element]
        var destination = NativeTargetFixture.element
        destination["node"] = "dock"
        let dock = ["element": destination]
        let pixel = ["x": 62, "y": 35]
        let window = AXUIElementCreateApplication(601)
        for (from, to, nodes) in [(element as Any, dock as Any, ["node", "dock"]),
                                  (pixel, dock, ["dock"]), (element, pixel, ["node"])] {
            let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag",
                parameters: ["from": from, "to": to], foreground: false)
            let drag = try XCTUnwrap(intent.addressedDrag)
            var calls = [String](), modal: String?, needsLive = false
            func sample(_ wire: [String: Any]) throws -> NativeInputBinding {
                let node = try XCTUnwrap(wire["node"] as? String)
                calls.append(node)
                if needsLive { return .init(wire: wire, blocked: [], node: node) }
                return .init(.init(wire: wire, application: .current, window: window, menuRoot: nil,
                                   blocked: modal == node ? ["sheet"] : []))
            }
            func construct() throws -> [String] {
                let pair = try NativeAddressedDrag.checkEndpoints(of: drag, input: sample)
                return try [pair.from, pair.to].compactMap { target in
                    guard let target else { return nil }
                    let scope = try target.resolve { wire in
                        calls.append(try XCTUnwrap(wire["node"] as? String))
                        return .init(wire: wire, application: .current, window: window, menuRoot: nil, blocked: [])
                    }
                    return try XCTUnwrap(scope.wire["node"] as? String)
                }
            }
            XCTAssertEqual(try construct(), nodes)
            XCTAssertEqual(calls, nodes)
            calls.removeAll()
            needsLive = true
            XCTAssertEqual(try construct(), nodes)
            XCTAssertEqual(calls, nodes + nodes)
            calls.removeAll()
            needsLive = false
            modal = nodes.last
            XCTAssertThrowsError(try construct()) {
                XCTAssertEqual(($0 as? DriverError)?.code, .blockedByModal)
            }
            XCTAssertEqual(calls, nodes)
        }
    }

    @MainActor func testElementDragStopsAtNewSheetAndKeepsImageChecksIndependent() async throws {
        enum Change: CaseIterable { case sheet, sibling, unobserved, mixed }
        let from = CGPoint(x: 42, y: 20), to = CGPoint(x: 90, y: 20)
        for change in Change.allCases {
            var destination = NativeTargetFixture.element
            destination["node"] = "dock"
            destination["rootWindow"] = "alias"
            let target: [String: Any] = change == .mixed ? ["x": 90, "y": 20] : ["element": destination]
            let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
                "from": ["element": NativeTargetFixture.element], "to": target,
            ], foreground: false)
            let drag = try XCTUnwrap(intent.addressedDrag)
            let sequence = try NativePointerEvents(
                request: intent, from: from, to: to, viewport: CGSize(width: 200, height: 120),
                source: Input.source(), windowID: 31, positionBeforeGesture: true)
            var epoch: UInt64 = 0
            var observed = 0, reads = 0, captures = 0, lifetime = 0
            let held = NativeAddressedDrag.heldCheck(for: drag, observed: { scope in
                observed += 1
                XCTAssertEqual(scope, .init(session: "s", instance: "a", rootWindow: "w", surface: "window"))
                return NativeScopeResolver.heldDragBoundary(
                    sample: { change == .unobserved ? nil : ("owner", epoch) },
                    blockers: { reads += 1; return change == .sheet ? ["sheet"] : [] })
            }, checkCapture: {
                captures += 1
                if epoch > 0 { throw DriverError("image blocked", code: .blockedByModal) }
            }, checkOperation: { lifetime += 1 })
            var moves = [CGPoint](), releases = [CGPoint](), presses = [CGPoint]()
            var failure: FailureCode?
            do {
                try await sequence.deliver(
                    check: { _, down in if down { try held() } },
                    post: { event, point in
                        if event.type == .leftMouseDown { presses.append(point) }
                        if event.type == .leftMouseUp { releases.append(point) }
                        if event.type == .leftMouseDragged {
                            moves.append(point)
                            if moves.count == 3 { epoch += 1 }
                        }
                    }, canRelease: { true }, skipped: { XCTFail("A held press needs one release") },
                    onDispatch: {}, onPosted: {}, sleep: { _ in })
            } catch let error as DriverError { failure = error.code }
            let blocked = change == .sheet || change == .mixed
            XCTAssertEqual(failure, blocked ? .blockedByModal : nil)
            XCTAssertEqual(presses, [from])
            XCTAssertEqual(moves.count, blocked ? 3 : 9)
            XCTAssertEqual(releases, [try XCTUnwrap(moves.last)])
            XCTAssertEqual(observed, change == .mixed ? 0 : 1)
            XCTAssertEqual(reads, change == .sheet || change == .sibling ? 1 : 0)
            XCTAssertEqual(captures, change == .mixed ? 4 : 0)
            XCTAssertEqual(lifetime, change == .mixed ? 0 : moves.count)
        }
    }

    @MainActor func testAddressedDragKeepsElementProofAndImagePixelsInOneWindow() throws {
        let source = NativeTargetFixture.element
        var destination = source
        destination["instance"] = "another-root-selection"
        destination["rootWindow"] = "alias"
        destination["node"] = "destination"
        let endpoints = try NativePointerIntent.AddressedDrag(
            ["from": ["element": source], "to": ["element": destination]])
        XCTAssertFalse(endpoints.usesImage)
        XCTAssertNoThrow(try NativeAddressedDrag.validateBinding(endpoints, primary: source))
        destination["session"] = "another-session"
        let foreign = try NativePointerIntent.AddressedDrag(
            ["from": ["element": source], "to": ["element": destination]])
        XCTAssertThrowsError(try NativeAddressedDrag.validateBinding(foreign, primary: source))

        let original = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 800, height: 600)
        let translated = WindowGeometry.WindowMapping(id: original.id, pid: original.pid,
            frame: original.frame.offsetBy(dx: 25, dy: 12), title: nil, width: 400, height: 300)
        let image = try NativeCapturedPointerPlan.resolve(original: original, current: translated)
        let elementPoint = CGPoint(x: 91, y: 74)
        let pixelPoint = try image.point(CGPoint(x: 80, y: 100))
        XCTAssertEqual(pixelPoint, CGPoint(x: 105, y: 92))
        XCTAssertNoThrow(try NativeAddressedDrag.requireSameWindow(
            translated, image.mapping, source: elementPoint, destination: pixelPoint))
        XCTAssertNoThrow(try NativeAddressedDrag.requireSameWindow(
            image.mapping, translated, source: pixelPoint, destination: elementPoint))
        XCTAssertThrowsError(try NativeAddressedDrag.requireSameWindow(
            original, image.mapping, source: elementPoint, destination: pixelPoint))
        let sibling = WindowGeometry.WindowMapping(id: 12, pid: original.pid,
            frame: translated.frame, title: nil, width: 400, height: 300)
        XCTAssertThrowsError(try NativeAddressedDrag.requireSameWindow(
            translated, sibling, source: elementPoint, destination: pixelPoint))
    }

    @MainActor func testElementDragUsesTheOriginalWindowTrackingBeforeOnePairedGesture() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let window: CGWindowID = 827
        let tag = 61
        var destination = NativeTargetFixture.element
        destination["node"] = "destination"
        let intent = try NativePointerIntent(
            unit: "pointer_sequence", kind: "drag", parameters: [
                "from": ["element": NativeTargetFixture.element], "to": ["element": destination],
            ], foreground: false, element: true)
        XCTAssertTrue(intent.bindsDragToWindow(hasCapture: false))
        let sequence = try NativePointerEvents(
            request: intent, from: start, to: end, viewport: CGSize(width: 100, height: 80),
            source: Input.source(), windowID: window, positionBeforeGesture: false)
        func trackingEvent(_ type: NSEvent.EventType, at point: CGPoint) throws -> CGEvent {
            try XCTUnwrap(NSEvent.enterExitEvent(
                with: type, location: point, modifierFlags: [], timestamp: 0, windowNumber: Int(window),
                context: nil, eventNumber: 0, trackingNumber: tag, userData: nil)?.cgEvent)
        }
        let entered = try trackingEvent(.mouseEntered, at: start)
        let exited = try trackingEvent(.mouseExited, at: end)
        for knownRegion in [true, false] {
            var events = [(type: CGEventType, point: CGPoint)]()
            var registrationWaits = 0
            try await sequence.deliver(
                check: { _, _ in }, post: { event, point in events.append((event.type, point)) },
                canRelease: { true }, skipped: { XCTFail("the paired release must be sent") }, onDispatch: {}, onPosted: {},
                beginTracking: { _ in
                    guard knownRegion else { return nil }
                    XCTAssertEqual(NSEvent(cgEvent: entered)?.windowNumber, Int(window))
                    XCTAssertEqual(NSEvent(cgEvent: entered)?.trackingNumber, tag)
                    events.append((entered.type, start))
                    return .init(awaitRegistration: {
                        XCTAssertEqual(events.map(\.type), [entered.type])
                        registrationWaits += 1
                    }, finish: { point in
                        XCTAssertEqual(NSEvent(cgEvent: exited)?.windowNumber, Int(window))
                        XCTAssertEqual(NSEvent(cgEvent: exited)?.trackingNumber, tag)
                        events.append((exited.type, point))
                        return true
                    })
                })
            let gesture = events.filter { $0.type != entered.type && $0.type != exited.type }
            XCTAssertEqual(gesture.prefix(2).map(\.type), [.mouseMoved, .leftMouseDown])
            XCTAssertEqual(gesture.filter { $0.type == .leftMouseDown }.map(\.point), [start])
            XCTAssertEqual(gesture.filter { $0.type == .leftMouseUp }.map(\.point), [end])
            XCTAssertEqual(gesture.filter { $0.type == .leftMouseDragged }.last?.point, end)
            let tracking = events.filter { $0.type == entered.type || $0.type == exited.type }
            XCTAssertEqual(tracking.map(\.type.rawValue), knownRegion ? [entered.type.rawValue, exited.type.rawValue] : [])
            XCTAssertEqual(events.first?.type, knownRegion ? entered.type : .mouseMoved)
            XCTAssertEqual(events.last?.type, knownRegion ? exited.type : .leftMouseUp)
            XCTAssertEqual(events.last?.point, end)
            XCTAssertEqual(registrationWaits, knownRegion ? 1 : 0)
        }
    }

    @MainActor func testAddressedDragReservesItsTrajectoryBeforeOptionalTrackingWait() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 72, y: 42)
        let sequence = try addressedDrag(from: start, to: end, capturedDrag: true)
        let trajectory = Double(sequence.items.reduce(0) { $0 + $1.delayMs }) / 1_000
        for extraTime in [0.020, 0.250, 0] {
            let deadline = 10 + trajectory + extraTime
            var now = 10.0
            var trackingWait: TimeInterval?
            var trackingExit: CGPoint?
            var packets: [(CGEventType, CGPoint)] = []
            try await RequestDiagnostics.$deadline.withValue(deadline) {
                try await sequence.deliver(
                    check: { _, _ in
                        if now > deadline + 0.000_001 { throw RequestDeadlineExceeded() }
                    },
                    post: { packets.append(($0.type, $1)) }, canRelease: { true },
                    skipped: { XCTFail("unexpected incomplete pairing") }, onDispatch: {}, onPosted: {},
                    beginTracking: { registrationDeadline in
                        .init(awaitRegistration: {
                            let wait = min(0.120, registrationDeadline - now)
                            trackingWait = wait
                            now += wait
                        }, finish: { point in
                            trackingExit = point
                            return true
                        })
                    },
                    uptime: { now }, sleep: { delay in
                        let parts = delay.components
                        now += Double(parts.seconds) + Double(parts.attoseconds) / 1e18
                    })
            }
            if extraTime > 0 {
                XCTAssertEqual(try XCTUnwrap(trackingWait), min(extraTime, 0.120), accuracy: 0.000_001)
                XCTAssertEqual(trackingExit, end)
            } else {
                XCTAssertNil(trackingWait)
                XCTAssertNil(trackingExit)
            }
            XCTAssertEqual(packets.filter { $0.0 == .leftMouseDown }.map(\.1), [start])
            XCTAssertEqual(packets.filter { $0.0 == .leftMouseDragged }.last?.1, end)
            XCTAssertEqual(packets.filter { $0.0 == .leftMouseUp }.map(\.1), [end])
            XCTAssertLessThanOrEqual(now, deadline + 0.000_001)
        }
    }

    @MainActor func testAddressedDragPositionsThePointerBeforePressingTheHandle() throws {
        let start = CGPoint(x: 24, y: 36)
        let sequence = try addressedDrag(from: start, to: CGPoint(x: 92, y: 42))
        let position = try XCTUnwrap(sequence.items.first?.event)
        XCTAssertEqual(position.type, .mouseMoved)
        XCTAssertEqual(sequence.items[0].point, start)
        XCTAssertNil(sequence.items[0].release)
        XCTAssertEqual(position.getIntegerValueField(.mouseEventClickState), 0)
        XCTAssertEqual(position.getIntegerValueField(.mouseEventNumber), 0)
        XCTAssertEqual(position.getDoubleValueField(.mouseEventPressure), 0)
        XCTAssertTrue(position.flags.isEmpty)
        let firstPress = try XCTUnwrap(sequence.items.dropFirst().first)
        XCTAssertEqual(firstPress.event?.type, .leftMouseDown)
        XCTAssertEqual(firstPress.point, start)
        XCTAssertGreaterThan(firstPress.delayMs, 0)
    }

    @MainActor func testAddressedDragRetainsItsWindowWithoutAnExplicitMouseEventNumber() throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let addressed = try addressedDrag(from: start, to: end)
        let packets = addressed.items.flatMap { [$0.event, $0.release].compactMap { $0 } }
        XCTAssertTrue(packets.contains { $0.type == .leftMouseDragged })
        XCTAssertTrue(packets.allSatisfy { $0.getIntegerValueField(.mouseEventNumber) == 0 })
        XCTAssertTrue(packets.allSatisfy { $0.getIntegerValueField(CGEventField(rawValue: 51)!) == 827 })

        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
            "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y], foreground: false)
        let global = try NativePointerEvents(request: intent, from: start, to: end,
            viewport: CGSize(width: 100, height: 80), source: Input.source())
        let down = try XCTUnwrap(global.items.first { $0.event?.type == .leftMouseDown })
        let number = try XCTUnwrap(down.event).getIntegerValueField(.mouseEventNumber)
        XCTAssertGreaterThan(number, 0)
        XCTAssertEqual(down.release?.getIntegerValueField(.mouseEventNumber), number)
    }

    @MainActor func testInterruptedDragPositioningDoesNotPressOrRelease() async throws {
        let start = CGPoint(x: 24, y: 36)
        let sequence = try addressedDrag(from: start, to: CGPoint(x: 92, y: 42))
        let intent = try NativeIntent(["kind": "drag", "parameters": [:]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
            release: {}, cancelActive: {})
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var posted = [CGEventType]()
        do {
            try await sequence.deliver(check: { _, _ in
                if !posted.isEmpty { throw DriverError("receiver changed after hover", code: .inputUnavailable) }
            }, post: { event, _ in
                posted.append(event.type)
                XCTAssertEqual(NativeInputActivity.stage, .preparation)
            },
                canRelease: { true }, skipped: { XCTFail("a press was never posted") },
                onDispatch: { receipt.dispatch = "unknown"; operation.recordInputDispatch() },
                onPosted: receipt.recordAccepted, willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
            XCTFail("the original receiver changed during positioning")
        } catch let error as DriverError {
            BuildNativeFailureReceiptPass.run(error, kind: "pointer_sequence", foreground: false, id: "drag",
                op: operation, receipt: receipt)
        }
        XCTAssertEqual(posted, [.mouseMoved])
        XCTAssertEqual(receipt.preparation, ["window-directed hover"])
        XCTAssertNil(receipt.retryReason)
        XCTAssertFalse(operation.inputStarted)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertEqual(receipt.acceptedCount, 0)
    }

    @MainActor func testInterruptedDirectedDragTrackingEntryDoesNotStartRequestedInput() async throws {
        let start = CGPoint(x: 24, y: 36)
        let sequence = try addressedDrag(from: start, to: CGPoint(x: 92, y: 42))
        let entry = try XCTUnwrap(NSEvent.enterExitEvent(
            with: .mouseEntered, location: start, modifierFlags: [], timestamp: 0, windowNumber: 827,
            context: nil, eventNumber: 0, trackingNumber: 0, userData: nil)?.cgEvent)
        let intent = try NativeIntent(["kind": "drag", "parameters": [:]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
            release: {}, cancelActive: {})
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var posted = [CGEventType]()
        do {
            try await sequence.deliver(entry: entry, check: { _, _ in
                if !posted.isEmpty { throw DriverError("receiver changed after tracking entry", code: .inputUnavailable) }
            }, post: { event, _ in
                posted.append(event.type)
                XCTAssertEqual(NativeInputActivity.stage, .preparation)
            }, canRelease: { true }, skipped: { XCTFail("a press was never posted") }, onDispatch: {
                receipt.dispatch = "unknown"
                operation.recordInputDispatch()
            }, onPosted: receipt.recordAccepted, willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
            XCTFail("the original receiver changed after tracking entry")
        } catch let error as DriverError {
            BuildNativeFailureReceiptPass.run(error, kind: "pointer_sequence", foreground: false, id: "drag",
                op: operation, receipt: receipt)
        }
        XCTAssertEqual(posted, [entry.type])
        XCTAssertEqual(receipt.preparation, ["window-directed tracking entry"])
        XCTAssertTrue(receipt.nonRepeatablePreparation)
        XCTAssertNil(receipt.retryReason)
        XCTAssertFalse(operation.inputStarted)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertEqual(receipt.acceptedCount, 0)
    }

    @MainActor func testCancellationWhilePositionedLeavesDragUnstarted() async throws {
        let sequence = try addressedDrag(from: CGPoint(x: 24, y: 36), to: CGPoint(x: 92, y: 42))
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var posted = [CGEventType]()
        let task = Task { @MainActor in
            try await sequence.deliver(check: { _, _ in }, post: { event, _ in
                posted.append(event.type)
                withUnsafeCurrentTask { $0?.cancel() }
            }, canRelease: { true }, skipped: { XCTFail("a press was never posted") },
                onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
                willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
        }
        do {
            try await task.value
            XCTFail("cancellation should stop before the press")
        } catch is CancellationError { receipt.recordFailure(CancellationError()) }
        XCTAssertEqual(posted, [.mouseMoved])
        XCTAssertEqual(receipt.preparation, ["window-directed hover"])
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertEqual(receipt.acceptedCount, 0)
    }

    @MainActor func testAbortedAddressedDragReleasesOnceAtLastDeliveredPoint() async throws {
        enum Stop: Error { case tracking }
        let start = CGPoint(x: 24, y: 36)
        let sequence = try addressedDrag(from: start, to: CGPoint(x: 92, y: 42))
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var posted = [CGEventType](), points = [CGPoint]()
        do {
            try await sequence.deliver(check: { _, held in if held { throw Stop.tracking } },
                post: { event, point in posted.append(event.type); points.append(point) },
                canRelease: { true }, skipped: { XCTFail("missing paired release") },
                onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted)
            XCTFail("tracking change did not stop the drag")
        } catch Stop.tracking { receipt.recordFailure(Stop.tracking) }
        XCTAssertEqual(posted, [.mouseMoved, .leftMouseDown, .leftMouseUp])
        XCTAssertEqual(receipt.dispatch, "partial")
        XCTAssertEqual(receipt.acceptedCount, 1)
        XCTAssertEqual(points, [start, start, start])
    }

    @MainActor func testRejectedDragStepReleasesAtThePreviousPostedPoint() async throws {
        enum Stop: Error { case beforePosting }
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        var moved: CGPoint?, released = [CGPoint]()
        do {
            try await sequence.deliver(check: { _, _ in }, post: { event, point in
                if event.type == .leftMouseDragged, point != start { moved = point }
                if event.type == .leftMouseUp { released.append(point) }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {
                if moved != nil { throw Stop.beforePosting }
            }, onPosted: {})
            XCTFail("the dispatch guard must reject the next movement")
        } catch Stop.beforePosting {}
        let lastPosted = try XCTUnwrap(moved)
        XCTAssertNotEqual(lastPosted, end)
        XCTAssertEqual(released, [lastPosted])
    }

    @MainActor func testCancelledDragReportsDispatchOnlyWhenEndpointAndReleaseWerePosted() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        for (stop, releaseAvailable, expected) in [(end, true, "dispatched"), (start, true, "partial"),
                                                  (end, false, "partial")]
        {
            let operation = NativeOperation(timeoutMs: 2000, writable: true,
                intent: try NativeIntent(["kind": "drag", "parameters": [:]], mode: "write"), target: [:],
                release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var moves = [CGPoint](), releases = [CGPoint](), presses = [CGPoint]()
            let task = Task { @MainActor in
                try await sequence.deliver(check: { _, _ in }, post: { event, point in
                    switch event.type {
                    case .leftMouseDown: presses.append(point)
                    case .leftMouseDragged:
                        moves.append(point)
                        if point == stop { withUnsafeCurrentTask { $0?.cancel() } }
                    case .leftMouseUp: releases.append(point)
                    default: break
                    }
                }, canRelease: { releaseAvailable }, skipped: receipt.recordCleanupUnknown, onDispatch: {
                    receipt.dispatch = "unknown"
                    operation.recordInputDispatch()
                }, onPosted: receipt.recordAccepted, onPairedGestureDelivered: { receipt.dispatch = "dispatched" })
            }
            do {
                try await task.value
                XCTFail("scheduled release delay should surface the original cancellation")
            } catch is CancellationError {
                BuildNativeFailureReceiptPass.run(CancellationError(), kind: "pointer_sequence", foreground: false,
                    id: "drag", op: operation, receipt: receipt)
            }
            XCTAssertEqual(presses, [start])
            XCTAssertEqual(moves.last, stop)
            XCTAssertEqual(releases, releaseAvailable ? [stop] : [])
            XCTAssertEqual(receipt.dispatch, expected)
            XCTAssertEqual(receipt.cleanup, releaseAvailable ? "complete" : "unknown")
            XCTAssertEqual(receipt.errorCode, .executionFailed)
            XCTAssertTrue(receipt.detail.contains("CancellationError"))
            XCTAssertNil(receipt.retryReason)
            XCTAssertFalse(receipt.succeeded)
        }
    }

    @MainActor func testCompletedReverseDragReleasesOnceAtTheEndpoint() async throws {
        let start = CGPoint(x: 92, y: 42), end = CGPoint(x: 24, y: 36)
        let sequence = try addressedDrag(from: start, to: end)
        var positioned = [CGPoint](), pressed = [CGPoint](), dragged = [CGPoint](), released = [CGPoint]()
        try await sequence.deliver(check: { _, _ in }, post: { event, point in
            switch event.type {
            case .mouseMoved: positioned.append(point)
            case .leftMouseDown: pressed.append(point)
            case .leftMouseDragged: dragged.append(point)
            case .leftMouseUp: released.append(point)
            default: XCTFail("unexpected addressed drag event")
            }
        }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {})
        XCTAssertEqual(positioned, [start])
        XCTAssertEqual(pressed, [start])
        XCTAssertEqual(dragged.first, start)
        XCTAssertEqual(dragged.last, end)
        XCTAssertEqual(released, [end])
    }
    private func systemDragImages(_ ids: Set<CGWindowID>) -> NativePointerEvents.DragImages {
        .init(visible: ids, spanningDisplays: ids)
    }

    @MainActor func testCancellationBetweenDirectedMovementStepsReleasesAtTheLastPostedPoint() async throws {
        let start = CGPoint(x: 5, y: 16), end = CGPoint(x: 85, y: 16)
        let sequence = try addressedDrag(from: start, to: end, capturedDrag: true)
        var dragged = [CGPoint](), released = [CGPoint]()
        let task = Task { @MainActor in
            try await sequence.deliver(check: { _, _ in }, post: { event, point in
                if event.type == .leftMouseDragged {
                    dragged.append(point)
                    if dragged.count == 2 { withUnsafeCurrentTask { $0?.cancel() } }
                }
                if event.type == .leftMouseUp { released.append(point) }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {})
        }
        do {
            try await task.value
            XCTFail("cancelled movement continued")
        } catch is CancellationError {}
        XCTAssertEqual(dragged, [start, CGPoint(x: 13, y: 16)])
        XCTAssertEqual(released, [try XCTUnwrap(dragged.last)])
    }

    @MainActor func testFileDragChecksTheActualDropPointAfterTheNativeImageTakesOver() async throws {
        let start = CGPoint(x: 92, y: 42), end = CGPoint(x: 24, y: 36)
        for loss in ["press", "system", "none"] {
            let sequence = try addressedDrag(from: start, to: end)
            var images: [Set<CGWindowID>] = [[], [101], []]
            var events = [(CGEventType, CGPoint)](), checked = [CGPoint]()
            do {
                try await sequence.deliver(check: { _, _ in }, post: { events.append(($0.type, $1)) },
                    canRelease: { true }, skipped: { XCTFail("lost paired release") },
                    onDispatch: {}, onPosted: {}, checkFileDrag: { point, pressing in
                        checked.append(point)
                        if pressing && loss == "press" || point == end && loss == "system" {
                            throw DriverError("another receiver owns the file drop", code: .inputUnavailable)
                        }
                    }, dragImages: { self.systemDragImages(images.removeFirst()) }, sleep: { _ in })
                XCTAssertEqual(loss, "none")
            } catch let failure as DriverError {
                XCTAssertEqual(failure.code, .inputUnavailable)
                XCTAssertNotEqual(loss, "none")
            }
            XCTAssertEqual(checked, loss == "press" ? [start] : [start, start, end])
            XCTAssertEqual(events.filter { $0.0 == .leftMouseDown }.count, loss == "press" ? 0 : 1)
            XCTAssertEqual(events.filter { $0.0 == .leftMouseUp }.map { $0.1 },
                           loss == "press" ? [] : [loss == "system" ? start : end])
            XCTAssertEqual(events.contains { $0.1 == end }, loss == "none")
        }
    }

    @MainActor func testAddressedDragReachesOriginalEndpointOnReleaseWithOneNewSystemImage() async throws {
        let start = CGPoint(x: 92.25, y: 42), end = CGPoint(x: 24.5, y: 36)
        let sequence = try addressedDrag(from: start, to: end)
        var samples: [Set<CGWindowID>?] = [[], [101]]
        var events: [(CGEventType, CGPoint)] = []
        var deltas: [(Int64, Int64)] = []
        var sleeps: [Duration] = []
        var paired = false
        try await sequence.deliver(
            check: { _, _ in }, post: { event, point in
                events.append((event.type, point))
                if event.type == .leftMouseDragged || event.type == .leftMouseUp {
                    deltas.append((event.getIntegerValueField(.mouseEventDeltaX),
                                   event.getIntegerValueField(.mouseEventDeltaY)))
                    XCTAssertEqual(event.getIntegerValueField(.mouseEventSubtype), 3)
                    XCTAssertEqual(event.getIntegerValueField(.mouseEventNumber), 0)
                }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
            onPairedGestureDelivered: {
                XCTAssertEqual(events.last?.0, .leftMouseUp)
                paired = true
            }, dragImages: { samples.isEmpty ? nil : samples.removeFirst().map(self.systemDragImages) },
            sleep: { sleeps.append($0) })
        // An addressed drag event after AppKit takes over can commit a drop on its own.
        // The first event at the actual destination must be the one paired release.
        XCTAssertEqual(events.map(\.0), [.mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseUp])
        XCTAssertEqual(events.map(\.1), [start, start, start, end])
        XCTAssertEqual(deltas.map(\.0), [0, 0])
        XCTAssertEqual(deltas.map(\.1), [0, 0])
        XCTAssertTrue(paired)
        XCTAssertEqual(sleeps, [.milliseconds(34), .milliseconds(12), .milliseconds(12)])
        XCTAssertTrue(samples.isEmpty)
    }

    @MainActor func testPreparedAddressedDragCanWaitForImageBeforeItsFirstDisplacement() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        var elapsed: Duration = .zero
        var armedAt: Duration?
        var observations: [Duration?] = []
        var pressed: [CGPoint] = []
        var dragged: [CGPoint] = []
        var released: [CGPoint] = []
        try await sequence.deliver(
            check: { _, _ in }, post: { event, point in
                switch event.type {
                case .leftMouseDown: pressed.append(point)
                case .leftMouseDragged:
                    if dragged.isEmpty { armedAt = elapsed }
                    dragged.append(point)
                case .leftMouseUp: released.append(point)
                default: break
                }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
            dragImages: {
                let sinceArming = armedAt.map { elapsed - $0 }
                observations.append(sinceArming)
                // The first scheduled displacement still sees a complete empty
                // sample; the new system image is visible after one extra 16 ms.
                return self.systemDragImages(sinceArming.map { $0 >= .milliseconds(28) } == true ? [101] : [])
            }, waitForCoveredDragArming: true, sleep: { elapsed += $0 })
        XCTAssertEqual(Array(observations.prefix(3)), [nil, .milliseconds(12), .milliseconds(28)])
        XCTAssertEqual(pressed, [start])
        XCTAssertEqual(dragged, [start])
        XCTAssertEqual(released, [end])
    }

    @MainActor func testCoveredDragKeepsTheOriginalTrajectoryWhenNoImageAppears() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        var dragged: [CGPoint] = []
        var released: [CGPoint] = []
        var sleeps: [Duration] = []
        try await sequence.deliver(
            check: { _, _ in }, post: { event, point in
                if event.type == .leftMouseDragged { dragged.append(point) }
                if event.type == .leftMouseUp { released.append(point) }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
            dragImages: { self.systemDragImages([]) }, waitForCoveredDragArming: true, sleep: { sleeps.append($0) })
        XCTAssertEqual(dragged, sequence.items.filter { $0.event?.type == .leftMouseDragged }.map(\.point))
        XCTAssertEqual(released, [end])
        XCTAssertEqual(sleeps.filter { $0 == .milliseconds(16) }.count, 1)
    }

    @MainActor func testAddressedDragKeepsItsTrajectoryWithoutOneNewDragImage() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        for evidence: [Set<CGWindowID>?] in [[nil, [101]], [[101], nil], [[101], [101]], [[101], [101, 102]]] {
            let sequence = try addressedDrag(from: start, to: end)
            var samples = evidence
            var dragged: [CGPoint] = []
            var releases: [CGPoint] = []
            var sleeps: [Duration] = []
            try await sequence.deliver(
                check: { _, _ in }, post: { event, point in
                    if event.type == .leftMouseDragged { dragged.append(point) }
                    if event.type == .leftMouseUp { releases.append(point) }
                }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
                dragImages: { samples.isEmpty ? nil : samples.removeFirst().map(self.systemDragImages) }, sleep: { sleeps.append($0) })
            XCTAssertEqual(dragged, sequence.items.filter { $0.event?.type == .leftMouseDragged }.map(\.point))
            XCTAssertEqual(releases, [end])
            XCTAssertEqual(sleeps, sequence.items.filter { $0.delayMs > 0 }.map { .milliseconds($0.delayMs) })
        }
    }

    @MainActor func testDragImageRowsRequireTheOriginalRecipientAndVisibleDraggingLevel() {
        let layer = CGWindowLevelForKey(.draggingWindow)
        let owner: pid_t = 7, window: CGWindowID = 10
        let desktop = CGRect(x: -2056, y: 0, width: 4616, height: 1440)
        func row(
            _ id: CGWindowID, _ pid: pid_t, _ level: CGWindowLevel, _ alpha: Double = 1,
            frame: CGRect = CGRect(x: 644, y: 668, width: 178, height: 174)
        ) -> [String: Any] {
            [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid, kCGWindowLayer as String: level,
             kCGWindowAlpha as String: alpha, kCGWindowBounds as String: frame.dictionaryRepresentation]
        }
        let original = row(window, owner, 0)
        let observations = [row(11, owner, layer, frame: desktop), row(12, 8, layer, frame: desktop),
                            row(13, owner, layer, 0, frame: desktop), row(14, owner, 0), row(15, owner, layer)]
        func sample(_ rows: [[String: Any]], bounds: CGRect? = desktop) -> NativePointerEvents.DragImages? {
            NativePointerEvents.dragImages(in: rows, owner: owner, window: window, displayBounds: { bounds })
        }
        XCTAssertEqual(sample([original] + observations), .init(visible: [11, 15], spanningDisplays: [11]))
        XCTAssertEqual(sample([original, observations[4]]), .init(visible: [15], spanningDisplays: []))
        XCTAssertEqual(sample([original] + observations, bounds: nil), .init(visible: [11, 15], spanningDisplays: []))
        XCTAssertNil(sample(observations))
    }

    @MainActor func testAddressedSessionReleasesAtTheLastSentPointIfTheTerminalDispatchIsCancelled() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        var samples: [Set<CGWindowID>?] = [[], [101]]
        var dragged: [CGPoint] = []
        var releases: [CGPoint] = []
        var paired = false
        do {
            try await sequence.deliver(
                check: { _, _ in }, post: { event, point in
                    if event.type == .leftMouseDragged { dragged.append(point) }
                    if event.type == .leftMouseUp { releases.append(point) }
                }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: { if samples.isEmpty { throw CancellationError() } }, onPosted: {},
                onPairedGestureDelivered: { paired = true },
                dragImages: { samples.isEmpty ? nil : samples.removeFirst().map(self.systemDragImages) },
                sleep: { _ in })
            XCTFail("expected cancellation before the endpoint release")
        } catch is CancellationError {}
        XCTAssertEqual(dragged, [start])
        XCTAssertEqual(releases, [start])
        XCTAssertFalse(paired)
    }

    @MainActor func testAddressedDragReceiverChangeCleansUpWithoutReadingNewImage() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        var armed = false
        var reads = 0
        var releases: [CGPoint] = []
        do {
            try await sequence.deliver(
                check: { _, held in
                    if held && armed { throw DriverError("original receiver changed", code: .staleTarget) }
                }, post: { event, point in
                    if event.type == .leftMouseDragged { armed = true }
                    if event.type == .leftMouseUp { releases.append(point) }
                }, canRelease: { true }, skipped: { XCTFail("missing paired release") },
                onDispatch: {}, onPosted: {}, onPairedGestureDelivered: { XCTFail("endpoint was not dispatched") },
                dragImages: { reads += 1; return self.systemDragImages(reads == 1 ? [] : [101]) }, sleep: { _ in })
            XCTFail("expected receiver change before displacement")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .staleTarget)
        }
        XCTAssertEqual(reads, 1)
        XCTAssertEqual(releases, [start])
    }

    @MainActor func testAddressedSessionDoesNotRepeatTheDropWhileAnotherImageOrAnimationIsVisible() async throws {
        let start = CGPoint(x: 24, y: 36), end = CGPoint(x: 92, y: 42)
        let sequence = try addressedDrag(from: start, to: end)
        var samples: [Set<CGWindowID>?] = [[], [101], [102], [103, 104], nil]
        var dragged: [CGPoint] = []
        var releases: [CGPoint] = []
        var slept: [Duration] = []
        try await sequence.deliver(
            check: { _, _ in }, post: { event, point in
                if event.type == .leftMouseDragged { dragged.append(point) }
                if event.type == .leftMouseUp { releases.append(point) }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
            dragImages: { samples.isEmpty ? nil : samples.removeFirst().map(self.systemDragImages) }, sleep: { slept.append($0) })
        XCTAssertEqual(dragged, [start])
        XCTAssertEqual(samples.count, 3)
        XCTAssertEqual(releases, [end])
        XCTAssertEqual(slept, [.milliseconds(34), .milliseconds(12), .milliseconds(12)])
    }

    @MainActor func testAddressedDragDetectsASystemSessionAfterSeveralDisplacements() async throws {
        let start = CGPoint(x: 23.25, y: 36), end = CGPoint(x: 94, y: 42.6)
        let sequence = try addressedDrag(from: start, to: end)
        let ordinaryPoints = sequence.items.filter { $0.event?.type == .leftMouseDragged }.map(\.point)
        var dragged: [CGPoint] = []
        var releases: [CGPoint] = []
        try await sequence.deliver(
            check: { _, _ in }, post: { event, point in
                if event.type == .leftMouseDragged {
                    dragged.append(point)
                }
                if event.type == .leftMouseUp { releases.append(point) }
            }, canRelease: { true }, skipped: { XCTFail("missing paired release") }, onDispatch: {}, onPosted: {},
            dragImages: {
                switch dragged.count {
                case 3: .init(visible: [102], spanningDisplays: [])
                case 6: .init(visible: [101, 102], spanningDisplays: [101])
                default: self.systemDragImages([])
                }
            }, sleep: { _ in })
        XCTAssertEqual(dragged, Array(ordinaryPoints.prefix(6)))
        XCTAssertEqual(releases, [end])
    }

}
