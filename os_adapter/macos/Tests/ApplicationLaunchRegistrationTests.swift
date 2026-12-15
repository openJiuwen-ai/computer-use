// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class ApplicationLaunchRegistrationTests: XCTestCase {
    func testApplicationLifecycleNeverRequestsActivationOrAReplacementInstance() {
        let configuration = NativeLaunchUnit.backgroundConfiguration()
        XCTAssertFalse(configuration.activates)
        XCTAssertFalse(configuration.createsNewApplicationInstance)
        XCTAssertFalse(configuration.allowsRunningApplicationSubstitution)
        XCTAssertTrue(NativeMethods.values.contains("reopenApplication"))
        XCTAssertFalse(NativeMethods.values.contains("prepareObservation"))
    }

    func testReopenRequiresAnApplicationWriteLeaseAndCannotReuseItAfterDispatch() async throws {
        let target = ["session": "test-session", "application": "instance:test:1"]
        let state = NativeDesktopState()
        let execution = NativeExecution(state: state, session: "test-session", cancelActive: {}, cancelForSharingStop: {})
        let cases = [("read", false, false), ("launch", true, false), ("reopen", true, true)]
        for (kind, writable, alreadyDispatched) in cases {
            let intent = try NativeIntent(["kind": kind, "parameters": [:]], mode: writable ? "write" : "read")
            let op = NativeOperation(timeoutMs: 1000, writable: writable, intent: intent, target: target,
                                     release: {}, cancelActive: {})
            if alreadyDispatched { op.recordInputDispatch() }
            do {
                _ = try await NativeApplicationReopen.run(["operation": op.token], operation: { _ in op },
                                                          launch: execution.launchAccess)
                XCTFail("A different lease or a repeated reopen performed a lifecycle operation")
            } catch let error as DriverError {
                XCTAssertEqual(error.code, alreadyDispatched ? .executionUnknown : .invalidRequest)
                XCTAssertFalse(state.effectPossible)
            }
        }
    }

    private func registeredApp() throws -> NSRunningApplication {
        try XCTUnwrap(([NSRunningApplication.current] + NSWorkspace.shared.runningApplications).first {
            !$0.isTerminated && NativeProcessIdentity.read($0.processIdentifier) != nil
        })
    }

    func testRegisteredLaunchWithoutAppKitNotificationStillReturnsOriginalInstance() async throws {
        let app = try registeredApp()
        let target = BackgroundTarget(app, registrations: ApplicationRegistrationHistory(), applicationForPID: { _ in app })
        try await ApplicationDiscovery.waitForLaunchObservation(
            target, presentationReady: { false }, applicationForPID: { _ in app }, attempts: 1,
            pause: { XCTFail("no more startup polls were requested") })
    }

    func testNewlyRegisteredInstanceCanPublishItsWindowWhileTheObservationIsWaiting() async throws {
        let app = try registeredApp()
        let target = BackgroundTarget(app, registrations: ApplicationRegistrationHistory(), applicationForPID: { _ in app })
        var pauses = 0
        try await ApplicationDiscovery.waitForLaunchObservation(
            target, presentationReady: { pauses == 1 }, applicationForPID: { _ in app }, attempts: 4,
            pause: { pauses += 1 })
        XCTAssertEqual(pauses, 1)
    }

    func testLaunchWaitsForInstallationEvidenceAndRejectsAPositiveMismatch() async throws {
        let app = try registeredApp()
        let target = BackgroundTarget(app, registrations: ApplicationRegistrationHistory(), applicationForPID: { _ in app })
        let installation = try XCTUnwrap(NSWorkspace.shared.runningApplications.lazy.compactMap { item in
            item.bundleURL.flatMap { try? NativeInstallation(path: $0.path) }
        }.first)
        var pauses = 0
        try await ApplicationDiscovery.waitForLaunchObservation(
            target, presentationReady: { true }, installationReady: {
                try installation.confirmsLaunch(bundle: nil, executable: pauses == 0 ? nil : installation.executable)
            }, applicationForPID: { _ in app }, attempts: 2, pause: { pauses += 1 })
        XCTAssertEqual(pauses, 1)
        XCTAssertThrowsError(try installation.confirmsLaunch(
            bundle: URL(fileURLWithPath: "/other.app"), executable: installation.executable)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
        do {
            try await ApplicationDiscovery.waitForLaunchObservation(
                target, presentationReady: { true }, installationReady: { false },
                applicationForPID: { _ in app }, attempts: 1)
            XCTFail("An unidentified process cannot be returned as the requested installation")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .observationIncomplete)
        }
    }

    func testConflictingRegistrationDuringWindowWaitCannotCompleteTheOriginalLaunch() async throws {
        let app = try registeredApp()
        let replacement = try XCTUnwrap(NSWorkspace.shared.runningApplications.first {
            !$0.isTerminated && $0.processIdentifier > 0 && !$0.isEqual(app)
        })
        var registered = app
        let target = BackgroundTarget(app, registrations: ApplicationRegistrationHistory(), applicationForPID: { _ in app })
        do {
            try await ApplicationDiscovery.waitForLaunchObservation(
                target, presentationReady: { false }, applicationForPID: { _ in registered }, attempts: 2,
                pause: { registered = replacement })
            XCTFail("replaced registration was accepted")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .staleTarget)
        }
    }

    func testStartupCannotSucceedWithoutRegistrationEvenWhenProcessIsAlive() async throws {
        let target = BackgroundTarget(
            try registeredApp(), registrations: ApplicationRegistrationHistory(), applicationForPID: { _ in nil })
        do {
            try await ApplicationDiscovery.waitForLaunchObservation(
                target, presentationReady: {
                    XCTFail("queried the presentation of an unregistered process")
                    return true
                }, applicationForPID: { _ in nil }, attempts: 1,
                pause: { XCTFail("no more startup polls were requested") })
            XCTFail("unregistered process was accepted")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .executionFailed)
        }
    }
}
