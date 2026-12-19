// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWebKitDragActivityTests: XCTestCase {
    private let host = WindowGeometry.WindowMapping(
        id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 600, height: 400), title: nil, width: 600, height: 400)
    private let leaf = AXUIElementCreateApplication(901)
    private let area = AXUIElementCreateApplication(902)

    private func resolve(_ actual: pid_t?) throws -> NativePointerRecipient {
        var query = NativePointerRecipient.Queries()
        query.hit = { [leaf] _, _ in leaf }
        query.actualPID = { _ in actual }
        query.windowID = { [host] _ in host.id }
        query.webArea = { [area] _, _, _ in area }
        return try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: nil, at: .init(x: 25, y: 80), using: query)
    }

    func testForwardedDragKeepsItsOriginalWebAreaForOptionalActivity() throws {
        let recipient = try resolve(202)
        XCTAssertFalse(recipient.isRemote)
        XCTAssertEqual(recipient.eventWindow.id, host.id)
        let proof = try XCTUnwrap(recipient.forwardedWebArea)
        XCTAssertTrue(CFEqual(proof.element, area))
        XCTAssertEqual(proof.pid, 202)
    }

    func testLocalAndUnknownReceiversKeepTheAddressedWindowWithoutWebPreparation() throws {
        for actual: pid_t? in [nil, host.pid] {
            let recipient = try resolve(actual)
            XCTAssertNil(recipient.forwardedWebArea)
            XCTAssertFalse(recipient.isRemote)
            XCTAssertEqual(recipient.eventWindow.id, host.id)
        }
    }

    private let content = NativeProcessIdentity(pid: 202, parent: 101, seconds: 1, microseconds: 2, executable: "/test")

    private final class Activity: NativeApplicationContextInput {
        var active: Bool? = false
        var available = true
        var requests = [NativeApplicationContextUnit.Requirement]()
        var posts = 0

        func prepare(
            requirement: NativeApplicationContextUnit.Requirement, check: @escaping @MainActor () throws -> Void,
            onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
            onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void
        ) async throws -> NativeApplicationContextUnit.Outcome {
            requests.append(requirement)
            return try await NativeApplicationContextUnit.prepare(
                pid: 101, requirement: requirement,
                sample: { .init(foregroundPID: 303, reportedActive: self.active) },
                alreadyPosted: { _ in self.posts > 0 }, make: { _ in self.available ? CGEvent(source: nil) : nil },
                post: { _, _ in self.posts += 1; self.active = true },
                check: check, onPreparation: onPreparation, onNativePreparation: onNativePreparation,
                wait: { _ in XCTFail("the observer already reported activity") })
        }
    }

    func testVerifiedInactiveForwarderPreparesTheProcessOnceBeforeThePress() async throws {
        let recipient = try resolve(202), activity = Activity()
        var recorded = [String](), effects = [NativePreparationEffect]()
        for expected in [true, false] {
            let posted = try await recipient.prepareWebContentDrag(
                host: host, activity: activity, check: {}, onPreparation: { recorded.append($0) },
                onCleanupUnknown: { XCTFail() }, onNativePreparation: { effects.append($0) },
                foreground: { 303 }, identify: { hit, presenter in
                    XCTAssertTrue(CFEqual(hit, area))
                    XCTAssertEqual(presenter, host.pid)
                    return content
                }, stillCurrent: { [area, content] hit, identity in CFEqual(hit, area) && identity == content })
            XCTAssertEqual(posted, expected)
        }
        XCTAssertEqual(activity.requests, [.activeWhenKnownInactive, .activeWhenKnownInactive])
        XCTAssertEqual(activity.posts, 1)
        XCTAssertEqual(recorded.count, 1)
        XCTAssertEqual(effects.map(\.phase), [.willSend, .returned])
        XCTAssertTrue(effects.allSatisfy { $0.window == nil })
    }

    func testMissingOrChangedActivityProofPreservesTheOrdinaryWindowRoute() async throws {
        enum Gap: CaseIterable { case local, unknown, foreground, missingFront, sibling, unverified, otherPID,
                                     changed, missingActivity, unavailable }
        for gap in Gap.allCases {
            let recipient = try resolve(gap == .local ? host.pid : gap == .unknown ? nil : 202)
            let activity = Activity()
            if gap == .missingActivity { activity.active = nil }
            if gap == .unavailable { activity.available = false }
            let original = WindowGeometry.WindowMapping(
                id: gap == .sibling ? 13 : host.id, pid: host.pid, frame: host.frame,
                title: nil, width: host.width, height: host.height)
            let posted = try await recipient.prepareWebContentDrag(
                host: original, activity: activity, check: {}, onPreparation: { _ in XCTFail() },
                onCleanupUnknown: { XCTFail() }, onNativePreparation: { _ in XCTFail() },
                foreground: { [host] in gap == .foreground ? host.pid : gap == .missingFront ? nil : 303 },
                identify: { _, _ in
                    if gap == .unverified { return nil }
                    if gap == .otherPID {
                        return .init(pid: 204, parent: 101, seconds: 1, microseconds: 2, executable: "/test")
                    }
                    return content
                }, stillCurrent: { _, _ in gap != .changed })
            XCTAssertFalse(posted, "\(gap)")
            XCTAssertEqual(activity.posts, 0, "\(gap)")
            XCTAssertFalse(recipient.isRemote)
            XCTAssertEqual(recipient.eventWindow.id, host.id)
        }
    }

    func testCancellationAfterPreparationRetainsTheEffectWithoutAnotherAttempt() async throws {
        let recipient = try resolve(202), activity = Activity()
        var preparations = 0
        do {
            try await recipient.prepareWebContentDrag(
                host: host, activity: activity, check: { if activity.posts == 1 { throw CancellationError() } },
                onPreparation: { _ in preparations += 1 }, onCleanupUnknown: { XCTFail() }, onNativePreparation: { _ in },
                foreground: { 303 }, identify: { _, _ in content }, stillCurrent: { _, _ in true })
            XCTFail("cancelled preparation must not continue to the requested press")
        } catch is CancellationError {}
        XCTAssertEqual(preparations, 1)
        XCTAssertEqual(activity.posts, 1)
    }
}
