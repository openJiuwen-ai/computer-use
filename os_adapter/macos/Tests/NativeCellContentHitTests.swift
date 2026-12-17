// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeCellContentHitTests: XCTestCase {
    func testRefinedCellMemberRequiresAddressedContentDelivery() {
        var offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
            admission: .ready, reason: nil, preparationOptions: [])
        offer.requiresPassiveCellMember = true
        XCTAssertTrue(offer.permitsElementPointer(hasActuator: true))
        XCTAssertFalse(offer.permitsElementPointer(hasActuator: false))
        offer.pointerRequirement = .addressedWindow
        XCTAssertFalse(offer.permitsElementPointer(hasActuator: true))
    }

    func testOuterCellKeepsItsPassiveContentsAndExcludesIndependentTargets() {
        let frame = CGRect(x: 16, y: 50, width: 240, height: 56)
        func accepts(_ wrapper: String, hit: Int, active: Int? = nil, outside: Int? = nil,
                     inset: Bool = false, wrapperParent: Int = 2,
                     click: NativeOwnedElementHit.Click = .plain) -> Bool {
            let roles = ["AXOutline", "AXRow", "AXCell", wrapper, "AXStaticText"]
            let parents: [Int?] = [nil, 0, 1, wrapperParent, 3]
            func hitFrame(_ node: Int) -> CGRect? {
                node == 3 && inset ? frame.insetBy(dx: 8, dy: 8) : frame
            }
            return NativeOwnedElementHit.matches(2, hit: hit, frame: frame, click: click, same: { $0 == $1 },
                role: { roles[$0] }, parent: { parents[$0] }, inWindow: { $0 != outside },
                passive: { node, _ in node != active }, hitFrame: hitFrame)
        }
        for wrapper in ["AXCell", "AXUnknown"] {
            XCTAssertTrue(accepts(wrapper, hit: 3))
            XCTAssertTrue(accepts(wrapper, hit: 4))
        }
        XCTAssertTrue(accepts("AXCell", hit: 4, click: .other))
        XCTAssertFalse(accepts("AXCell", hit: 4, active: 3, click: .other))
        XCTAssertFalse(accepts("AXCell", hit: 4, click: .none))
        XCTAssertFalse(accepts("AXButton", hit: 4))
        XCTAssertFalse(accepts("AXCell", hit: 4, active: 3))
        XCTAssertFalse(accepts("AXCell", hit: 4, outside: 3))
        XCTAssertFalse(accepts("AXCell", hit: 4, inset: true))
        XCTAssertFalse(accepts("AXCell", hit: 4, wrapperParent: 1))
        XCTAssertFalse(accepts("AXUnknown", hit: 4, wrapperParent: 4))
    }
}
