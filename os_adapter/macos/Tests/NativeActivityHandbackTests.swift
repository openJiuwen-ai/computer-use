// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeActivityHandbackTests: XCTestCase {
    private typealias Handback = NativeActivityHandback
    private let user = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/user")
    private let target = NativeProcessIdentity(pid: 202, parent: 1, seconds: 1, microseconds: 0, executable: "/target")
    private let counters: [UInt32] = [1, 0, 2, 3, 0, 1]

    func testOneMatchingResignationAndNoLaterSwitch() throws {
        let request = Handback(borrower: target, activity: counters)
        let resignation = try XCTUnwrap(NSEvent.otherEvent(with: .appKitDefined, location: .zero, modifierFlags: [],
            timestamp: 0, windowNumber: 0, context: nil, subtype: NSEvent.EventSubtype.applicationDeactivated.rawValue,
            data1: 0, data2: 0))
        let activation = NSEvent.otherEvent(with: .appKitDefined, location: .zero, modifierFlags: [],
            timestamp: 0, windowNumber: 0, context: nil, subtype: NSEvent.EventSubtype.applicationActivated.rawValue,
            data1: 0, data2: 0)
        for mode in ["owned", "slow", "before", "refused", "expired", "queued", "future",
                     "wrongPID", "posted", "unknown", "activated", "takeover"] {
            let handback = Handback.Return(request, original: user)
            handback.start = 100
            if mode != "refused" {
                handback.accepted(at: mode == "slow" ? 80_000_100 : 110, remaining: mode == "expired" ? 0 : 2)
            }
            let consumed = handback.preserve(
                notification: mode == "unknown" ? nil : mode == "activated" ? activation : resignation,
                target: mode == "wrongPID" ? 303 : 202, source: mode == "posted" ? 404 : 0,
                timestamp: mode == "before" ? 99 : mode == "future" ? 121 : 110,
                received: mode == "queued" ? 300_000_100 : mode == "slow" ? 90_000_100 : 120,
                stillOwned: { mode != "takeover" })
            XCTAssertEqual(consumed, ["owned", "slow", "queued"].contains(mode), mode)
            XCTAssertFalse(handback.preserve(notification: resignation, target: 202, source: 0, timestamp: 121,
                                              received: 122) { true }, mode)
        }
    }

    func testQueuedResignationBelongsToItsCreationTimeButCannotOutliveTheRequest() throws {
        let request = Handback(borrower: target, activity: counters)
        let resignation = try XCTUnwrap(NSEvent.otherEvent(with: .appKitDefined, location: .zero, modifierFlags: [],
            timestamp: 0, windowNumber: 0, context: nil, subtype: NSEvent.EventSubtype.applicationDeactivated.rawValue,
            data1: 0, data2: 0))
        let accepted: UInt64 = 1_000_000_000
        for (age, remaining, expected): (UInt64, TimeInterval, Bool) in [
            (10, 1, true), (150, 1, false), (215, 1, false), (10, 0.2, false)
        ] {
            let handback = Handback.Return(request, original: user)
            handback.start = accepted - 5_000_000
            handback.accepted(at: accepted, remaining: remaining)
            // The helper missed a turn while the system event was queued.
            // A new event after the 150 ms interval still goes to the app.
            let kept = handback.preserve(notification: resignation, target: 202, source: 0,
                timestamp: accepted + age * 1_000_000, received: accepted + 230_000_000, stillOwned: { true })
            XCTAssertEqual(kept, expected)
            XCTAssertFalse(handback.preserve(notification: resignation, target: 202, source: 0,
                timestamp: accepted + 12_000_000, received: accepted + 231_000_000, stillOwned: { true }))
        }
    }

    func testOnlyOriginalDesktopAndBothProcessIncarnationsMatch() {
        let handback = Handback.Return(.init(borrower: target, activity: counters), original: user)
        for front: pid_t? in [nil, user.pid, target.pid, 303] {
            for changed: pid_t? in [nil, user.pid, target.pid] {
                for activity in [counters, [], [1, 0, 2, 4, 0, 1]] {
                    let owned = handback.owns(user.pid, desktop: .init(foregroundPID: front, activity: activity)) {
                        if $0 == changed { return .init(pid: $0, parent: 1, seconds: 2, microseconds: 0, executable: "/new") }
                        return $0 == self.user.pid ? self.user : self.target
                    }
                    XCTAssertEqual(owned, front == user.pid && changed == nil && activity == counters)
                }
            }
        }
    }

    func testHelperNeverReturnsOverAUserSwitchWhileStarting() throws {
        let activity = Handback(borrower: target, activity: counters)
        let request = ForegroundActivation.Request(identity: user, deadline: .greatestFiniteMagnitude, handback: activity)
        let decoded = try ForegroundActivation.Request.decode(String(decoding: JSONEncoder().encode(request), as: UTF8.self))
        XCTAssertEqual(decoded.handback?.borrower, target)
        for mode in ["thirdApp", "alreadyReturned", "changedDuringSetup", "replaced", "hid", "unknown", "unavailable"] {
            var count = 0, samples = 0
            let result = ForegroundActivation.perform(decoded, identity: { pid in
                    if pid == self.user.pid { return self.user }
                    if mode == "replaced", samples > 1 {
                        return NativeProcessIdentity(pid: pid, parent: 1, seconds: 2, microseconds: 0, executable: "/other")
                    }
                    return nil
                },
                applicationInitialized: { false }, desktop: {
                    samples += 1
                    switch mode {
                    case "thirdApp": return .init(foregroundPID: 303, activity: self.counters)
                    case "alreadyReturned": return .init(foregroundPID: self.user.pid, activity: self.counters)
                    case "changedDuringSetup" where samples > 1: return .init(foregroundPID: 303, activity: self.counters)
                    case "hid": return .init(foregroundPID: self.target.pid, activity: [1, 0, 2, 4, 0, 1])
                    case "unknown": return .init(foregroundPID: nil, activity: [])
                    default: return .init(foregroundPID: self.target.pid, activity: self.counters)
                    }
                }, resolve: { _ in { count += 1; return true } })
            let invoked = mode == "unknown" || mode == "unavailable"
            XCTAssertEqual(result.invoked, invoked, mode)
            XCTAssertEqual(count, invoked ? 1 : 0, mode)
            if invoked { XCTAssertEqual(result.handback, .unavailable, mode) }
        }
    }
}
