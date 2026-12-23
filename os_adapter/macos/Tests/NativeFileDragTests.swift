// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeFileDragTests: XCTestCase {
    func testHeldFileDragReturnsOnlyAfterItsOwnSystemImageSettles() async throws {
        enum Mode: CaseIterable { case released, old, small, unavailable, ambiguous, userSwitch, expired }
        let ids = [101, 202, 303].map {
            NativeProcessIdentity(pid: pid_t($0), parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        }
        let user = ids[0], target = ids[1], other = ids[2]
        for mode in Mode.allCases {
            var front = user.pid
            let owner = NativeForegroundResponsibility(snapshot: { .init(foregroundPID: front, activity: [0]) },
                process: { pid in ids.first { $0.pid == pid } }, window: { _ in nil }, watchActivation: false)
            defer { owner.stop() }
            try await NativeForegroundResponsibility.$current.withValue(owner) {
                let scope = NativeForegroundRestorationScope(target: target, onPreparation: { _ in XCTFail() },
                    onCleanupUnknown: { XCTFail() }, afterInput: true, inputState: { .completed },
                    presentation: { .absent }, visibleWindows: { _, _ in [71] })
                scope.willActivate()
                front = target.pid
                scope.willDispatchInput()
                var waits = 0, returns = 0
                try await NativeFileDrag.afterRelease(scope: scope, images: {
                    switch mode {
                    case .old: return .init(visible: [71], spanningDisplays: [71])
                    case .small: return .init(visible: [72], spanningDisplays: [])
                    case .unavailable: return nil
                    case .ambiguous: return .init(visible: [72, 73], spanningDisplays: [72, 73])
                    default:
                        if waits >= 2 { return .init(visible: [73], spanningDisplays: [73]) }
                        return .init(visible: [72], spanningDisplays: [72])
                    }
                }, wait: {
                    waits += 1
                    if mode == .expired { throw CancellationError() }
                    if mode == .userSwitch { front = other.pid }
                    return true
                }, finish: {
                    // Returning while the drag image is animating lets the file
                    // application reclaim key status after a successful return.
                    if front == target.pid { returns += 1; front = user.pid }
                    if mode == .released && waits < 2 { front = target.pid }
                })
                XCTAssertEqual(front, mode == .userSwitch ? other.pid : user.pid)
                XCTAssertEqual(returns, mode == .userSwitch ? 0 : 1)
                XCTAssertEqual(waits, mode == .released ? 2 : [.userSwitch, .expired].contains(mode) ? 1 : 0)
            }
        }
    }

    func testAcceptedReturnStillBehindCanRecoverOnceButMustYieldToAUserSwitch() async throws {
        enum Mode: CaseIterable { case returned, behind, takeover, denied }
        for mode in Mode.allCases {
            var now = 0.0, user = false, front = mode == .returned
            var attempts = 0
            let recovery = ForegroundActivation.Recovery(center: NotificationCenter()) { !user && !front }
            defer { recovery.stop() }
            do {
                try await NativeForegroundRestorationScope.awaitOriginal(
                    foreground: { front }, active: { front }, check: {
                        if user { throw CancellationError() }
                    }, recover: {
                        _ = recovery.prepare(started: 0, deadline: 0.6, now: { now }, writable: { _ in mode != .denied },
                            validate: {}, request: { _ in
                                XCTAssertFalse(user)
                                attempts += 1
                                front = true
                            })
                    }, wait: {
                        now += 0.025
                        if mode == .takeover { user = true }
                    })
                XCTAssertTrue(mode == .returned || mode == .behind)
            } catch is CancellationError {
                XCTAssertEqual(mode, .takeover)
            } catch let error as DriverError {
                XCTAssertEqual(mode, .denied)
                XCTAssertEqual(error.code, .executionUnknown)
            }
            XCTAssertEqual(attempts, mode == .behind ? 1 : 0)
        }
    }

    func testLocalBackingImageIsNotAnIconRepresentingAFile() {
        let asset = URL(fileURLWithPath: "/tmp/canvas.svg")
        for name: String? in [nil, ""] {
            XCTAssertNil(NativeFileDrag.file(role: kAXImageRole, url: asset, filename: name))
        }
        var reads = 0
        func sample() -> String { reads += 1; return "canvas.svg" }
        XCTAssertNil(NativeFileDrag.file(role: kAXImageRole, url: URL(string: "https://example.com"), filename: sample()))
        XCTAssertEqual(reads, 0)
        XCTAssertEqual(NativeFileDrag.file(role: kAXImageRole, url: asset, filename: sample()), asset)
        XCTAssertEqual(reads, 1)
    }

    func testFileEvidenceBelongsOnlyToNativeFileImages() {
        let file = URL(fileURLWithPath: "/tmp/sample.txt")
        var reads = 0
        func sample() -> URL { reads += 1; return file }
        for role: String? in [nil, kAXButtonRole, kAXWindowRole, kAXStaticTextRole, "AXWebArea"] {
            XCTAssertNil(NativeFileDrag.file(role: role, url: sample(), filename: "entry"))
        }
        XCTAssertEqual(reads, 0)
        XCTAssertNil(NativeFileDrag.file(
            role: kAXImageRole, url: URL(string: "https://example.com/icon"), filename: "entry"))
        XCTAssertNil(NativeFileDrag.file(role: kAXImageRole, url: nil, filename: "entry"))
        XCTAssertEqual(NativeFileDrag.file(role: kAXImageRole, url: sample(), filename: "sample.txt"), file)
        XCTAssertEqual(reads, 1)
    }

    func testAcceptedActivationCanLeaveTheDropCoveredUntilOneScopedRecovery() async throws {
        enum Mode: CaseIterable { case delayed, alreadyExposed, takeover, returned, expired, cancelled }
        let start = CGPoint(x: 54, y: 48), end = CGPoint(x: 123, y: 140)
        for mode in Mode.allCases {
            var tick = 4.0, visible = false, foreground = false, raised = 0, attempts = 0
            let center = NotificationCenter()
            let recovery = ForegroundActivation.Recovery(center: center) { !foreground }
            defer { recovery.stop() }
            do {
                try await NativeFileDrag.expose(
                    window: 42, start: start, end: end, hit: { _ in .init(windowServer: .window(visible ? 42 : 83), accessibility: nil) },
                    prepare: {
                        // AppKit accepted the first activation. Only the actual
                        // foreground and hit windows show whether it took effect.
                        if mode == .alreadyExposed { visible = true }
                        try await NativeFileDrag.awaitExposure(
                            pending: { !visible && tick < 4.5 }, foreground: { foreground },
                            raise: { raised += 1; visible = true },
                            recover: {
                                _ = try recovery.prepare(
                                    started: 4, deadline: mode == .expired ? 4.1 : 4.5, now: { tick },
                                    writable: { _ in true },
                                    validate: { if mode == .cancelled { throw CancellationError() } },
                                    request: { _ in attempts += 1; foreground = true })
                            }, wait: {
                                tick += 0.05
                                if mode == .takeover { recovery.stop() }
                                if mode == .returned {
                                    center.post(name: NSWorkspace.didActivateApplicationNotification, object: nil)
                                }
                            })
                    })
                XCTAssertTrue(mode == .delayed || mode == .alreadyExposed)
            } catch is CancellationError {
                XCTAssertEqual(mode, .cancelled)
            } catch let error as DriverError {
                XCTAssertTrue([.takeover, .returned, .expired].contains(mode))
                XCTAssertEqual(error.code, .inputUnavailable)
            }
            XCTAssertEqual(attempts, mode == .delayed ? 1 : 0)
            XCTAssertEqual(raised, mode == .delayed ? 1 : 0)
        }
    }

    func testMissingFileAttributesKeepTheOriginalSourceButAnotherFileDoesNot() throws {
        let original = URL(fileURLWithPath: "/tmp/one")
        try NativeFileDrag.checkSource(original: original, current: nil)
        try NativeFileDrag.checkSource(original: original, current: original)
        XCTAssertThrowsError(try NativeFileDrag.checkSource(original: original, current: URL(fileURLWithPath: "/tmp/two"))) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
    }

    func testIndependentDropEvidenceDistinguishesMissingAndConflictingHits() {
        let window: CGWindowID = 91
        XCTAssertFalse(NativeFileDrag.obstructed(.resolve(.failed(1)) { .noElement }, window: window))
        XCTAssertFalse(NativeFileDrag.obstructed(.resolve(.unavailable) { .window(window) }, window: window))
        XCTAssertTrue(NativeFileDrag.obstructed(.resolve(.failed(1)) { .window(83) }, window: window))
        XCTAssertTrue(NativeFileDrag.obstructed(.resolve(.noWindow) { .window(window) }, window: window))
    }

    func testOnlyTheCoveredFileWindowNeedsExposureAndTheReceiverIsCheckedAgain() async throws {
        enum Mode: CaseIterable { case ready, source, destination, held, stillCovered, unavailable, userTakeover }
        let source = CGPoint(x: 504, y: 221), destination = CGPoint(x: 284, y: 220)
        for mode in Mode.allCases {
            var prepares = 0
            do {
                try await NativeFileDrag.expose(
                    window: 91, start: source, end: mode == .held ? nil : destination, hit: { point in
                        if mode == .held { XCTAssertEqual(point, source) }
                        if mode == .unavailable && point == destination {
                            return .resolve(.unavailable) { .failed(-25204) }
                        }
                        let covered = mode == .stillCovered || (prepares == 0 && mode != .ready && mode != .unavailable
                            && (mode == .destination ? point == destination : point == source))
                        return .init(windowServer: .window(covered ? 83 : 91), accessibility: nil)
                    }, prepare: {
                        prepares += 1
                        if mode == .userTakeover { throw CancellationError() }
                    })
                XCTAssertTrue([.ready, .source, .destination, .held, .unavailable].contains(mode))
            } catch is CancellationError {
                XCTAssertEqual(mode, .userTakeover)
            } catch let error as DriverError {
                XCTAssertEqual(mode, .stillCovered)
                XCTAssertEqual(error.code, .inputUnavailable)
            }
            XCTAssertEqual(prepares, [.ready, .unavailable].contains(mode) ? 0 : 1)
        }
    }
}
