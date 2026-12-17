// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// One explicit installation launch. This never chooses a different bundle,
/// activates an existing window, or retries a potentially completed launch.
@MainActor struct NativeLaunchUnit {
    let installation: NativeInstallation
    let discovery: ApplicationDiscovery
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

    func perform(check: () throws -> Void, onDispatch: () throws -> Void,
                 opened: (NSRunningApplication) -> Void) async throws -> (
        application: [String: Any], launched: Bool
    ) {
        try check()
        try installation.validate()
        let matches = discovery.runningInstances(of: installation)
        guard matches.count <= 1 else {
            throw DriverError(
                "several running instances now match the selected installation", code: .ambiguousTarget,
                next: "read the application directory and choose a running instance")
        }
        let app: NSRunningApplication
        let launched: Bool
        if let running = matches.first {
            app = running
            launched = false
        } else {
            let configuration = Self.backgroundConfiguration()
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
        return (entry, launched)
    }
}
