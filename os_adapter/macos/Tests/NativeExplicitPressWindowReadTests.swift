// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeExplicitPressWindowReadTests: XCTestCase {
    func testOrdinaryAXClickPublishesItsEquivalenceAndSkipsPointerPreparation() async throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                       "surface": "document", "node": "button", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                        clickContract: "v3", actionIntentOffers: true, release: {}, cancelActive: {})
        let scope = NativeInputQueryScope(binding: .init(wire: target, blocked: [], node: "button"),
                                          selection: NativeSelectionBasis(access: NativeApplicationAccess()), scope: "document")
        let declarations = NativePrimitiveDeclarations(previous: [], op: operation, query: scope,
                                                        within: [], actuator: nil, receiver: nil, basis: [])
        let offer = NativeClickContract(routeFamily: "macos.axAction.AXPress", delivery: .objectAction, admission: .ready,
                                        reason: nil, preparationOptions: [])
        let facts = NativeElementControl.ActionFacts(role: kAXButtonRole, actions: [.init(name: kAXPressAction, description: nil)],
                                                    enabled: true, applicationMenuContext: false, foreground: false)
        declarations.declareClick(.action(kAXPressAction, nil), offer: offer, ordinaryElementClick: facts.ordinaryClickAction == kAXPressAction)
        let wire = try XCTUnwrap(declarations.primitives.first?["click"] as? [String: Any])
        XCTAssertEqual(wire["equivalence"] as? String, "elementClick")

        let command = try NativeUnitCommand(["kind": "native_action", "primitiveId": "press", "target": target, "foreground": false])
        let plan = NativeClickPlan(target: .action(node: "button", name: kAXPressAction, description: nil),
                                   offer: offer, pointer: nil, command: command, operation: operation, within: [], step: 1)
        let boundary = NativeUnitBoundary(checkConditions: { XCTFail("pointer preparation queried an AX action") },
                                          checkSelection: {}, markDispatchCheckingReceiver: { try $0() },
                                          beforeDispatch: {}, checkHeldCapturedDrag: {})
        let objects = Objects(action: kAXPressAction, standard: false, fails: false) {}
        let preparation = try await NativeClickPreparationPipeline.run(plan, boundary: boundary,
            receipt: NativeExecutionReceipt(target: target, onEffect: {}), evidence: .init(target: target), objects: objects, activity: nil)
        XCTAssertNil(preparation)
    }

    func testActionIntentOffersAreNegotiatedPerObjectOperation() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                       "surface": "document", "node": "button", "capture": NSNull()]).wire
        var begin: [String: Any] = ["mode": "write", "target": target, "intent": ["kind": "click", "parameters": [:]],
                                    "clickContract": "v3"]
        XCTAssertFalse(try NativeBeginRequest(begin).actionIntentOffers)
        begin["actionIntentOffers"] = "v1"
        XCTAssertTrue(try NativeBeginRequest(begin).actionIntentOffers)
        begin["clickContract"] = "v2"
        XCTAssertThrowsError(try NativeBeginRequest(begin))
        begin.removeValue(forKey: "clickContract")
        begin["intent"] = ["kind": "openMenu", "parameters": [:]]
        XCTAssertTrue(try NativeBeginRequest(begin).actionIntentOffers)
        begin["intent"] = ["kind": "focus", "parameters": [:]]
        XCTAssertThrowsError(try NativeBeginRequest(begin))
    }

    func testDefaultAXClickQueriesSubmenuOnlyForAnOtherwiseEligiblePick() {
        var facts = NativeElementControl.ActionFacts(role: kAXMenuItemRole,
            actions: [.init(name: kAXPressAction, description: nil)], enabled: true, applicationMenuContext: true,
            foreground: false)
        var queries = 0
        facts.submenu = { queries += 1; return true }
        XCTAssertEqual(facts.ordinaryClickAction, kAXPressAction)
        XCTAssertEqual(queries, 0)
        XCTAssertEqual(facts.openMenuAction, kAXPressAction)
        XCTAssertEqual(queries, 1)
        var pick = NativeElementControl.ActionFacts(role: kAXMenuItemRole,
            actions: [.init(name: "AXPick", description: nil)], enabled: true, applicationMenuContext: true,
            foreground: false)
        pick.submenu = { nil }
        XCTAssertNil(pick.ordinaryClickAction)
        pick.submenu = { false }
        XCTAssertEqual(pick.ordinaryClickAction, "AXPick")
    }

    func testOriginalCloseObservationRequiresAnInvokedCloseOnTheBoundWindow() async throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "w",
                                       "surface": "document", "node": "close", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "click", "parameters": ["windowCloseControl": true]], mode: "write")
        let command = try NativeUnitCommand(["kind": "native_action", "primitiveId": "close", "target": target, "foreground": false])
        for (modern, original, failAfterCall, marker) in [(true, true, false, true), (true, true, true, true),
                                                         (true, false, false, false), (false, true, false, false)] {
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                     clickContract: "v3", actionIntentOffers: modern, release: {}, cancelActive: {})
            var offer = NativeClickContract(routeFamily: "macos.axAction.windowClose", delivery: .objectAction,
                                            admission: .ready, reason: nil, preparationOptions: [])
            offer.actionRequirement = .windowCloseButton
            let plan = NativeClickPlan(target: .action(node: "close", name: kAXPressAction, description: nil),
                                       offer: offer, pointer: nil, command: command, operation: op, within: [], step: 1)
            let objects = Objects(action: kAXPressAction, standard: false, fails: failAfterCall) {}
            if original { objects.closeButton = AXUIElementCreateApplication(341) }
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let boundary = NativeUnitBoundary(checkConditions: {}, checkSelection: {}, markDispatchCheckingReceiver: { try $0() },
                                              beforeDispatch: {}, checkHeldCapturedDrag: {})
            do {
                try await DispatchNativeClickPass.run(plan, boundary: boundary, receipt: receipt,
                                                      evidence: .init(target: target), objects: objects)
                XCTAssertTrue(original && !failAfterCall)
            } catch { XCTAssertTrue(!original || failAfterCall, String(describing: error)) }
            XCTAssertEqual(objects.calls, original ? 1 : 0)
            XCTAssertEqual(receipt.wire["observationIntent"] as? String, marker ? "closeWindow" : nil)
        }
    }

    func testOnlyTheRequestedNativeMenuInvocationCarriesObservationIntent() async throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                       "surface": "document", "node": "button", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "openMenu", "parameters": [:]], mode: "write")
        let base = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                   cancelForSharingStop: {}).controlAccess
        let command = try NativeUnitCommand(["kind": "native_action", "primitiveId": "menu", "target": target, "foreground": false])
        for (modern, action, refuse, fails, expectedCalls, marker) in [
            (true, kAXShowMenuAction, false, false, 1, true),
            (true, kAXShowMenuAction, false, true, 1, true),
            (true, kAXShowMenuAction, true, false, 0, false),
            (true, kAXPressAction, false, false, 0, false),
            (false, kAXShowMenuAction, false, false, 1, false),
        ] {
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                     actionIntentOffers: modern, release: {}, cancelActive: {})
            let objects = Objects(action: action, standard: false, fails: fails) {}
            let access = NativeControlAccess(scopes: Scope(input: nil), units: base.units, captures: base.captures,
                                             desktop: base.desktop, objects: objects, accessibilityActivation: base.accessibilityActivation,
                                             sharing: base.sharing, contracts: base.contracts, drags: base.drags, recordEffect: {})
            let contract = NativePrimitiveContract(id: "menu", node: "button", within: [], actuator: nil,
                                                   receiver: nil, basis: [], unit: .action(action, nil))
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let boundary = NativeUnitBoundary(checkConditions: {}, checkSelection: {}, markDispatchCheckingReceiver: {
                if refuse { throw Failure.perform }
                try $0()
            }, beforeDispatch: {}, checkHeldCapturedDrag: {})
            let ctx = NativeRouteContext(command: command, operation: op,
                                         resolved: .init(contract: contract, binding: .init(wire: target, blocked: [], node: "button")),
                                         boundary: boundary, receipt: receipt, access: access)
            do {
                guard case .dispatch(let dispatch) = try NativeObjectActionPipeline.select(ctx, name: action, description: nil)
                else { return XCTFail("expected a menu dispatch") }
                _ = try await dispatch()
                XCTAssertFalse(refuse || fails || expectedCalls == 0)
            } catch {
                XCTAssertTrue(refuse || fails || expectedCalls == 0, String(describing: error))
            }
            XCTAssertEqual(objects.calls, expectedCalls)
            XCTAssertEqual(receipt.wire["observationIntent"] as? String, marker ? "openMenu" : nil)
        }
    }

    func testPendingMenuOpenDefaultsToOneOriginalSynchronousAction() async throws {
        var sequence: [String] = []
        let fake = Objects(action: kAXShowMenuAction, standard: true, fails: false) {
            sequence.append("AXShowMenu")
        }
        let objects: any NativeControlObjectAccess = fake
        try await objects.executePendingMenuOpen("opener", onDispatch: { configure in
            try configure()
            sequence.append("original barrier")
        }, onReturned: {}, whilePending: { _ in
            XCTFail("a synchronous object adapter has no pending interval")
        })
        XCTAssertEqual(sequence, ["original barrier", "AXShowMenu"])
        XCTAssertEqual(fake.calls, 1)
        XCTAssertEqual(fake.actionInvocation?.ref, "opener")
        XCTAssertEqual(fake.actionInvocation?.name, kAXShowMenuAction)
    }

    func testOnlyPresentedApplicationMenuPressReportsThePhysicalPopup() async throws {
        let app = NSRunningApplication.current
        let process = NativeProcessIdentity(pid: 71, parent: 1, seconds: 1, microseconds: 0, executable: "/owner")
        let element = AXUIElementCreateApplication(process.pid)
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "source",
                                       "surface": "menu", "node": "item", "capture": NSNull()]).wire
        let command = try NativeUnitCommand([
            "kind": "native_action", "primitiveId": "action", "target": target, "foreground": false,
        ])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let ordinary = NativeClickContract(
            routeFamily: "macos.axAction.AXPress", delivery: .objectAction, admission: .ready,
            reason: nil, preparationOptions: [])
        for (offer, applicationMenu, expected): (NativeClickContract, Bool, CGWindowID?) in [
            (.presentedPopupPress, true, 24805), (.presentedPopupPress, false, nil), (ordinary, true, nil),
        ] {
            let proof = NativePresentedPopupPress.Evidence(
                process: process, window: 24805, host: element, menu: element, leaf: element,
                applicationPath: applicationMenu ? [element] : [])
            let popup = NativePresentedPopupPress(binding: target, application: app, evidence: proof, sample: { proof })
            let operation = NativeOperation(
                timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", presentedPopupPress: popup, release: {}, cancelActive: {})
            let plan = NativeClickPlan(target: .action(node: "item", name: kAXPressAction, description: nil),
                                       offer: offer, pointer: nil, command: command, operation: operation,
                                       within: [], step: 1)
            let objects = Objects(action: kAXPressAction, standard: false, fails: false) {}
            try await DispatchNativeClickPass.run(
                plan, boundary: .init(checkConditions: {}, checkSelection: {}, markDispatchCheckingReceiver: { try $0() },
                                      beforeDispatch: {}, checkHeldCapturedDrag: {}),
                receipt: NativeExecutionReceipt(target: target, onEffect: {}), evidence: .init(target: target),
                objects: objects)
            XCTAssertEqual(objects.calls, 1)
            XCTAssertEqual(objects.actionInvocation?.ref, "item")
            XCTAssertEqual(objects.actionInvocation?.diagnosticWindow, expected)
        }
    }

    func testOrdinarySemanticPressPublishesOnlyAfterSuccessfulDispatch() async throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let input = NativeChromiumWindowRead.Input(process: process, window: 6819)
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                       "surface": "document", "node": "link", "capture": NSNull()]).wire
        let command = try NativeUnitCommand([
            "kind": "native_action", "primitiveId": "action", "target": target, "foreground": false,
        ])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let scope = NativeActionDocumentContexts.Scope(
            node: "link", surface: "document", within: [], actuator: nil, receiver: nil)
        let offer = NativeClickContract(
            routeFamily: "macos.axAction.AXPress", delivery: .objectAction, admission: .ready,
            reason: nil, preparationOptions: [])
        let scenarios: [(standard: Bool, fails: Bool, retained: Bool, publishes: Bool)] = [
            (true, false, true, true), (true, true, true, false),
            (false, false, true, true), (true, false, false, false),
        ]
        for scenario in scenarios {
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                            clickContract: "v2", release: {}, cancelActive: {})
            let plan = NativeClickPlan(target: .action(node: "link", name: kAXPressAction, description: nil),
                                       offer: offer, pointer: nil, command: command, operation: operation,
                                       within: [], step: 1, documentScope: scope)
            let updates = NativeChromiumWindowRead()
            var renderer = "base", tree = "base", queries = 0
            func fullRead(_ surface: String, window: CGWindowID) -> String {
                updates.observe(surface, target: { .init(process: process, window: window) }) { _ in
                    queries += 1
                    tree = renderer
                    return .queried
                }
                return tree
            }
            var samples = [String]()
            let objects = Objects(action: kAXPressAction, standard: scenario.standard, fails: scenario.fails) {
                renderer = "dialog"
                XCTAssertEqual(fullRead("document", window: 6819), "base")
            }
            do {
                try await DispatchNativeClickPass.run(
                    plan,
                    boundary: .init(
                        checkConditions: { samples.append("query") }, checkSelection: {},
                        markDispatchCheckingReceiver: { try $0() }, beforeDispatch: { samples.append("dispatch") },
                        checkHeldCapturedDrag: {}),
                    receipt: NativeExecutionReceipt(target: target, onEffect: {}), evidence: .init(target: target),
                    objects: objects, clickRead: .init(scope: "document", updates: updates),
                    retainedWindowReadInput: { surface in
                        XCTAssertEqual(surface, "document")
                        return scenario.retained ? input : nil
                    })
                XCTAssertFalse(scenario.fails)
            } catch Failure.perform {
                XCTAssertTrue(scenario.fails)
            }
            XCTAssertEqual(samples, ["dispatch"])
            XCTAssertEqual(objects.calls, 1)
            XCTAssertEqual(fullRead("sibling", window: 6819), "base")
            XCTAssertEqual(fullRead("document", window: 6820), "base")
            XCTAssertEqual(fullRead("document", window: 6819), scenario.publishes ? "dialog" : "base")
            XCTAssertEqual(fullRead("document", window: 6819), scenario.publishes ? "dialog" : "base")
            XCTAssertEqual(queries, scenario.publishes ? 1 : 0)
        }
    }

    func testSuccessfulExplicitPressPublishesOnItsNextExactWindowRead() async throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let original = NativeChromiumWindowRead.Input(process: process, window: 6819)
        let state = NativeDesktopState()
        let execution = NativeExecution(state: state, session: "session", cancelActive: {}, cancelForSharingStop: {})
        let base = execution.controlAccess
        let updates = try XCTUnwrap(base.windowReads)
        let scenarios: [(action: String, standard: Bool, fails: Bool, retained: Bool, publishes: Bool)] = [
            (kAXPressAction, true, false, true, true),
            (kAXPressAction, true, true, true, false),
            (kAXPressAction, false, false, true, true),
            (kAXPressAction, true, false, false, false),
            (kAXShowMenuAction, true, false, true, false),
            (kAXShowMenuAction, false, false, true, false),
        ]
        for scenario in scenarios {
            let scope = Scope(input: scenario.retained ? original : nil)
            var renderer = "base", tree = "base", queries = 0
            func fullRead(_ scope: String, window: CGWindowID) -> String {
                updates.observe(scope, target: { .init(process: process, window: window) }) { _ in
                    queries += 1
                    tree = renderer
                    return .queried
                }
                return tree
            }
            let objects = Objects(action: scenario.action, standard: scenario.standard, fails: scenario.fails) {
                renderer = "dialog"
                XCTAssertEqual(fullRead("document", window: 6819), "base")
            }
            var presentationProbes = 0
            if !scenario.standard {
                objects.role = kAXMenuItemRole
                objects.buttonMenu = {
                    XCTAssertEqual(renderer, "base")
                    presentationProbes += 1
                    return nil
                }
            }
            let access = NativeControlAccess(
                scopes: scope, units: base.units, captures: base.captures, desktop: base.desktop,
                objects: objects, accessibilityActivation: base.accessibilityActivation,
                sharing: base.sharing, contracts: base.contracts, drags: base.drags, recordEffect: {}, windowReads: updates)
            let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
                                           "surface": "document", "node": "button", "capture": NSNull()]).wire
            let command = try NativeUnitCommand([
                "kind": "native_action", "primitiveId": "action", "target": target, "foreground": false,
            ])
            let intent = try NativeIntent(["kind": "action", "parameters": ["action": scenario.action]], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                            clickContract: "v2", release: {}, cancelActive: {})
            let contract = NativePrimitiveContract(id: "action", node: "button", within: [], actuator: nil,
                                                   receiver: nil, basis: [], unit: .action(scenario.action, nil))
            let context = NativeRouteContext(command: command, operation: operation,
                resolved: .init(contract: contract, binding: .init(wire: target, blocked: [], node: "button")),
                boundary: .init(checkConditions: {}, checkSelection: {}, markDispatchCheckingReceiver: { try $0() },
                                beforeDispatch: {}, checkHeldCapturedDrag: {}),
                receipt: NativeExecutionReceipt(target: target, onEffect: {}), access: access)
            guard case .dispatch(let dispatch) = try NativeObjectActionPipeline.select(context, name: scenario.action,
                                                                                       description: nil) else {
                return XCTFail("Expected actual explicit-action dispatch")
            }
            do {
                _ = try await dispatch()
                XCTAssertFalse(scenario.fails)
            } catch Failure.perform {
                XCTAssertTrue(scenario.fails)
            }
            XCTAssertEqual(objects.calls, 1)
            XCTAssertEqual(presentationProbes, !scenario.standard && scenario.action == kAXPressAction ? 1 : 0)
            XCTAssertEqual(fullRead("sibling", window: 6819), "base")
            XCTAssertEqual(fullRead("document", window: 6820), "base")
            XCTAssertEqual(fullRead("document", window: 6819), scenario.publishes ? "dialog" : "base")
            XCTAssertEqual(fullRead("document", window: 6819), scenario.publishes ? "dialog" : "base")
            XCTAssertEqual(queries, scenario.publishes ? 1 : 0)
            updates.retire("document")
        }
    }

    func testPresentedPopupPressRetainsItsBindingAndRechecksBeforeCallingAX() async throws {
        for scenario in [(closed: false, cancelled: false), (closed: true, cancelled: false),
                         (closed: false, cancelled: true)] {
            let state = NativeDesktopState()
            let execution = NativeExecution(state: state, session: "session", cancelActive: {}, cancelForSharingStop: {})
            let base = execution.controlAccess
            let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "19",
                                           "surface": "popup", "node": "leaf", "capture": NSNull()]).wire
            let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
            let identity = NativePresentedPopupPress.Evidence(
                process: process, window: 24135, host: AXUIElementCreateApplication(101),
                menu: AXUIElementCreateApplication(102), leaf: AXUIElementCreateApplication(103))
            var presented = true
            let proof = NativePresentedPopupPress(binding: target, application: .current, evidence: identity,
                                                  sample: { presented ? identity : nil })
            let resources = NativeResourceTarget(
                initial: target, releaseNode: {}, installation: false, discovery: false, visual: false,
                windowScope: false, presentedPopupPress: proof)
            let afterLease = try CheckNativeResourceBoundaryPass.run(resources, mode: "write", access: execution.resourceAccess)
            XCTAssertEqual(afterLease["rootWindow"] as? String, "19")
            let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: afterLease,
                                     clickContract: "v2", presentedPopupPress: proof, release: {}, cancelActive: {})
            execution.resourceAccess.register(op, NativeSelectionBasis(access: execution.resourceAccess.objects), "write", "click")
            defer { _ = op.finish() }
            _ = try await NativeInputContextPipeline.collect(
                p: ["target": target], op: op, within: [], actuator: nil, receiver: nil, basis: [],
                access: execution.queryAccess)
            let contracts = base.contracts.primitiveContracts(op.token)
            XCTAssertEqual(contracts.count, 1)
            let contract = try XCTUnwrap(contracts.first)
            XCTAssertEqual(contract.click, .presentedPopupPress)
            let command = try NativeUnitCommand(["kind": "native_action", "primitiveId": contract.id,
                                                  "target": target, "foreground": false])
            let objects = Objects(action: kAXPressAction, standard: true, fails: false) { presented = false }
            objects.retainReferences = true
            let access = NativeControlAccess(
                scopes: Scope(input: nil), units: base.units, captures: base.captures, desktop: base.desktop,
                objects: objects, accessibilityActivation: base.accessibilityActivation, sharing: base.sharing,
                contracts: base.contracts, drags: base.drags, recordEffect: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            receipt.click = NativeClickEvidence(target: target)
            let resolved = try ResolveNativeTargetPass.run(command, op: op, access: access)
            let boundary = try NativeUnitBoundary.make(command, op: op, resolved: resolved, receipt: receipt, access: access)
            try boundary.checkConditions()
            presented = !scenario.closed
            if scenario.cancelled { op.stop("cancelled") }
            await NativeClickPipeline.run(command, resolved: resolved, operation: op, step: 1,
                                          boundary: boundary, receipt: receipt, access: access)
            let shouldDispatch = !scenario.closed && !scenario.cancelled
            XCTAssertEqual(objects.calls, shouldDispatch ? 1 : 0)
            XCTAssertEqual(receipt.dispatch, shouldDispatch ? "dispatched" : "notDispatched")
            XCTAssertEqual(op.inputStarted, shouldDispatch)
            XCTAssertTrue(receipt.preparation.isEmpty)
            XCTAssertNil(receipt.retryReason)
            if scenario.closed {
                XCTAssertThrowsError(try CheckNativeResourceBoundaryPass.run(
                    resources, mode: "write", access: execution.resourceAccess))
            }
        }
    }

    func testRetainedPopupScopeSamplesItsLiveOwnerAtEachInputBoundary() throws {
        let binding = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "19",
                                       "surface": "popup", "node": "choice", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "pointer",
                                             "target": binding, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let leaf = AXUIElementCreateApplication(101), popup = AXUIElementCreateApplication(102)
        let choice = NativeQtComboChoice(element: leaf, list: leaf, row: nil, popup: popup, observedWindow: popup,
                                         ancestors: [], pid: 101, popupID: 17, ownerID: 19,
                                         observedWindowID: 19, ownerStamp: nil)
        var offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
                                        admission: .ready, reason: nil, preparationOptions: [])
        offer.qtComboChoice = choice
        var contract = NativePrimitiveContract(id: "pointer", node: "choice", within: [], actuator: nil, receiver: nil,
                                               basis: [], unit: .pointer(.click), click: offer)
        let scopes = Scope(input: nil)
        var samples = 0
        scopes.qtSample = { target, original in
            XCTAssertEqual(target["node"] as? String, "choice")
            XCTAssertEqual(original.popupID, 17)
            samples += 1
            if samples > 1 { throw DriverError("original popup was replaced", code: .staleTarget) }
            return []
        }
        let runtime = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                      cancelForSharingStop: {})
        let base = runtime.controlAccess
        scopes.original = binding
        let objects = Objects(action: kAXPressAction, standard: false, fails: false) {}
        objects.retainReferences = true
        let access = NativeControlAccess(scopes: scopes, units: base.units, captures: base.captures,
            desktop: base.desktop, objects: objects, accessibilityActivation: base.accessibilityActivation,
            sharing: base.sharing, contracts: OfferedClick(contract), drags: base.drags, recordEffect: {})
        let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: binding,
                                 clickContract: "v3", release: {}, cancelActive: {})
        defer { _ = op.finish() }
        let resolved = try ResolveNativeTargetPass.run(command, op: op, access: access)
        let receipt = NativeExecutionReceipt(target: binding, onEffect: {})
        let boundary = try NativeUnitBoundary.make(command, op: op, resolved: resolved, receipt: receipt, access: access)
        XCTAssertEqual(samples, 0)
        try CheckNativeWriteBoundaryPass.run(boundary)
        XCTAssertEqual(samples, 1)
        XCTAssertThrowsError(try boundary.beforeDispatch()) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
        XCTAssertEqual(scopes.membershipReads, [false])
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        contract = NativePrimitiveContract(id: "action", node: "choice", within: [], actuator: nil, receiver: nil,
                                           basis: [], unit: .action(kAXPressAction, nil))
        XCTAssertThrowsError(try offer.popupScope(command, resolved: .init(contract: contract,
            binding: .init(wire: binding, blocked: [], node: "choice")), intent: intent, scopes: scopes))
        XCTAssertEqual(samples, 2)
    }

    func testHeldDragQueriesOnlyTheOriginalElementOrImageScope() async throws {
        let runtime = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                      cancelForSharingStop: {})
        let base = runtime.controlAccess
        for image in [true, false] {
            let target = try NativeTarget([
                "session": "session", "instance": "app", "rootWindow": "window", "surface": "document",
                "node": image ? NSNull() as Any : "element", "capture": image ? "expired" : NSNull() as Any
            ]).wire
            var parameters: [String: Any] = ["gestureId": UUID().uuidString, "timeoutMs": 5000]
            if image { parameters["x"] = 15; parameters["y"] = 22 }
            let intent = try NativeIntent(["kind": "drag_begin", "parameters": parameters], mode: "write")
            let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                     release: {}, cancelActive: {})
            let scopes = Scope(input: nil)
            scopes.original = target
            scopes.blockedWindows = image ? [] : ["modal"]
            let access = NativeControlAccess(
                scopes: scopes, units: base.units, captures: base.captures, desktop: base.desktop, objects: base.objects,
                accessibilityActivation: base.accessibilityActivation, sharing: base.sharing, contracts: base.contracts,
                drags: base.drags, recordEffect: { XCTFail("unavailable source must not send a press") })
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            do {
                try await NativeAppDragUnit.run(op, target: target, receipt: receipt, access: access)
                XCTFail("expected the missing image or the blocked element to fail")
            } catch {
                XCTAssertEqual((error as? DriverError)?.code, image ? .snapshotExpired : .blockedByModal)
            }
            XCTAssertEqual(scopes.inputBindingReads, image ? 0 : 1)
            XCTAssertEqual(scopes.membershipReads, image ? [] : [true])
            XCTAssertEqual(receipt.dispatch, "notDispatched")
        }
    }

    private enum Failure: Error { case perform }

    private final class Scope: NativeScopeAccess {
        func heldDragBoundary(_ scope: NativeDragSession.Scope) -> (@MainActor () throws -> Void)? { nil }
        func globalClickTarget(_ raw: Any) throws -> NativeGlobalClickTarget { throw DriverError("unexpected global click") }
        let input: NativeChromiumWindowRead.Input?
        var original: [String: Any]?
        var activity: (any NativeApplicationContextInput)?
        var blockedWindows: [String] = []
        private(set) var inputBindingReads = 0
        private(set) var membershipReads = [Bool]()
        private(set) var addressedReads = [Bool]()
        private(set) var foregroundScopeReads = 0
        func retainedForegroundSource(_ binding: [String: Any]) -> (application: NSRunningApplication, element: AXUIElement?)? {
            foregroundScopeReads += 1
            return nil
        }
        var qtSample: (([String: Any], NativeQtComboChoice) throws -> [String])?
        func qtComboChoiceBoundary(_ raw: Any?, qualification: NativeQtComboChoice) throws -> [String] {
            guard let qtSample, let target = raw as? [String: Any] else { throw Failure.perform }
            return try qtSample(target, qualification)
        }
        init(input: NativeChromiumWindowRead.Input?) { self.input = input }

        func retainedWriteActivity(_ binding: [String: Any]) -> (any NativeApplicationContextInput)? {
            guard let original, NSDictionary(dictionary: original).isEqual(to: binding) else { return nil }
            return activity
        }

        func retainedWindowReadInput(_ scope: String) -> NativeChromiumWindowRead.Input? {
            if original != nil { return nil }
            XCTAssertEqual(scope, "document")
            return input
        }

        var keyboardWindow: AXUIElement?
        func inputBinding(_ raw: Any?, input: Bool, addressedAction: Bool) throws
            -> NativeInputBinding
        {
            guard let original, let target = raw as? [String: Any], NSDictionary(dictionary: original).isEqual(to: target)
            else { throw Failure.perform }
            inputBindingReads += 1
            membershipReads.append(input)
            addressedReads.append(addressedAction)
            if let keyboardWindow {
                return .init(.init(wire: original, application: .current, window: keyboardWindow, menuRoot: nil,
                                   blocked: blockedWindows))
            }
            return .init(wire: original, blocked: blockedWindows, node: original["node"] as? String)
        }
        func checkContainment(_ binding: [String: Any], within: [String], op: NativeOperation) throws {}
        func checkActuator(_ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, op: NativeOperation) throws {}
        func directoryTarget(_ raw: Any?) throws -> [String: Any]? { nil }
        func observationTarget(_ raw: Any?) throws -> (wire: [String: Any], node: String) { throw Failure.perform }
        func observePointer(_ binding: [String: Any]) {}
        func aimPointer(_ binding: [String: Any], intent: NativeIntent, receiver: String?) {}
    }

    private final class Document: NativeActionDocumentInput {
        func focus() throws -> NativeDocumentContext.Focus { .target }
        func select(requireSelection: Bool, check: () throws -> Void, onPreparation: (String) -> Void,
                    onNativePreparation: (NativePreparationEffect) -> Void) throws { XCTFail("unexpected preparation") }

    }

    private final class Objects: NativeControlObjectAccess {
        func observedWindowDocument(_ ref: String, matching window: AXUIElement) -> String? {
            XCTFail("unexpected drag destination query")
            return nil
        }

        let action: String
        let standard: Bool
        let fails: Bool
        let performed: () -> Void
        private(set) var calls = 0
        var closeButton: AXUIElement?
        var retainReferences = false
        var receiveSelection: ((String) -> Void)?
        var role = kAXButtonRole
        var buttonMenu: (@MainActor () -> WindowGeometry.WindowMapping?)?
        var frontWindow = false

        init(action: String, standard: Bool, fails: Bool, performed: @escaping () -> Void) {
            self.action = action
            self.standard = standard
            self.fails = fails
            self.performed = performed
        }

        func retainNode(_ ref: String) -> (() -> Void)? { retainReferences ? {} : nil }
        func nativeActionFacts(_ ref: String) throws -> NativeElementControl.ActionFacts {
            try nativeExplicitActionFacts(ref, request: action)
        }
        func nativeExplicitActionFacts(_ ref: String, request: String) throws -> NativeElementControl.ActionFacts {
            var facts = NativeElementControl.ActionFacts(role: role,
                actions: [.init(name: action, description: nil)], enabled: true,
                applicationMenuContext: false, foreground: false)
            if role == kAXWindowRole, action == kAXRaiseAction {
                facts.windowRaiseObservation = {
                    .init(owner: 71, original: 52, frontOwner: self.frontWindow ? 71 : 72, focused: 52,
                          sameFocusedObject: true, windows: [.init(id: 52, pid: 71, frame: .init(x: 0, y: 0, width: 50, height: 50))])
                }
            }
            facts.buttonMenu = buttonMenu
            facts.windowCloseCandidate = closeButton
            facts.documentEvidence = standard ? .standard(Document()) : .other
            return facts
        }
        func executeNativeExplicitAction(
            _ ref: String, request: String, action: String, onDispatch: @MainActor () throws -> Void,
            onReturned: @MainActor () -> Void
        ) throws {
            try onDispatch()
            calls += 1
            performed()
            onReturned()
            if fails { throw Failure.perform }
        }
        private(set) var actionInvocation: (ref: String, name: String, diagnosticWindow: CGWindowID?)?

        func executeNativeAction(
            _ ref: String, action: String, description: String?, requirement: NativeClickContract.ActionRequirement?,
            diagnosticWindow: CGWindowID?, onDispatch: @MainActor () throws -> Void, onReturned: @MainActor () -> Void
        ) throws {
            try onDispatch()
            calls += 1
            actionInvocation = (ref, action, diagnosticWindow)
            performed()
            onReturned()
            if fails { throw Failure.perform }
        }
        func executeNativeSelection(
            _ ref: String, contract: NativeSelectionContract, originalWindow: () throws -> NativeFixedInputWindow?,
            onDispatch: @MainActor () throws -> Void,
            onReturned: @MainActor () -> Void
        ) throws -> NativeElementControl.ActionResult {
            guard let receiveSelection else { throw Failure.perform }
            try onDispatch()
            calls += 1
            receiveSelection(ref)
            onReturned()
            return .init(verified: true, detail: "Original row selected")
        }
        func executeNativeTextValue(
            _ ref: String, contract: NativeElementControl.TextValueContract, text: String,
            onDispatch: NativeUnitBoundary.Dispatch, originalWindow: () throws -> AXUIElement?
        ) throws -> NativeElementControl.ActionResult { throw Failure.perform }
    }
}

extension NativeExplicitPressWindowReadTests {
    func testElementAdmissionUsesOneQualifiedBindingAndDispatchChecksAgain() throws {
        let runtime = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                      cancelForSharingStop: {})
        let base = runtime.controlAccess
        let target = try NativeTarget(["session": "session", "instance": "host", "rootWindow": "51",
                                       "surface": "document", "node": "button", "capture": NSNull()]).wire
        for action in [true, false] {
            let scopes = Scope(input: nil)
            scopes.original = target
            let objects = Objects(action: kAXPressAction, standard: false, fails: false) {}
            objects.retainReferences = true
            let contract = NativePrimitiveContract(id: "unit", node: "button", within: [], actuator: nil,
                receiver: nil, basis: [], unit: action ? .action(kAXPressAction, nil) : .keyboard(.key))
            let access = NativeControlAccess(scopes: scopes, units: base.units, captures: base.captures,
                desktop: base.desktop, objects: objects, accessibilityActivation: base.accessibilityActivation,
                sharing: base.sharing, contracts: OfferedClick(contract), drags: base.drags, recordEffect: {})
            let command = try NativeUnitCommand(["kind": action ? "native_action" : "key_sequence",
                "primitiveId": contract.id, "target": target, "foreground": false])
            let intent = try NativeIntent(["kind": action ? "action" : "key",
                "parameters": action ? ["action": kAXPressAction] : ["key": "a"]], mode: "write")
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: target,
                                     release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let resolved = try ResolveNativeTargetPass.run(command, op: op, access: access)
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let boundary = try NativeUnitBoundary.make(
                command, op: op, resolved: resolved, receipt: receipt, access: access)
            try CheckNativeWriteBoundaryPass.run(boundary)
            XCTAssertEqual(scopes.membershipReads, [true])
            XCTAssertEqual(scopes.addressedReads, [action])
            scopes.blockedWindows = ["new-sheet"]
            XCTAssertThrowsError(try boundary.beforeDispatch()) {
                XCTAssertEqual(($0 as? DriverError)?.code, .blockedByModal)
            }
            XCTAssertEqual(scopes.membershipReads, [true, true])
            XCTAssertEqual(scopes.addressedReads, [action, action])
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertFalse(op.inputStarted)
        }
    }

    func testImageRootProviderPreparationPrecedesTheLiveKeyBoundaryWithoutReplacingIt() throws {
        for scenario in ["plain", "helper", "noAX", "noCG", "untrusted", "shortcut", "replaced"] {
            var stages: [String] = []
            var query = NativeWindowQueryAPI(attribute: { _, _ in nil })
            query.trusted = { stages.append("collect"); return false }
            let owner = NSRunningApplication.current
            // A confirmed in-bundle helper may own the physical window.
            // Provider preparation still belongs to the registered application.
            let pid = scenario == "helper" ? owner.processIdentifier + 1 : owner.processIdentifier
            let process = NativeProcessIdentity(pid: pid, parent: scenario == "helper" ? owner.processIdentifier : 0,
                                                seconds: 1, microseconds: 0, executable: "/owned-fixture")
            let mapping = WindowGeometry.WindowMapping(
                id: 710, pid: process.pid, frame: CGRect(x: 20, y: 30, width: 80, height: 90),
                title: "Document", width: 80, height: 90)
            let native = NativeWindows.Window(application: owner, process: process, mapping: mapping, onScreen: true)
            let state = NativeDesktopState(applications: NativeApplicationAccess(windowQuery: query),
                                           appSelections: AppSelections(validateOwner: { _ in }))
            let runtime = NativeExecution(state: state, session: "session", cancelActive: {}, cancelForSharingStop: {})
            runtime.directory = NativeDirectory(state: state, session: "session", windowServices: .init(
                trusted: { scenario != "untrusted" },
                activate: { app in
                    XCTAssertTrue(app.isEqual(owner))
                    stages.append("provider")
                    return .init(kind: .requestReturned, attribute: .manual, writeStatus: .success)
                },
                list: { _ in stages.append("list"); return [] }, owner: { _ in },
                process: { _ in scenario == "replaced" ? nil : process }, presence: { _ in .absent }))
            let access = runtime.resourceAccess
            let instance = state.appSelections.get(owner: owner, root: "first")
            access.directory.remember(.init(
                owner: owner, window: "first", scope: "surface", parent: nil,
                element: scenario == "noAX" ? nil : AXUIElementCreateApplication(1101),
                native: scenario == "noCG" ? nil : native))
            let begin = try NativeBeginRequest([
                "mode": "write",
                "intent": ["kind": "key", "parameters": ["key": scenario == "shortcut" ? "super+a" : "Tab"],
                           "globalInput": false],
                "target": ["session": "session", "instance": instance.id, "rootWindow": "first",
                           "surface": "surface", "node": NSNull(), "capture": NSNull()]
            ])
            let retained = try ResolveNativeResourceTargetPass.run(begin, access: access)
            XCTAssertTrue(stages.isEmpty)
            // No AX catalogue contains the claimed window. Even a successful
            // provider setter cannot authorize a stale target or trigger a key.
            XCTAssertThrowsError(try NativeResourceScope.prepareAndCheck(begin, resolved: retained, access: access))
            let requiresProvider = scenario == "plain" || scenario == "helper"
            XCTAssertEqual(stages, requiresProvider ? ["provider", "list", "collect"] : ["list", "collect"], scenario)
            XCTAssertFalse(state.effectPossible)
        }
    }

    func testPlainWindowKeyResolvesTheRegisteredRootLiveOnlyAfterTheLease() throws {
        var catalogues = 0, collections = 0
        var query = NativeWindowQueryAPI(attribute: { _, _ in nil })
        query.trusted = { collections += 1; return false }
        let owner = NSRunningApplication.current
        let state = NativeDesktopState(applications: NativeApplicationAccess(windowQuery: query),
                                       appSelections: AppSelections(validateOwner: { _ in }))
        let runtime = NativeExecution(state: state, session: "session", cancelActive: {}, cancelForSharingStop: {})
        runtime.directory = NativeDirectory(state: state, session: "session", windowServices: .init(
            list: { _ in catalogues += 1; return [] }))
        let access = runtime.resourceAccess
        let instance = state.appSelections.get(owner: owner, root: "first")
        let sibling = state.appSelections.get(owner: owner, root: "second")
        access.directory.remember(.init(owner: owner, window: "first", scope: "surface", parent: nil,
                                        element: AXUIElementCreateApplication(1101), native: nil))
        func request(_ id: String, _ root: String, session: String = "session") throws -> NativeBeginRequest {
            try NativeBeginRequest([
                "mode": "write", "intent": ["kind": "key", "parameters": ["key": "Tab"], "globalInput": false],
                "target": ["session": session, "instance": id, "rootWindow": root, "surface": "surface",
                           "node": NSNull(), "capture": NSNull()]
            ])
        }

        for wrong in [try request("unknown", "first"), try request(sibling.id, "first"),
                      try request(instance.id, "second"),
                      try request(instance.id, "first", session: "other")] {
            XCTAssertThrowsError(try ResolveNativeResourceTargetPass.run(wrong, access: access)) {
                XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
            }
        }
        let begin = try request(instance.id, "first")
        let retained = try ResolveNativeResourceTargetPass.run(begin, access: access)
        XCTAssertEqual(catalogues, 0)
        XCTAssertEqual(collections, 0)
        let original = try XCTUnwrap(begin.value["target"] as? [String: Any])
        XCTAssertTrue(NSDictionary(dictionary: retained.initial).isEqual(to: original))
        // The original root is absent from the current AX catalogue. Its registration cannot admit the write.
        XCTAssertThrowsError(try CheckNativeResourceBoundaryPass.run(retained, mode: "write", access: access)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
        XCTAssertEqual(catalogues, 1)
        XCTAssertEqual(collections, 1)
        XCTAssertFalse(state.effectPossible)
    }

    func testPlainWindowKeyUsesOneAdmissionScopeAndKeepsLaterChecksLive() throws {
        let runtime = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                      cancelForSharingStop: {})
        let base = runtime.controlAccess
        let target = try NativeTarget(["session": "session", "instance": "host", "rootWindow": "51",
                                       "surface": "document", "node": NSNull(), "capture": NSNull()]).wire
        for kind in ["prepare_receiver", "key_sequence"] {
            let scopes = Scope(input: nil)
            scopes.original = target
            scopes.keyboardWindow = AXUIElementCreateApplication(1101)
            let contract = NativePrimitiveContract(
                id: "key", node: nil, within: [], actuator: nil, receiver: nil, basis: [], unit: .keyboard(.key),
                preparationOptions: [.background])
            // Only the scope port owns this window. Resolving it a second time
            // through the units registry would lose the original binding.
            let access = NativeControlAccess(
                scopes: scopes, units: base.units, captures: base.captures, desktop: base.desktop, objects: base.objects,
                accessibilityActivation: base.accessibilityActivation, sharing: base.sharing, contracts: OfferedClick(contract),
                drags: base.drags, recordEffect: { XCTFail("selection must not post input") }, windowReads: base.windowReads)
            let command = try NativeUnitCommand(["kind": kind, "primitiveId": contract.id, "target": target,
                                                 "foreground": false])
            let intent = try NativeIntent(["kind": "key", "parameters": ["key": "a"]], mode: "write")
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: target,
                                     release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let resolved = try ResolveNativeTargetPass.run(command, op: op, access: access)
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let boundary = try NativeUnitBoundary.make(command, op: op, resolved: resolved, receipt: receipt, access: access)
            try CheckNativeWriteBoundaryPass.run(boundary)
            XCTAssertNoThrow(try NativeRoutePipeline.select(
                command, op: op, resolved: resolved, boundary: boundary, receipt: receipt, access: access))
            let unit = try base.units.keyboardUnit(resolved.binding.unit, actuator: nil, receiver: nil)
            XCTAssertEqual(unit.window, scopes.keyboardWindow)
            XCTAssertEqual(unit.windowRead?.scope, "document")
            XCTAssertTrue(unit.windowRead?.updates === base.windowReads)
            XCTAssertTrue(unit.windowCommandScope)
            XCTAssertFalse(unit.boundaryCoverageComplete)
            XCTAssertEqual(scopes.inputBindingReads, 1)
            // Surface IDs in this native sample are not the public window
            // references allocated by the following application observation.
            scopes.blockedWindows = ["4", "new-sheet"]
            func checkRefusal(_ error: Error) {
                XCTAssertEqual((error as? DriverError)?.code, .blockedByModal)
                let refusal = NativeExecutionReceipt(target: target, onEffect: { XCTFail("refusal posted input") })
                refusal.recordFailure(error)
                XCTAssertEqual(refusal.dispatch, "notDispatched")
                XCTAssertEqual(refusal.errorCode, .blockedByModal)
                XCTAssertTrue(NSDictionary(dictionary: refusal.target).isEqual(to: target))
                XCTAssertTrue(refusal.detail.contains("modal"))
                for identity in scopes.blockedWindows {
                    XCTAssertFalse(refusal.detail.contains(identity), refusal.detail)
                }
            }
            XCTAssertThrowsError(try boundary.checkConditions()) { checkRefusal($0) }
            XCTAssertEqual(scopes.membershipReads, [true, true])
            XCTAssertThrowsError(try ResolveNativeTargetPass.run(command, op: op, access: access)) { checkRefusal($0) }
            XCTAssertEqual(scopes.inputBindingReads, 3)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertFalse(op.inputStarted)
        }
    }

    func testCapturedClickAdmissionUsesItsResolvedScopeAndLiveCheckSeesANewModal() throws {
        let runtime = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                      cancelForSharingStop: {})
        let base = runtime.controlAccess
        let target = try NativeTarget(["session": "session", "instance": "host", "rootWindow": "51",
                                       "surface": "document", "node": NSNull(), "capture": "image"]).wire
        let scopes = Scope(input: nil)
        scopes.original = target
        let offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
                                        admission: .ready, reason: nil, preparationOptions: [])
        let contract = NativePrimitiveContract(id: "pointer", node: nil, within: [], actuator: nil, receiver: nil,
                                               basis: [], unit: .pointer(.click), click: offer)
        let access = NativeControlAccess(scopes: scopes, units: base.units, captures: base.captures,
            desktop: base.desktop, objects: base.objects, accessibilityActivation: base.accessibilityActivation,
            sharing: base.sharing, contracts: OfferedClick(contract), drags: base.drags, recordEffect: {})
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": contract.id,
                                             "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": ["x": 24.0, "y": 30.0]], mode: "write")
        let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: target,
                                 clickContract: "v3", release: {}, cancelActive: {})
        defer { _ = op.finish() }
        let resolved = try ResolveNativeTargetPass.run(command, op: op, access: access)
        XCTAssertEqual(scopes.inputBindingReads, 1)
        let receipt = NativeExecutionReceipt(target: target, onEffect: {})
        let boundary = try NativeUnitBoundary.make(command, op: op, resolved: resolved, receipt: receipt, access: access)
        try CheckNativeWriteBoundaryPass.run(boundary)
        XCTAssertEqual(scopes.inputBindingReads, 1)
        scopes.blockedWindows = ["new-sheet"]
        XCTAssertThrowsError(try boundary.checkConditions()) { XCTAssertEqual(($0 as? DriverError)?.code, .blockedByModal) }
        XCTAssertEqual(scopes.inputBindingReads, 2)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
    }

    private final class OfferedClick: NativeContractLookup {
        let contract: NativePrimitiveContract
        private let basis = NativeSelectionBasis(access: NativeApplicationAccess())
        init(_ contract: NativePrimitiveContract) { self.contract = contract }
        func primitiveContracts(_ token: String) -> [NativePrimitiveContract] { [contract] }
        func selectionBasis(_ token: String) -> NativeSelectionBasis { basis }
    }

    /// The sender, local foreground and provider failures are substitutes. The
    /// decision about sending and the write pipeline are the production code.
    private final class WriteActivity: NativeApplicationContextInput {
        enum State: CaseIterable { case background, noReply, unavailable, providerGone, foreground, shortBudget }
        let state: State
        private(set) var requests: [NativeApplicationContextUnit.Requirement] = []
        private(set) var posts = 0
        private(set) var waits = 0

        init(_ state: State) { self.state = state }

        func prepare(
            requirement: NativeApplicationContextUnit.Requirement, check: @escaping @MainActor () throws -> Void,
            onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
            onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void
        ) async throws -> NativeApplicationContextUnit.Outcome {
            requests.append(requirement)
            if state == .providerGone { throw DriverError("local activity host unavailable", code: .inputUnavailable) }
            return try await NativeApplicationContextUnit.prepare(
                pid: 71, requirement: requirement,
                sample: {
                    let active: Bool? = self.state == .noReply && self.posts > 0 ? nil : self.waits > 0
                    return .init(foregroundPID: self.state == .foreground ? 71 : 73, reportedActive: active)
                }, alreadyPosted: {
                    NativeApplicationContextUnit.reusePost(self.posts > 0 ? .process : nil, active: $0)
                }, make: { _ in self.state == .unavailable ? nil : CGEvent(source: nil) },
                post: { _, _ in self.posts += 1 }, check: check, onPreparation: onPreparation,
                onNativePreparation: onNativePreparation, wait: { _ in self.waits += 1 })
        }
    }

    func testOriginalUserKeyWindowCanBeFrontOnItsOwnDisplay() {
        let original = NativeWindowOrder.Window(id: 52, pid: 71, frame: CGRect(x: 80, y: 50, width: 300, height: 200))
        let other = NativeWindowOrder.Window(id: 19, pid: 55, frame: CGRect(x: 900, y: 0, width: 300, height: 200))
        let sibling = NativeWindowOrder.Window(id: 53, pid: 71, frame: original.frame.offsetBy(dx: 300, dy: 0))
        let obscuringPeer = NativeWindowOrder.Window(id: 54, pid: 71, frame: original.frame.offsetBy(dx: 299, dy: 0))
        let obscuringOther = NativeWindowOrder.Window(id: 20, pid: 55, frame: original.frame)
        func refusal(_ rows: [NativeWindowOrder.Window]?, originalID: CGWindowID? = 52, frontOwner: pid_t? = 71,
                     focused: CGWindowID? = 52, sameFocusedObject: Bool = false) -> String? {
            NativeWindowOrder.RaiseObservation(owner: 71, original: originalID, frontOwner: frontOwner, focused: focused,
                                              sameFocusedObject: sameFocusedObject, windows: rows).refusal
        }
        XCTAssertNil(refusal([original, other], focused: nil))
        XCTAssertNil(refusal([other, sibling, original]))
        XCTAssertNil(refusal([other, original], originalID: nil, sameFocusedObject: true))
        XCTAssertNotNil(refusal([other, original], originalID: nil, sameFocusedObject: false))
        XCTAssertNotNil(refusal([other, original], focused: sibling.id))
        XCTAssertNotNil(refusal([other, original], frontOwner: other.pid))
        XCTAssertNotNil(refusal([original], focused: 53, sameFocusedObject: true))
        XCTAssertNotNil(refusal([obscuringPeer, original]))
        XCTAssertNotNil(refusal([obscuringOther, original]))
        XCTAssertNotNil(refusal([other], sameFocusedObject: true))
        XCTAssertNotNil(refusal(nil))
    }

    func testOnlyTheOriginalFrontWindowCanSatisfyRaiseWithoutCallingAX() async throws {
        let runtime = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                      cancelForSharingStop: {})
        let base = runtime.controlAccess
        let window = kAXWindowRole, button = kAXButtonRole
        for (role, name, requestName, front, menuScope) in [
            (window, kAXRaiseAction, kAXRaiseAction, false, false), (window, kAXRaiseAction, "置于最前", true, false),
            (window, kAXRaiseAction, "置于最前", false, true), (window, kAXRaiseAction, kAXRaiseAction, true, true),
            (button, kAXRaiseAction, kAXRaiseAction, false, false), (button, "customAction", "置于最前", false, false)
        ] {
            let target = try NativeTarget(["session": "session", "instance": "host", "rootWindow": "51",
                                          "surface": "document", "node": "original", "capture": NSNull()]).wire
            let scope = Scope(input: nil)
            scope.original = target
            let objects = Objects(action: name, standard: false, fails: false) {}
            objects.role = role
            objects.retainReferences = true
            objects.frontWindow = front
            let description = name == requestName ? nil : requestName
            let contract = NativePrimitiveContract(id: "action", node: "original", within: [], actuator: nil,
                receiver: nil, basis: [], unit: menuScope ? .menuAction(name, description) : .action(name, description))
            let access = NativeControlAccess(scopes: scope, units: base.units, captures: base.captures,
                desktop: base.desktop, objects: objects, accessibilityActivation: base.accessibilityActivation,
                sharing: base.sharing, contracts: OfferedClick(contract), drags: base.drags, recordEffect: {})
            let intent = try NativeIntent(["kind": "action", "parameters": ["action": requestName]], mode: "write")
            let op = NativeOperation(timeoutMs: 2000, writable: true, intent: intent, target: target,
                                     intentEvidence: true, release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let result = try await NativeWritePipeline.execute(["operation": op.token, "step": 1, "command":
                ["kind": "native_action", "primitiveId": contract.id, "target": target, "foreground": false]
                    as [String: Any]], operation: { _ in op }, access: access, launch: runtime.launchAccess)
            let windowRaise = role == window && name == kAXRaiseAction
            XCTAssertEqual(result["dispatch"] as? String, windowRaise ? "notDispatched" : "dispatched",
                           String(describing: result["detail"]))
            XCTAssertEqual(objects.calls, windowRaise ? 0 : 1)
            XCTAssertEqual(scope.foregroundScopeReads, windowRaise ? 0 : 1)
            XCTAssertEqual(result["satisfiedIntent"] as? String, windowRaise && front ? "windowAlreadyFront" : nil)
            XCTAssertEqual(result["errorCode"] as? String, windowRaise && !front ? "input_unavailable" : nil)
            XCTAssertTrue((result["preparation"] as? [String])?.isEmpty == true)
            if windowRaise && !front {
                XCTAssertNil(result["retryReason"] as? String)
                XCTAssertEqual(result["detail"] as? String, "the original application's process is not frontmost")
            }
        }
    }

    func testOrdinaryAXSelectionAndPressKeepTheirAddressedWindowWithOptionalActivity() async throws {
        let rowSelection = NativeSelectionContract.row(.init(owner: AXUIElementCreateApplication(71), method: .replaceRows))
        let execution = NativeExecution(state: NativeDesktopState(), session: "session", cancelActive: {},
                                        cancelForSharingStop: {})
        let base = execution.controlAccess
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        for state in WriteActivity.State.allCases {
            for order in [["row", "button"], ["button", "row"]] {
                let activity = WriteActivity(state)
                var received: [String] = []
                for node in order {
                    let row = node == "row", window = row ? "first" : "second"
                    let target = try NativeTarget(["session": "session", "instance": "sameHost", "rootWindow": window,
                                                   "surface": "surface-" + window, "node": node, "capture": NSNull()]).wire
                    let scope = Scope(input: nil)
                    scope.original = target
                    scope.activity = activity
                    let objects = Objects(action: kAXPressAction, standard: false, fails: false) {}
                    objects.receiveSelection = { received.append($0) }
                    objects.retainReferences = true
                    let offer = NativeClickContract(routeFamily: row ? rowSelection.family : "macos.axAction.AXPress",
                                                    delivery: row ? .objectSelection : .objectAction, admission: .ready,
                                                    reason: nil, preparationOptions: [])
                    let contract = NativePrimitiveContract(id: "selected", node: node, within: [], actuator: nil,
                                                           receiver: nil, basis: [], unit: row ? .selection(rowSelection)
                                                            : .action(kAXPressAction, nil), click: offer)
                    let access = NativeControlAccess(
                        scopes: scope, units: base.units, captures: base.captures, desktop: base.desktop,
                        objects: objects, accessibilityActivation: base.accessibilityActivation, sharing: base.sharing,
                        contracts: OfferedClick(contract), drags: base.drags, recordEffect: {})
                    let op = NativeOperation(timeoutMs: state == .shortBudget ? 100 : 3000, writable: true, intent: intent,
                                             target: target, clickContract: "v3", release: {}, cancelActive: {})
                    defer { _ = op.finish() }
                    let request: [String: Any] = ["operation": op.token, "step": 1, "command": [
                        "kind": row ? "native_selection" : "native_action", "primitiveId": contract.id,
                        "target": target, "foreground": false] as [String: Any]]
                    let result = try await NativeWritePipeline.execute(request, operation: { _ in op }, access: access,
                                                                       launch: execution.launchAccess)
                    XCTAssertEqual(result["dispatch"] as? String, "dispatched", String(describing: result["detail"]))
                    if state == .background {
                        let replay = try await NativeWritePipeline.execute(request, operation: { _ in op }, access: access,
                                                                           launch: execution.launchAccess)
                        XCTAssertEqual(replay["dispatch"] as? String, "dispatched")
                    }
                    XCTAssertEqual(objects.calls, 1)
                    if let action = objects.actionInvocation { received.append(action.ref) }
                }
                XCTAssertEqual(received, order, "The two windows of one host must keep their own selected element")
                XCTAssertEqual(activity.requests, state == .shortBudget ? [] : [.objectWrite, .objectWrite])
                XCTAssertEqual(activity.posts, state == .background || state == .noReply ? 1 : 0)
                XCTAssertEqual(activity.waits, state == .background ? 1 : 0)
            }
        }
    }
}
