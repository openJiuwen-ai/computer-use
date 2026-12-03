// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeMenuTrackingTests: XCTestCase {
    func testPresentedBranchDoesNotNeedOpenerOrCancelActions() async throws {
        let opener = AXUIElementCreateApplication(71001), menu = AXUIElementCreateApplication(71002)
        let leaf = AXUIElementCreateApplication(71003)
        let branches = NativeMenuUnit.ancestorBranches([opener, menu, leaf], role: {
            CFEqual($0, menu) ? kAXMenuRole : kAXMenuBarItemRole
        })
        let branch = try XCTUnwrap(branches.first)
        XCTAssertEqual(branches.count, 1)
        XCTAssertTrue(CFEqual(branch.menu, menu))
        XCTAssertTrue(CFEqual(branch.opener, opener))
        let presented = WindowGeometry.WindowMapping(id: 827, pid: 511,
            frame: CGRect(x: 20, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        let existing = try await NativeMenuUnit.prepareTrackingBranch(
            pointerTracking: true, popup: { presented }, open: { XCTFail("An already open menu belongs to its opener") })
        XCTAssertEqual(existing?.id, presented.id)
    }

    func testMenuTrackingOnlyOwnsBranchesItOpens() async throws {
        let existing = WindowGeometry.WindowMapping(id: 827, pid: 511,
            frame: CGRect(x: 20, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        let submenu = WindowGeometry.WindowMapping(id: 828, pid: 511,
            frame: CGRect(x: 120, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        for pointerTracking in [false, true] {
            var opened = [CGWindowID](), cancelled = [CGWindowID]()
            do {
                try await NativeMenuUnit.withTrackingCompletion(pointerPreparation: nil, perform: { _ in
                    let current = try await NativeMenuUnit.prepareTrackingBranch(
                        pointerTracking: pointerTracking, popup: { existing }, open: { opened.append(existing.id) })
                    XCTAssertEqual(current?.id, existing.id)
                    let fresh = try await NativeMenuUnit.prepareTrackingBranch(pointerTracking: pointerTracking, popup: {
                        opened.contains(submenu.id) ? submenu : nil
                    }, open: { opened.append(submenu.id) })
                    XCTAssertEqual(fresh?.id, pointerTracking ? submenu.id : nil)
                    throw DriverError("the menu item changed before dispatch", code: .staleTarget)
                }, close: { delivered in
                    XCTAssertFalse(delivered)
                    cancelled += opened.reversed()
                    return true
                })
                XCTFail("the original dispatch failure should propagate")
            } catch let error as DriverError {
                XCTAssertEqual(error.code, .staleTarget)
            }
            XCTAssertEqual(opened, [submenu.id])
            XCTAssertEqual(cancelled, [submenu.id])
        }
    }

    func testRequestedMenuOnlyPressesAncestorsThatHaveNoProvedPopup() async throws {
        let present = WindowGeometry.WindowMapping(id: 827, pid: 511,
            frame: CGRect(x: 20, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        let ancestors: [CGWindowID] = [present.id, 828]
        for hasPresentedPopup in [true, false] {
            var checks = 0
            var pressed = [CGWindowID]()
            try await NativeMenuUnit.openRequestedAncestors(ancestors, check: { checks += 1 }, presented: { ancestor in
                hasPresentedPopup && ancestor == present.id ? present : nil
            }, press: { pressed.append($0) })
            XCTAssertEqual(checks, 2, "Every ancestor needs a live path check")
            XCTAssertEqual(pressed, hasPresentedPopup ? [828] : ancestors)
        }
    }

    func testRequestedMenuRetainsARealOpeningErrorAndDoesNotPressLaterAncestors() async throws {
        let present = WindowGeometry.WindowMapping(id: 827, pid: 511,
            frame: CGRect(x: 20, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        var pressed = [CGWindowID]()
        do {
            try await NativeMenuUnit.openRequestedAncestors([present.id, 828, 829], check: {}, presented: { ancestor in
                ancestor == present.id ? present : nil
            }, press: { ancestor in
                pressed.append(ancestor)
                if ancestor == 828 { throw DriverError("menu opening was not confirmed", code: .executionUnknown) }
            })
            XCTFail("The actual ancestor error must end the requested opening")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .executionUnknown)
        }
        XCTAssertEqual(pressed, [828])
    }

    func testDesiredOpenOnlyPressesWhenTheRequestedMenuNeedsOpening() async throws {
        for (isOpen, opensMenu, becomesOpen) in [
            (true, true, false), (false, true, true), (false, true, false), (true, false, false),
        ] {
            var effects = [String]()
            var samples = 0
            let satisfied = try await NativeMenuUnit.performMenuAction(opensMenu: opensMenu, isAlreadyOpen: {
                samples += 1
                return isOpen || becomesOpen && effects.contains("prepared ancestor")
            }, prepare: {
                effects.append("prepared ancestor")
            }, press: {
                effects.append("pressed target")
            })
            if opensMenu && isOpen {
                XCTAssertTrue(satisfied)
                XCTAssertEqual(effects, [])
                XCTAssertEqual(samples, 1)
            } else if opensMenu && becomesOpen {
                XCTAssertTrue(satisfied)
                XCTAssertEqual(effects, ["prepared ancestor"])
                XCTAssertEqual(samples, 2)
            } else {
                XCTAssertFalse(satisfied)
                XCTAssertEqual(effects, ["prepared ancestor", "pressed target"])
                XCTAssertEqual(samples, opensMenu ? 2 : 0)
            }
        }
    }

    func testConfirmedOpenReceiptPreservesAncestorDispatch() {
        for ancestorDispatched in [false, true] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            if ancestorDispatched { receipt.dispatch = "unknown" }
            let alreadySatisfied = BuildNativeMenuRoutePass.completeDispatch(presented: true, evidence: true, receipt: receipt)
            CompleteNativeDispatchPass.run(alreadySatisfied: alreadySatisfied, receipt: receipt)
            XCTAssertEqual(receipt.confirmation, "confirmed")
            XCTAssertEqual(receipt.satisfiedIntent, ancestorDispatched ? nil : "openMenu")
            XCTAssertEqual(receipt.dispatch, ancestorDispatched ? "dispatched" : "notDispatched")
        }
    }

    func testDesiredOpenNeedsTheOriginalChildAndDistinctAncestorsInOneNativeSample() throws {
        let parent = WindowGeometry.WindowMapping(id: 827, pid: 511,
            frame: CGRect(x: 20, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        let child = WindowGeometry.WindowMapping(id: 828, pid: 511,
            frame: CGRect(x: 120, y: 30, width: 100, height: 70), title: nil, width: 100, height: 70)
        func row(_ mapping: WindowGeometry.WindowMapping, owner: pid_t? = nil) -> [String: Any] {
            [kCGWindowNumber as String: NSNumber(value: mapping.id),
             kCGWindowOwnerPID as String: NSNumber(value: owner ?? mapping.pid),
             kCGWindowLayer as String: NSNumber(value: CGWindowLevelForKey(.popUpMenuWindow)),
             kCGWindowBounds as String: ["X": mapping.frame.minX, "Y": mapping.frame.minY,
                                          "Width": mapping.frame.width, "Height": mapping.frame.height]]
        }
        func accepts(_ rows: [[String: Any]]?, parentMapping: WindowGeometry.WindowMapping? = nil,
                     pathCurrent: Bool = true) -> Bool {
            NativeMenuUnit.requestedMenuIsPresented(["child", "parent"], pid: child.pid, popup: { menu in
                menu == "child" ? child : parentMapping ?? parent
            }, revalidate: { pathCurrent }, snapshot: { rows })
        }
        XCTAssertTrue(accepts([row(parent), row(child)]))
        XCTAssertFalse(accepts([row(parent), row(child, owner: 512)]))
        XCTAssertFalse(accepts([row(parent), row(child)], parentMapping: child))
        XCTAssertFalse(accepts([row(parent)]))
        XCTAssertFalse(accepts([row(child)]))
        XCTAssertFalse(accepts([row(parent), row(child)], pathCurrent: false))
        XCTAssertFalse(accepts(nil))
    }

    func testTrackingPreparationAndCancelledMenuClickUseActualPairedDispatch() async throws {
        enum Scenario { case receiverLost, cancelled, releaseUnavailable }
        let point = CGPoint(x: 24, y: 36), window: CGWindowID = 827
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [:],
            foreground: false, element: true)
        let entry = try XCTUnwrap(NSEvent.enterExitEvent(with: .mouseEntered, location: point, modifierFlags: [],
            timestamp: 0, windowNumber: Int(window), context: nil, eventNumber: 0, trackingNumber: 0, userData: nil)?.cgEvent)
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "menu", "node": "item", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "menu-pointer",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")

        for scenario in [Scenario.receiverLost, .cancelled, .releaseUnavailable] {
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target)
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let callbacks = DispatchNativeClickPass.pointerCallbacks(markDispatch: {
                receipt.dispatch = "unknown"
                operation.recordInputDispatch()
            }, receipt: receipt, evidence: evidence)
            let sequence = try NativePointerEvents(request: request, from: point, to: nil,
                viewport: CGSize(width: 100, height: 80), source: Input.source(), windowID: window)
            var events = [CGEventType](), stages = [NativeInputActivity.Stage]()
            var settleAfterClick = [Bool]()
            let task = Task { @MainActor in
                try await NativeMenuUnit.withTrackingCompletion(pointerPreparation: receipt.recordNonRepeatablePreparation,
                    perform: { tracking in
                        try await sequence.deliver(entry: entry, check: { _, _ in
                            if scenario == .receiverLost, events.last == .mouseMoved {
                                throw DriverError("the original menu receiver changed", code: .inputUnavailable)
                            }
                        }, post: { event, screen in
                            XCTAssertEqual(screen, point)
                            events.append(event.type)
                            stages.append(NativeInputActivity.stage)
                            if event.type == .leftMouseDown { withUnsafeCurrentTask { $0?.cancel() } }
                        }, canRelease: { scenario != .releaseUnavailable }, skipped: receipt.recordCleanupUnknown,
                            onDispatch: callbacks.dispatch, onPosted: callbacks.posted,
                            willPostPointerPreparation: tracking.willPostPointerPreparation,
                            onNativePreparation: evidence.record, onPairedGestureDelivered: {
                                tracking.pointerDelivered()
                                receipt.dispatch = "dispatched"
                            })
                    }, close: {
                        settleAfterClick.append($0)
                        return true
                    })
            }
            do {
                try await task.value
                XCTFail("menu delivery should return its original rejection or cancellation")
            } catch {
                XCTAssertEqual(error is CancellationError, scenario != .receiverLost)
                BuildNativeClickFailurePass.run(error, command: command, operation: operation,
                    offer: nil, receipt: receipt, evidence: evidence)
            }
            XCTAssertEqual(Array(stages.prefix(2)), [.preparation, .preparation])
            XCTAssertEqual(receipt.preparation, ["window-directed tracking entry", "window-directed hover"])
            XCTAssertNil(receipt.retryReason)
            switch scenario {
            case .receiverLost:
                XCTAssertEqual(events, [entry.type, .mouseMoved])
                XCTAssertEqual(receipt.dispatch, "notDispatched")
                XCTAssertEqual(receipt.acceptedCount, 0)
                XCTAssertFalse(operation.inputStarted)
                let transport = evidence.wire["transportEvidence"] as? [String: Any]
                XCTAssertEqual(transport?["callEntered"] as? Bool, false)
                XCTAssertEqual(settleAfterClick, [false])
            case .cancelled:
                XCTAssertEqual(events, [entry.type, .mouseMoved, .leftMouseDown, .leftMouseUp])
                XCTAssertEqual(receipt.dispatch, "dispatched")
                XCTAssertEqual(receipt.acceptedCount, 1)
                XCTAssertEqual(receipt.cleanup, "complete")
                XCTAssertEqual(settleAfterClick, [true])
            case .releaseUnavailable:
                XCTAssertEqual(events, [entry.type, .mouseMoved, .leftMouseDown])
                XCTAssertEqual(receipt.dispatch, "partial")
                XCTAssertEqual(receipt.acceptedCount, 1)
                XCTAssertEqual(receipt.cleanup, "unknown")
                XCTAssertEqual(settleAfterClick, [false])
            }
        }
    }
}
