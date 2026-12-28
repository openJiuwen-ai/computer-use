// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Request activation only for a new, explicit foreground launch. An already
/// running instance is left to the enclosing window preparation.
@MainActor struct NativeLaunchUnit {
    let installation: NativeInstallation
    let discovery: ApplicationDiscovery
    var activateOnLaunch = false
    var openApplication: @MainActor (URL, NSWorkspace.OpenConfiguration) async throws -> NSRunningApplication = {
        try await NSWorkspace.shared.openApplication(at: $0, configuration: $1)
    }

    static func backgroundConfiguration() -> NSWorkspace.OpenConfiguration {
        let configuration = NSWorkspace.OpenConfiguration()
        configuration.activates = false
        configuration.createsNewApplicationInstance = false
        configuration.allowsRunningApplicationSubstitution = false
        return configuration
    }

    private func runningInstance() throws -> NSRunningApplication? {
        let matches = discovery.runningInstances(of: installation)
        guard matches.count <= 1 else {
            throw DriverError(
                "several running instances now match the selected installation", code: .ambiguousTarget,
                next: "read the application directory and choose a running instance")
        }
        return matches.first
    }

    func perform(
        check: @escaping @MainActor () throws -> Void, onDispatch: @escaping @MainActor () throws -> Void,
        spotlightReceipt: NativeExecutionReceipt? = nil, opened: (NSRunningApplication) -> Void
    ) async throws -> (application: [String: Any], launched: Bool, spotlight: SpotlightLaunch.Outcome?) {
        try check()
        try installation.validate()
        var running = try runningInstance()
        var spotlight: SpotlightLaunch.Outcome?
        if running == nil, activateOnLaunch, let spotlightReceipt {
            let route = SpotlightLaunch(receipt: spotlightReceipt, check: check, onDispatch: onDispatch)
            spotlight = try await route.submit(installation, discovery: discovery)
            try check()
            running = try runningInstance()
        }
        let app: NSRunningApplication
        let launched: Bool
        if spotlight == .submitted {
            app = try await Self.awaitSubmittedLaunch(registered: running, check: check, lookup: runningInstance)
            launched = true
        } else if let running {
            app = running
            launched = false
        } else {
            let configuration = Self.backgroundConfiguration()
            configuration.activates = activateOnLaunch
            try check()
            try installation.validate()
            try onDispatch()
            let activity = NativeInputActivity.begin(
                device: .application, transport: .launch, mechanism: "NSWorkspace.openApplication")
            defer { activity?.returned() }
            app = try await openApplication(installation.url, configuration)
            launched = true
        }
        opened(app)
        try await ApplicationDiscovery.waitForLaunchObservation(
            BackgroundTarget(app),
            presentationReady: { !launched || app.isFinishedLaunching || !NativeWindows.list(app).isEmpty },
            installationReady: { try discovery.confirmsLaunch(of: installation, for: app) })
        try check()
        guard let entry = discovery.nativeEntry(for: app) else {
            throw DriverError(
                "the selected running application ended before its receipt was recorded", code: .staleTarget)
        }
        return (entry, launched, spotlight)
    }

    static func awaitSubmittedLaunch(
        registered: NSRunningApplication?, check: () throws -> Void, lookup: () throws -> NSRunningApplication?,
        timeout: TimeInterval = 5
    ) async throws -> NSRunningApplication {
        if let registered { return registered }
        let deadline = ProcessInfo.processInfo.systemUptime + timeout
        var delay = 8
        while ProcessInfo.processInfo.systemUptime < deadline {
            try check()
            try await Task.sleep(for: .milliseconds(delay))
            try check()
            if let app = try lookup() { return app }
            delay = min(100, delay * 2)
        }
        throw DriverError("Return was posted to Spotlight but the selected installation has not registered",
                          code: .executionUnknown, effect: .possible,
                          next: "observe the selected application without replaying launch")
    }
}
