// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import os
import ScreenCaptureKit
import Security
import XCTest
@testable import ComputerUseDriver

final class NativeIsolatedDesktopTests: XCTestCase {
    private let account: uid_t = 502
    private let session: SecuritySessionId = 101

    private func quartz() -> [String: Any] {
        [kCGSessionUserIDKey: account, kCGSessionLoginDoneKey: true, kCGSessionOnConsoleKey: false]
    }

    @MainActor func testEventEndpointPinsItsTapForPressReleaseAndRevocation() throws {
        let event = try XCTUnwrap(CGEvent(source: nil))
        let valid = OSAllocatedUnfairLock(initialState: true)
        let sent = OSAllocatedUnfairLock(initialState: [CGEventTapLocation]())
        let submit: @Sendable (CGEvent, CGEventTapLocation) -> Void = { _, tap in sent.withLock { $0.append(tap) } }
        let endpoint = NativeDesktopEventEndpoint(.isolated {
            guard valid.withLock({ $0 }) else { throw DriverError("login changed", code: .desktopUnavailable) }
        }, submit: submit)
        XCTAssertFalse(endpoint.isRevoked)
        try endpoint.post(event, device: .mouse)
        let keyboard = NativeKeyboardDelivery.desktop(endpoint)
        try keyboard.post(event)
        valid.withLock { $0 = false }
        XCTAssertThrowsError(try keyboard.post(event))
        XCTAssertFalse(endpoint.canRelease)
        valid.withLock { $0 = true }
        XCTAssertTrue(endpoint.isRevoked)
        XCTAssertFalse(keyboard.canRelease(expectedProcess: nil))
        XCTAssertThrowsError(try endpoint.post(event, device: .mouse))
        XCTAssertEqual(sent.withLock { $0 }, [.cgSessionEventTap, .cgSessionEventTap])
        let shared = NativeDesktopEventEndpoint(.shared, submit: submit)
        XCTAssertFalse(shared.isRevoked)
        try shared.post(event, device: .keyboard)
        XCTAssertTrue(shared.canRelease)
        XCTAssertEqual(sent.withLock { $0.last }, .cghidEventTap)
    }

    func testHeldDragDeadlineUsesOriginalTapAndRejectsARevokedLogin() async throws {
        let active = OSAllocatedUnfairLock(initialState: true)
        let sent = OSAllocatedUnfairLock(initialState: [CGEventTapLocation]())
        let submit: @Sendable (CGEvent, CGEventTapLocation) -> Void = { _, tap in sent.withLock { $0.append(tap) } }
        let isolated = NativeDesktopEventEndpoint(.isolated {
            guard active.withLock({ $0 }) else { throw DriverError("login changed", code: .desktopUnavailable) }
        }, submit: submit)
        let shared = NativeDesktopEventEndpoint(.shared, submit: submit)
        try await Task.detached {
            let up = try XCTUnwrap(CGEvent(source: nil))
            try isolated.submitCurrent(up)
            try shared.submitCurrent(up)
            active.withLock { $0 = false }
            XCTAssertThrowsError(try isolated.submitCurrent(up))
            active.withLock { $0 = true }
            XCTAssertThrowsError(try isolated.submitCurrent(up))
        }.value
        XCTAssertEqual(sent.withLock { $0 }, [.cgSessionEventTap, .cghidEventTap])
    }

    @MainActor func testHeldDragReportsUnconfirmedReleaseForOriginalGesture() async throws {
        let session = NativeDragSession()
        let id = UUID().uuidString
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        var releases = 0
        let post: (CGEvent) throws -> Void = { event in
            if event.type == .leftMouseUp {
                releases += 1
                throw DriverError("login changed", code: .desktopUnavailable)
            }
        }
        try await session.begin(parameters: ["gestureId": id, "x": 20, "y": 30, "timeoutMs": 2000],
                                source: source, takeDesktop: { {} }, check: {}, onDispatch: {},
                                post: post, postRelease: { _ in XCTFail("unexpected deadline") }, onPosted: {})
        for _ in 0..<2 {
            var unknown = false
            do {
                _ = try await session.end(parameters: ["gestureId": id], onDispatch: {},
                                          onPosted: { XCTFail("unposted release was acknowledged") },
                                          onCleanupUnknown: { unknown = true })
                XCTFail("revoked release was accepted")
            } catch let error as DriverError { XCTAssertEqual(error.code, .desktopUnavailable) }
            XCTAssertTrue(unknown)
        }
        XCTAssertEqual(releases, 1)
    }

    @MainActor func testCancelledPressReleasesOnlyOnOriginalSessionWhileItIsValid() async throws {
        let down = try XCTUnwrap(CGEvent(keyboardEventSource: nil, virtualKey: 4, keyDown: true))
        let up = try XCTUnwrap(CGEvent(keyboardEventSource: nil, virtualKey: 4, keyDown: false))
        let packets = OSAllocatedUnfairLock(initialState: [CGEventType]())
        let endpoint = NativeDesktopEventEndpoint(.isolated {}, submit: { event, tap in
            XCTAssertEqual(tap, .cgSessionEventTap)
            let type = event.type
            packets.withLock { $0.append(type) }
        })
        let keyboard = NativeKeyboardDelivery.desktop(endpoint)
        let pair = PairedInput<CGEvent>(post: keyboard.post, canRelease: { keyboard.canRelease(expectedProcess: nil) },
                                        skipped: { XCTFail("release skipped on valid session") }, settle: {})
        do {
            try await pair.run {
                try pair.press(down, release: up)
                throw CancellationError()
            }
        } catch is CancellationError { }
        XCTAssertEqual(packets.withLock { $0 }, [.keyDown, .keyUp])
    }

    @MainActor func testRevocationBeforeFirstPacketAndBeforeReleasePreservesProgress() async throws {
        let event = try XCTUnwrap(CGEvent(keyboardEventSource: nil, virtualKey: 4, keyDown: true))
        for startsValid in [false, true] {
            let active = OSAllocatedUnfairLock(initialState: startsValid)
            let submitted = OSAllocatedUnfairLock(initialState: 0)
            var effects = 0
            let endpoint = NativeDesktopEventEndpoint(.isolated {
                guard active.withLock({ $0 }) else { throw DriverError("login changed", code: .desktopUnavailable) }
            }, submit: { _, _ in submitted.withLock { $0 += 1 } })
            let intent = try NativeIntent(["kind": "key", "globalInput": true, "parameters": ["key": "h"]], mode: "write")
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
                                            release: {}, cancelActive: {})
            defer { _ = operation.finish() }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: { effects += 1 })
            let gesture = NativeGlobalGesture(operation: operation, receipt: receipt, endpoint: endpoint)
            let pair = PairedInput<CGEvent>(
                post: { try gesture.post($0, device: .keyboard) }, canRelease: { gesture.canRelease },
                skipped: receipt.recordCleanupUnknown, settle: {})
            do {
                try await pair.run {
                    try NativeInputAuthorization.$globalInputAllowed.withValue(true) {
                        try NativeInputAuthorization.$globalInputRequested.withValue(true) { try gesture.willDispatch() }
                    }
                    try pair.press(event, release: event)
                    gesture.recordPosted()
                    active.withLock { $0 = false }
                    try pair.release()
                }
                XCTFail("revoked endpoint completed its gesture")
            } catch { receipt.recordFailure(error) }
            XCTAssertEqual(submitted.withLock { $0 }, startsValid ? 1 : 0)
            XCTAssertEqual(effects, submitted.withLock { $0 })
            XCTAssertEqual(operation.inputStarted, startsValid)
            XCTAssertEqual(receipt.dispatch, startsValid ? "partial" : "notDispatched")
            XCTAssertEqual(receipt.cleanup, startsValid ? "unknown" : "complete")
        }
    }

    @MainActor func testRevocationDuringAuditSamplingRecordsSkippedNativeCall() throws {
        let valid = OSAllocatedUnfairLock(initialState: true)
        let endpoint = NativeDesktopEventEndpoint(.isolated {
            guard valid.withLock({ $0 }) else { throw DriverError("login changed", code: .desktopUnavailable) }
        }, submit: { _, _ in XCTFail("revoked event reached Quartz") })
        var samples = 0
        let activity = NativeInputActivity(
            operation: "gesture", step: 1, command: "global_input", intent: "key", target: [:],
            globalInputAllowed: true, snapshot: {
                samples += 1
                if samples == 2 { valid.withLock { $0 = false } }
                return [:]
            }, sampleWindowOrder: { nil }, emit: { _ in })
        let event = try XCTUnwrap(CGEvent(keyboardEventSource: nil, virtualKey: 4, keyDown: true))
        try NativeInputActivity.$current.withValue(activity) {
            XCTAssertThrowsError(try endpoint.post(event, device: .keyboard))
        }
        let effects = activity.finish(dispatch: "notDispatched", cleanup: "complete")["effects"] as? [[String: String]]
        XCTAssertEqual(effects?.count, 1)
        XCTAssertEqual(effects?.first?["transport"], "sessionEvent")
        XCTAssertEqual(effects?.first?["state"], "notInvoked")
    }

    @MainActor func testScreenCaptureConsentOnlyRequestsFromVerifiedAgentDesktop() throws {
        var requests = 0
        let request = { requests += 1; return false }
        XCTAssertThrowsError(try NativeIsolatedDesktop.requestScreenCapture(
            configured: false, verify: { XCTFail("shared desktop checked for B consent") }, request: request))
        XCTAssertThrowsError(try NativeIsolatedDesktop.requestScreenCapture(
            configured: true, verify: { throw CancellationError() }, request: request))
        XCTAssertEqual(requests, 0)
        XCTAssertFalse(try NativeIsolatedDesktop.requestScreenCapture(
            configured: true, verify: {}, request: request))
        XCTAssertEqual(requests, 1)
    }

    @MainActor func testOnlyRequestedPixelsInBoundAgentLoginReachScreenCaptureKitWhenPreflightIsFalse() throws {
        var validations = 0
        func permits(_ requested: Bool, _ isolated: Bool, _ preflight: Bool) throws -> Bool {
            try NativeIsolatedDesktop.mayEnumerateForCapture(
                requested: requested, configured: isolated, preflight: { preflight },
                verify: { validations += 1 })
        }
        XCTAssertFalse(try permits(false, true, false))
        XCTAssertFalse(try permits(true, false, false))
        XCTAssertTrue(try permits(false, false, true))
        XCTAssertEqual(validations, 0)
        XCTAssertTrue(try permits(true, true, false))
        XCTAssertEqual(validations, 1)
        XCTAssertThrowsError(try NativeIsolatedDesktop.mayEnumerateForCapture(
            requested: true, configured: true, preflight: { true }, verify: { throw CancellationError() }))
    }

    @MainActor func testScreenCaptureKitRefusalIsReturnedWithNativeDomainCodeAndStage() async throws {
        let error = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        var calls = 0
        do {
            let _: Int = try await NativeIsolatedDesktop.capture("window enumeration", configured: true, verify: {}) {
                calls += 1
                throw error
            }
            XCTFail("received pixels despite system denial")
        } catch let refused as WindowCaptureRefused {
            XCTAssertTrue(refused.description.contains("window enumeration"))
            XCTAssertTrue(refused.description.contains(error.domain))
            XCTAssertTrue(refused.description.contains(String(error.code)))
        }
        XCTAssertEqual(calls, 1)
    }

    @MainActor func testLosingDesktopBeforeSecondDownOnlyReleasesEventsAlreadyPosted() async throws {
        var submitted: [String] = []
        let pair = PairedInput<String>(post: { event in
            guard event != "secondDown" else { throw CancellationError() }
            submitted.append(event)
        }, canRelease: { true }, settle: {})
        do {
            try await pair.run {
                try pair.press("firstDown", release: "firstUp")
                try pair.press("secondDown", release: "secondUp")
            }
            XCTFail("revoked input was accepted")
        } catch is CancellationError { }
        XCTAssertEqual(submitted, ["firstDown", "firstUp"])
    }

    @MainActor func testLossAtReleaseRecordsCleanupWithoutClaimingSuccess() async throws {
        var skipped = false
        let pair = PairedInput<String>(post: { _ in }, canRelease: { true }, postRelease: { _ in
            throw CancellationError()
        }, skipped: { skipped = true }, settle: {})
        do {
            try await pair.run {
                try pair.press("down", release: "up")
                try pair.release()
            }
            XCTFail("revoked release was reported as successful")
        } catch is DriverError { }
        XCTAssertTrue(skipped)
    }

    func testOnlyOriginalGraphicalLoginCanReceiveAnIsolatedGesture() throws {
        let binding = NativeIsolatedDesktop.Binding(uid: account, securitySession: session)
        func accepts(_ quartz: [String: Any]?, account currentUID: uid_t = 502,
                     security currentSession: SecuritySessionId = 101, graphic: Bool = true) -> Bool {
            binding.matches(quartz: quartz, uid: currentUID, securitySession: currentSession, graphical: graphic)
        }
        XCTAssertTrue(accepts(quartz()))
        XCTAssertFalse(accepts(nil))
        XCTAssertFalse(accepts(quartz(), account: 501))
        XCTAssertFalse(accepts(quartz(), security: 102))
        XCTAssertFalse(accepts(quartz(), graphic: false))
        for (key, value) in [(kCGSessionOnConsoleKey, true), (kCGSessionLoginDoneKey, false),
                             ("CGSSessionScreenIsLocked", true)] {
            var changed = quartz()
            changed[key] = value
            XCTAssertFalse(accepts(changed))
        }
        for key in [kCGSessionLoginDoneKey, kCGSessionOnConsoleKey, kCGSessionUserIDKey] {
            var partial = quartz()
            partial.removeValue(forKey: key)
            XCTAssertFalse(accepts(partial))
        }
        var wrongUser = quartz()
        wrongUser[kCGSessionUserIDKey] = 501
        XCTAssertFalse(accepts(wrongUser))
    }
}
