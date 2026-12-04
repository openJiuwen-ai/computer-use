// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// A lifecycle request for one already running instance. Window observation never calls this unit.
@MainActor enum NativeApplicationReopen {
    static func run(
        _ raw: Any?, operation: (Any?) throws -> NativeOperation, launch: NativeLaunchAccess
    ) async throws -> [String: Any] {
        let request = try object(raw, keys: ["operation"])
        let op = try operation(request["operation"])
        guard op.writable, op.request.kind == "reopen", let application = op.target["application"] as? String else {
            throw DriverError("application reopen requires its own application write lease", code: .invalidRequest)
        }
        let target = op.target

        var dispatch = "notDispatched"
        let activity = NativeInputActivity(
            operation: op.token, step: 0, command: "reopenApplication", intent: "reopen", target: target,
            globalInputAllowed: false)
        defer { activity.finish(dispatch: dispatch, cleanup: op.cleanup) }
        do {
            return try await NativeInputActivity.$current.withValue(activity) {
                try await NativeInputActivity.$stage.withValue(.input) {
                    try await op.withActiveUnit(write: true) {
                        guard !op.inputStarted else {
                            throw DriverError("application reopen was already requested", code: .executionUnknown, effect: .possible)
                        }
                        guard case .running(let app) = try launch.discovery.locate(application),
                            let url = app.bundleURL?.standardizedFileURL.resolvingSymlinksInPath()
                        else {
                            throw DriverError("the original running application has no reopenable bundle", code: .unsupportedOperation)
                        }
                        let background = BackgroundTarget(app)
                        let workspace = NSWorkspace.shared
                        // LaunchServices targets a bundle URL. Prove which running
                        // process that URL addresses before sending the request.
                        let matches = workspace.runningApplications.filter {
                            !$0.isTerminated && $0.bundleURL?.standardizedFileURL.resolvingSymlinksInPath() == url
                        }
                        guard matches.count == 1, matches[0].isEqual(app) else {
                            throw DriverError("the original running application is not the unique reopen target", code: .ambiguousTarget)
                        }
                        // A window may have appeared after the SDK's empty catalogue.
                        if let windows = NativeWindows.listIfAvailable(app),
                            windows.contains(where: { $0.menu == nil && $0.level == 0 }) {
                            return ["kind": "applicationReopen", "binding": target, "dispatch": "notDispatched"]
                        }
                        let configuration = NativeLaunchUnit.backgroundConfiguration()
                        try background.validate()
                        try op.check(write: true)
                        try RequestDiagnostics.checkCancellation()
                        let attempt = NativeInputActivity.begin(
                            device: .application, transport: .launch, mechanism: "NSWorkspace.openApplication")
                        try NativeIsolatedDesktop.requireCurrent(recording: attempt)
                        dispatch = "unknown"
                        op.recordInputDispatch()
                        launch.recordEffect()
                        defer { attempt?.returned() }
                        let opened = try await workspace.openApplication(at: url, configuration: configuration)
                        dispatch = "dispatched"
                        guard opened.isEqual(app) else {
                            throw DriverError("application reopen returned a different process", code: .staleTarget)
                        }
                        try background.validate()
                        return ["kind": "applicationReopen", "binding": target, "dispatch": dispatch]
                    }
                }
            }
        } catch {
            guard dispatch != "notDispatched" else { throw error }
            throw DriverError(
                "application reopen may have changed the desktop: \(error)",
                code: (error as? ClassifiedFailure)?.code ?? .executionFailed, effect: .possible,
                next: "observe the original application to check whether a window appeared")
        }
    }
}
