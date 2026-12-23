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
    }

    func testForegroundObservationIsAnExplicitMethodIndependentOfLaunch() {
        XCTAssertTrue(NativeMethods.values.contains("prepareObservation"))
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

    func testSharedExecutableDoesNotIdentifyAnotherInstallation() throws {
        let manager = FileManager.default
        let root = manager.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try manager.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? manager.removeItem(at: root) }
        let shared = root.appendingPathComponent("Shared")
        try manager.copyItem(at: URL(fileURLWithPath: "/usr/bin/true"), to: shared)
        func fixture(_ name: String) throws -> (NativeInstallation, URL) {
            let url = root.appendingPathComponent("\(name).app")
            let executable = url.appendingPathComponent("Contents/MacOS/Shared")
            try manager.createDirectory(at: executable.deletingLastPathComponent(), withIntermediateDirectories: true)
            let info = ["CFBundleExecutable": "Shared", "CFBundlePackageType": "APPL", "CFBundleName": name]
            try PropertyListEncoder().encode(info).write(to: url.appendingPathComponent("Contents/Info.plist"))
            try manager.createSymbolicLink(at: executable, withDestinationURL: shared)
            return (try NativeInstallation(path: url.path), executable)
        }
        let (a, first) = try fixture("A")
        let (b, second) = try fixture("B")
        XCTAssertNotEqual(a, b)
        XCTAssertTrue(try a.confirmsLaunch(bundle: nil, executable: first))
        XCTAssertFalse(try a.confirmsLaunch(bundle: nil, executable: second))
        XCTAssertFalse(try a.confirmsLaunch(bundle: nil, executable: shared))
        XCTAssertThrowsError(try a.confirmsLaunch(bundle: b.url, executable: shared))
        XCTAssertTrue(try a.confirmsLaunch(bundle: a.url, executable: shared))
    }

    func testNameThenPathDuringBundleRegistrationOpensOnlyOnce() async throws {
        let apps = NSWorkspace.shared.runningApplications.filter {
            !$0.isTerminated && $0.isFinishedLaunching && $0.processIdentifier > 0
                && $0.processIdentifier != ProcessInfo.processInfo.processIdentifier
        }
        let (app, installation) = try XCTUnwrap(apps.lazy.compactMap { app -> (NSRunningApplication, NativeInstallation)? in
            guard let url = app.bundleURL, let installation = try? NativeInstallation(path: url.path),
                  app.executableURL?.standardizedFileURL.path == installation.executable.path,
                  NativeProcessIdentity.read(app.processIdentifier) != nil else { return nil }
            return (app, installation)
        }.first)
        var reported = [NSRunningApplication: URL]()
        let discovery = ApplicationDiscovery(reportedBundleURL: { reported[$0] })
        var requests = 0
        let unit = NativeLaunchUnit(installation: installation, discovery: discovery, openApplication: { url, _ in
            XCTAssertEqual(url, installation.url)
            requests += 1
            return app
        })
        let initial = try await unit.perform(check: {}, onDispatch: {}, opened: { _ in })
        XCTAssertTrue(initial.launched)
        let id = try XCTUnwrap(initial.application["id"] as? String)
        func pathLookup() -> [String] {
            discovery.nativeApplications(path: installation.url, continuing: { true })
                .filter { $0["isRunning"] as? Bool == true }.compactMap { $0["id"] as? String }
        }
        XCTAssertEqual(pathLookup(), [id])
        let second = try await unit.perform(check: {}, onDispatch: {}, opened: { _ in })
        XCTAssertFalse(second.launched)
        XCTAssertEqual(second.application["id"] as? String, id)
        let other = try XCTUnwrap(apps.first { !$0.isEqual(app) })
        reported[other] = installation.url
        XCTAssertEqual(pathLookup().count, 2)
        do {
            _ = try await unit.perform(check: {}, onDispatch: {}, opened: { _ in })
            XCTFail("Two matching instances require an explicit selection")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .ambiguousTarget)
        }
        reported = [app: installation.url]
        XCTAssertEqual(pathLookup(), [id])
        XCTAssertEqual(requests, 1)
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
