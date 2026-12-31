// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeGlobalClickExposureTests: XCTestCase {
    @MainActor
    func testTransientEditorRequiresExactElementAndWindow() {
        let editor = AXUIElementCreateApplication(getpid())
        let other = AXUIElementCreateSystemWide()
        func target(owner: AXUIElement) -> NativeGlobalClickTarget {
            NativeGlobalClickTarget(application: .current, window: 42, windowElement: owner,
                                    element: editor, point: { .zero })
        }
        let original = target(owner: editor)
        XCTAssertTrue(original.matchesEditor(editor, role: kAXTextFieldRole, id: 42))
        XCTAssertTrue(original.matchesEditor(editor, role: kAXTextAreaRole, id: 42))
        XCTAssertFalse(original.matchesEditor(other, role: kAXTextFieldRole, id: 42))
        XCTAssertFalse(original.matchesEditor(editor, role: kAXTextFieldRole, id: 43))
        XCTAssertFalse(original.matchesEditor(editor, role: kAXTextFieldRole, id: nil))
        XCTAssertFalse(original.matchesEditor(editor, role: kAXButtonRole, id: 42))
        XCTAssertFalse(target(owner: other).matchesEditor(editor, role: kAXTextFieldRole, id: 42))
    }

    @MainActor
    func testPopupChoiceNeedsOriginalOwnerExactReceiverAndLiveProof() throws {
        typealias Exposure = NativeGlobalClickTarget.Exposure
        let hit = Exposure(window: 2, hit: 9)
        XCTAssertEqual(hit, .otherWindow(9)) // unchanged outside the specific list choice
        XCTAssertTrue(hit.acceptsChoice(window: 2, owner: 2, popup: 9) { true })
        XCTAssertFalse(hit.acceptsChoice(window: 2, owner: 2, popup: 9) { false })
        for (sample, owner, popup): (Exposure, CGWindowID, CGWindowID) in [
            (.otherWindow(8), 2, 9), (hit, 3, 9), (hit, 2, 8), (.unresolved, 2, 9), (.target, 2, 9)
        ] {
            XCTAssertFalse(sample.acceptsChoice(window: 2, owner: owner, popup: popup) {
                XCTFail("other receivers cannot consume the popup proof")
                return true
            })
        }
        XCTAssertThrowsError(try hit.acceptsChoice(window: 2, owner: 2, popup: 9) {
            throw CancellationError()
        })
    }

    @MainActor
    func testPointerFirstRequiresPositiveCoverageAtEachPoint() {
        typealias Target = NativeGlobalClickTarget
        let center = CGPoint(x: 50, y: 50)
        let frame = CGRect(x: 0, y: 0, width: 100, height: 100)
        let visible = CGPoint(x: 80, y: 50)
        for status in [Target.Exposure.target, .unresolved, .otherWindow(7)] {
            let point = Target.pointerLocation(center: center, frame: {
                XCTFail("normal or unknown hits need no extra sampling")
                return frame
            }) { _ in status }
            XCTAssertEqual(point, center)
        }
        let found = Target.pointerLocation(center: center, frame: { frame }) {
            $0 == visible ? .target : .otherControl
        }
        XCTAssertEqual(found, visible)
        for status in [Target.Exposure.unresolved, .otherWindow(7)] {
            let point = Target.pointerLocation(center: center, frame: { frame }) {
                $0 == visible ? status : .otherControl
            }
            XCTAssertEqual(point, center)
        }
        XCTAssertNil(Target.pointerLocation(center: center, frame: { frame }, hit: { _ in .otherControl }))
    }

    @MainActor
    func testPointerFirstKeepsTargetAndModalBoundaries() {
        // 1 and 2 are different children of 0. No edge leaves modal 6.
        let parents = [1: 0, 2: 0, 3: 1, 4: 2, 5: 6]
        var path = [Int]()
        func classify(_ hit: Int) -> NativeGlobalClickTarget.Exposure {
            NativeGlobalClickTarget.coveredHit(hit: hit, target: 1, path: &path) { parents[$0] }
        }
        XCTAssertEqual(classify(1), .target)
        XCTAssertEqual(classify(3), .target)
        XCTAssertEqual(classify(4), .otherControl)
        XCTAssertEqual(classify(0), .unresolved)
        XCTAssertEqual(classify(5), .unresolved)
        XCTAssertEqual(classify(9), .unresolved)
    }

    @MainActor
    func testActivationQueriesOnceBeforeChoosingAPointerOrAPress() async throws {
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: ["button": "left"],
                                            foreground: false, element: true)
        for names in [nil, [], ["AXShowMenu"], ["AXPress", "AXPress"]] as [[String]?] {
            var reads = 0, presses = 0
            let pressed = try await NativeGlobalClickTarget.pressIfOffered(click, actions: {
                reads += 1
                return names
            }) { presses += 1 }
            XCTAssertEqual(reads, 1)
            XCTAssertEqual(pressed, names?.contains("AXPress") == true)
            XCTAssertEqual(presses, pressed ? 1 : 0)
        }
    }

    @MainActor
    func testUncertainActivationDoesNotReturnToPointerRoute() async throws {
        struct Uncertain: Error {}
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [String: Any](),
                                            foreground: false, element: true)
        var reads = 0, presses = 0
        do {
            _ = try await NativeGlobalClickTarget.pressIfOffered(click, actions: {
                reads += 1
                return ["AXPress"]
            }) {
                presses += 1
                throw Uncertain()
            }
            XCTFail("a failed press must propagate the error")
        } catch is Uncertain {}
        XCTAssertEqual(reads, 1)
        XCTAssertEqual(presses, 1)
    }

    @MainActor
    func testActivationExcludesExplicitPointerGestures() async throws {
        let options: [[String: Any]] = [["button": "right"], ["count": 2], ["x": 20, "y": 10]]
        for option in options {
            let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: option,
                                                foreground: false, element: option["x"] == nil)
            do {
                _ = try await NativeGlobalClickTarget.pressIfOffered(click, actions: {
                    XCTFail("an explicit pointer gesture cannot query actions")
                    return nil
                }) { XCTFail("an explicit pointer gesture cannot activate") }
                XCTFail("expected invalid activation")
            } catch is DriverError {}
        }
    }

    func testShowWindowNeedsAnExplicitGlobalRequest() throws {
        let input: [String: Any] = ["kind": "showWindow", "globalInput": true, "parameters": ["window": [:]]]
        XCTAssertEqual(try NativeIntent(input, mode: "write").kind, "showWindow")
        XCTAssertThrowsError(try NativeIntent(input, mode: "read"))
        XCTAssertThrowsError(try NativeIntent(["kind": "showWindow", "parameters": [:]], mode: "write"))
    }

    func testExposureReportsOnlyTheIdentityReturnedAtThisPoint() {
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: 2), .target)
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: 7), .otherWindow(7))
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: nil), .unresolved)
        XCTAssertNotEqual(NativeGlobalClickTarget.Exposure.target.failure, NativeGlobalClickTarget.Exposure.unresolved.failure)
        XCTAssertTrue(NativeGlobalClickTarget.Exposure.otherWindow(7).failure.contains("7"))
    }

    @MainActor
    func testAcceptedActivationThatLeavesOriginalAppInFrontGetsOneBoundedPreparation() async throws {
        // A regular unbundled AppKit window can accept activation and remain behind the user.
        let recovery = ForegroundActivation.Recovery(center: NotificationCenter()) { true }
        defer { recovery.stop() }
        var events = [String]()
        var tick = 3.11
        func poll() -> Bool {
            recovery.prepare(started: 3, deadline: 3.18, now: { tick }, writable: { until in
                events.append("read")
                XCTAssertEqual(until, 3.18, accuracy: 0.001)
                tick += 0.02
                return true
            }, validate: {
                events.append("resolve original point")
            }, request: { timeout in
                events.append("prepare")
                XCTAssertEqual(timeout, 0.03, accuracy: 0.001)
            })
        }
        XCTAssertFalse(poll())
        XCTAssertTrue(events.isEmpty)
        tick = 3.13
        XCTAssertTrue(poll())
        XCTAssertFalse(poll())
        XCTAssertEqual(events, ["read", "resolve original point", "prepare"])
    }

    @MainActor
    func testActivationRecoveryDoesNotReclaimChangedForegroundOrOutliveDeadline() async throws {
        for interrupt in ["unsupported", "timeout", "user", "returned", "already", "cancel", "stale"] {
            let center = NotificationCenter()
            var unchanged = true
            let recovery = ForegroundActivation.Recovery(center: center) { unchanged }
            defer { recovery.stop() }
            var tick = 5.2, reads = 0
            if interrupt == "already" {
                center.post(name: NSWorkspace.didActivateApplicationNotification, object: nil)
            }
            func poll() throws -> Bool {
                try recovery.prepare(started: 5, deadline: 5.9, now: { tick }, writable: { until in
                    reads += 1
                    XCTAssertEqual(until, 5.3, accuracy: 0.001)
                    if interrupt == "user" { unchanged = false }
                    if interrupt == "returned" {
                        center.post(name: NSWorkspace.didActivateApplicationNotification, object: nil)
                    }
                    return interrupt != "unsupported"
                }, validate: {
                    if interrupt == "timeout" { tick = 6 }
                    if interrupt == "cancel" { throw CancellationError() }
                    if interrupt == "stale" { throw DriverError("window closed", code: .staleTarget) }
                }, request: { _ in XCTFail("unexpected second request after \(interrupt)") })
            }
            if ["cancel", "stale"].contains(interrupt) {
                XCTAssertThrowsError(try poll())
            } else {
                XCTAssertFalse(try poll())
            }
            unchanged = true
            XCTAssertFalse(try poll())
            XCTAssertEqual(reads, interrupt == "already" ? 0 : 1)
        }
    }
}
