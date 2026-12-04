// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeChromiumTabGroupHitTests: XCTestCase {
    @MainActor func testStackedFramesCannotAuthorizeClickingAGroupBehindTheHit() throws {
        let receiver = NativeAddressedPointerReceiver(role: kAXTabGroupRole, actions: [kAXShowMenuAction])
        XCTAssertNil(try receiver.retainedElementQualification(
            basis: .rejected, preparation: .geometryReady, exactOriginalHit: false,
            popup: false, mouseButton: "left"))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .rejected, requirement: .addressedWindow, exactOriginalHit: false, hasMember: false))
    }

    @MainActor func testOnlyNativeViewsDragContextHasDocumentedMousePassThrough() throws {
        typealias View = NativeChromiumTabGroupHit.View
        let header = View(role: kAXTabGroupRole, classes: ["TabGroupHeader"], nodeID: 1507)
        let drag = View(role: kAXGroupRole, classes: ["TabStrip::TabDragContextImpl"], nodeID: 844)
        func permits(_ hit: View, nativePath: Bool = true) -> Bool {
            NativeChromiumTabGroupHit.ownsMouseBehavior(header: header, hit: hit, nativePath: nativePath)
        }
        XCTAssertTrue(permits(drag))
        // A mouse-eating AppKit NSView can report AXGroup, zero actions, no
        // focus, no children, and match the frame of the real drag context.
        XCTAssertFalse(permits(.init(role: kAXGroupRole, classes: nil, nodeID: nil)))
        XCTAssertFalse(permits(.init(role: kAXGroupRole, classes: drag.classes, nodeID: nil)))
        XCTAssertFalse(permits(.init(role: kAXGroupRole, classes: ["OtherView"], nodeID: 844)))
        XCTAssertFalse(permits(.init(role: kAXButtonRole, classes: drag.classes, nodeID: 844)))
        XCTAssertFalse(permits(.init(role: kAXGroupRole, classes: drag.classes, nodeID: 1507)))
        XCTAssertFalse(permits(drag, nativePath: false))
        let receiver = NativeAddressedPointerReceiver(role: kAXTabGroupRole, actions: [kAXShowMenuAction])
        XCTAssertEqual(try receiver.retainedElementQualification(
            basis: .nativeTabGroupCenter, preparation: .geometryReady, exactOriginalHit: false,
            popup: false, mouseButton: "left"), .originalElementPoint)
        XCTAssertNil(try receiver.retainedElementQualification(
            basis: .nativeTabGroupCenter, preparation: .geometryReady, exactOriginalHit: false,
            popup: false, mouseButton: "right"))
    }

    @MainActor func testActionlessNativeAppKitGroupStillReceivesMouseDown() throws {
        final class Cover: NSView {
            var downs = 0
            override func mouseDown(with event: NSEvent) { downs += 1 }
            override func isAccessibilitySelectorAllowed(_ selector: Selector) -> Bool {
                if NSStringFromSelector(selector).hasPrefix("accessibilityPerform") { return false }
                return super.isAccessibilitySelectorAllowed(selector)
            }
        }
        let root = NSView(frame: CGRect(x: 0, y: 0, width: 300, height: 200))
        let header = NSView(frame: CGRect(x: 40, y: 60, width: 20, height: 10))
        let cover = Cover(frame: CGRect(x: 0, y: 20, width: 100, height: 100))
        cover.setAccessibilityElement(true)
        cover.setAccessibilityRole(.group)
        root.addSubview(header)
        root.addSubview(cover)
        let center = CGPoint(x: header.frame.midX, y: header.frame.midY)
        let actual = try XCTUnwrap(root.hitTest(center))
        let down = try XCTUnwrap(NSEvent.mouseEvent(with: .leftMouseDown, location: center, modifierFlags: [],
            timestamp: 1, windowNumber: 0, context: nil, eventNumber: 1, clickCount: 1, pressure: 1))
        actual.mouseDown(with: down)
        XCTAssertTrue(actual === cover)
        XCTAssertEqual(cover.downs, 1)
        XCTAssertFalse(cover.acceptsFirstResponder)
        XCTAssertFalse(cover.isAccessibilitySelectorAllowed(#selector(NSAccessibilityProtocol.accessibilityPerformPress)))
        XCTAssertFalse(NativeChromiumTabGroupHit.ownsMouseBehavior(
            header: .init(role: kAXTabGroupRole, classes: ["TabGroupHeader"], nodeID: 1507),
            hit: .init(role: cover.accessibilityRole()?.rawValue, classes: nil, nodeID: nil), nativePath: true))
    }

    @MainActor func testNeighborOverlappingOriginalCenterDefeatsLayoutAndEdgesAreNeverGuessed() {
        let target = CGRect(x: 40, y: 60, width: 20, height: 10)
        let cover = CGRect(x: 0, y: 60, width: 100, height: 10)
        let center = CGPoint(x: 50, y: 65)
        XCTAssertTrue(NativeChromiumTabGroupHit.isOriginalCenter(center, target: target, cover: cover))
        XCTAssertFalse(NativeChromiumTabGroupHit.isOriginalCenter(CGPoint(x: 43, y: 61), target: target, cover: cover))
        XCTAssertFalse(NativeChromiumTabGroupHit.isOriginalCenter(center, target: target, cover: target))
        XCTAssertFalse(NativeChromiumTabGroupHit.excludesPeer(at: center, frame: target.offsetBy(dx: 1, dy: 1)))
        XCTAssertFalse(NativeChromiumTabGroupHit.excludesPeer(at: center, frame: nil))
        XCTAssertTrue(NativeChromiumTabGroupHit.excludesPeer(at: center, frame: target.offsetBy(dx: 25, dy: 0)))
    }

    @MainActor func testOriginalGroupHitRemainsAWindowDirectedElementClick() throws {
        let receiver = NativeAddressedPointerReceiver(role: kAXTabGroupRole, actions: [kAXShowMenuAction])
        XCTAssertEqual(try receiver.retainedElementQualification(
            basis: .exactHit, preparation: .geometryReady, exactOriginalHit: true,
            popup: false, mouseButton: "left"), .originalElementPoint)
        XCTAssertTrue(NativeElementPointerUnit.allowsDispatchBasis(
            .exactHit, requirement: .addressedWindow, exactOriginalHit: true, hasMember: false))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .exactHit, requirement: .addressedWindow, exactOriginalHit: false, hasMember: false))
    }
}
