// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class PickerWindowAuthorizationTests: XCTestCase {
    private final class Filter {
        var selection: PickerWindowSelection
        init(_ selection: PickerWindowSelection) { self.selection = selection }
    }

    @MainActor private final class Fixture {
        let owner = NativeProcessIdentity(pid: 500, parent: 1, seconds: 12, microseconds: 4, executable: "/example/App")
        var observations = [CGWindowID: PickerWindowAuthorizationStore<Filter>.OwnerObservation]()
        var queried = [CGWindowID]()
        lazy var store = PickerWindowAuthorizationStore<Filter>(
            selection: { $0.selection }, observeOwner: { [unowned self] id in
                self.queried.append(id)
                return self.observations[id] ?? .window(self.owner.pid, self.owner)
            })

        func selection(
            window: CGWindowID = 10, pid: pid_t? = 500, extraWindow: CGWindowID? = nil,
            displays: [CGDirectDisplayID] = [], applications: [pid_t] = [], isWindow: Bool = true
        ) -> PickerWindowSelection {
            var windows = [PickerWindowSelection.Window(id: window, ownerPID: pid)]
            if let extraWindow { windows.append(.init(id: extraWindow, ownerPID: pid)) }
            return PickerWindowSelection(
                isWindow: isWindow, windows: windows, displays: displays, applications: applications)
        }
    }

    func testSelectionBindsOnlyTheExactWindowAndKeepsItsOriginalFilter() throws {
        let fixture = Fixture()
        let store = fixture.store
        let invalid: [(PickerWindowSelection, PickerWindowAuthorizationFailure)] = [
            (fixture.selection(extraWindow: 11), .selectionIsNotOneWindow),
            (fixture.selection(displays: [1]), .selectionIsNotOneWindow),
            (fixture.selection(isWindow: false), .selectionIsNotOneWindow),
            (fixture.selection(window: 11), .differentWindow),
            (fixture.selection(pid: nil), .differentOwner),
            (fixture.selection(pid: 501), .differentOwner),
            (fixture.selection(applications: [500, 501]), .differentOwner),
        ]
        for (selection, expected) in invalid {
            XCTAssertThrowsError(try store.authorize(Filter(selection), window: 10, owner: fixture.owner)) { failure in
                XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, expected)
                XCTAssertEqual((failure as? ClassifiedFailure)?.code, .observationIncomplete)
            }
        }
        XCTAssertTrue(fixture.queried.isEmpty)

        for appMetadata in [[], [fixture.owner.pid]] {
            let filter = Filter(fixture.selection(applications: appMetadata))
            let grant = try store.authorize(filter, window: 10, owner: fixture.owner)
            XCTAssertTrue(grant.filter === filter)
            XCTAssertEqual(grant.window, 10)
            XCTAssertEqual(grant.owner, fixture.owner)
            XCTAssertNoThrow(try store.requireCurrent(grant))
        }
        XCTAssertEqual(fixture.queried, [10, 10, 10, 10])
    }

    func testRevalidationDistinguishesAnUnavailableQueryFromAClosedOrReplacedWindow() throws {
        let fixture = Fixture()
        let store = fixture.store
        let grant = try store.authorize(Filter(fixture.selection()), window: 10, owner: fixture.owner)
        let other = try store.authorize(Filter(fixture.selection(window: 11)), window: 11, owner: fixture.owner)
        for uncertain in [PickerWindowAuthorizationStore<Filter>.OwnerObservation.unavailable,
                          .window(fixture.owner.pid, nil)] {
            fixture.observations[10] = uncertain
            XCTAssertThrowsError(try store.requireCurrent(grant)) { failure in
                XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .windowUnconfirmed)
            }
            XCTAssertTrue(store.isCurrent(grant))
            fixture.observations.removeValue(forKey: 10)
            XCTAssertNoThrow(try store.requireCurrent(grant))
        }

        let newProcess = NativeProcessIdentity(
            pid: fixture.owner.pid, parent: 1, seconds: fixture.owner.seconds + 1,
            microseconds: fixture.owner.microseconds, executable: fixture.owner.executable)
        XCTAssertThrowsError(try store.authorize(Filter(fixture.selection()), window: 10, owner: newProcess)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .differentOwner)
        }
        // An unrelated request supplies no independent evidence that the grant ended.
        XCTAssertNoThrow(try store.requireCurrent(grant))
        fixture.observations[10] = .window(fixture.owner.pid, newProcess)
        XCTAssertThrowsError(try store.requireCurrent(grant)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .differentOwner)
        }
        XCTAssertFalse(store.isCurrent(grant))
        fixture.observations.removeValue(forKey: 10)
        XCTAssertThrowsError(try store.requireCurrent(grant)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .authorizationEnded)
        }

        fixture.observations[11] = .absent
        let proposed = Filter(fixture.selection(window: 11))
        XCTAssertThrowsError(try store.authorize(proposed, window: 11, owner: fixture.owner)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .windowUnconfirmed)
        }
        fixture.observations.removeValue(forKey: 11)
        XCTAssertThrowsError(try store.requireCurrent(other)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .authorizationEnded)
        }
    }

    func testRevokingAnOldGrantDoesNotAffectItsReplacementOrAnotherSession() throws {
        let fixture = Fixture(), separateSession = Fixture()
        let store = fixture.store
        let filter = Filter(fixture.selection())
        let old = try store.authorize(filter, window: 10, owner: fixture.owner)
        let replacement = try store.authorize(filter, window: 10, owner: fixture.owner)
        let other = try store.authorize(Filter(fixture.selection(window: 11)), window: 11, owner: fixture.owner)

        store.revoke(old)
        XCTAssertFalse(store.isCurrent(old))
        XCTAssertTrue(store.isCurrent(replacement))
        XCTAssertThrowsError(try store.requireCurrent(old)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .authorizationEnded)
        }
        XCTAssertThrowsError(try separateSession.store.requireCurrent(replacement)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .authorizationEnded)
        }
        XCTAssertNoThrow(try store.requireCurrent(replacement))
        XCTAssertNoThrow(try store.requireCurrent(other))

        // If the filter's selection changes, the old authorization does not follow it.
        filter.selection = fixture.selection(extraWindow: 11)
        XCTAssertThrowsError(try store.requireCurrent(replacement)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .selectionIsNotOneWindow)
        }
        filter.selection = fixture.selection()
        XCTAssertThrowsError(try store.requireCurrent(replacement)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .authorizationEnded)
        }
        XCTAssertNoThrow(try store.requireCurrent(other))

        store.revokeAll()
        XCTAssertThrowsError(try store.requireCurrent(other)) { failure in
            XCTAssertEqual(failure as? PickerWindowAuthorizationFailure, .authorizationEnded)
        }
    }
}
