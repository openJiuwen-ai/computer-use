// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Cmd-Space and the search are preparation. Only the Return down crosses
/// the launch barrier. After that, waiting for the original process is the
/// only legal continuation, even if Spotlight disappears without a receipt.
@MainActor struct SpotlightLaunch {
    let receipt: NativeExecutionReceipt
    let check: @MainActor () throws -> Void
    let onDispatch: @MainActor () throws -> Void

    enum Outcome: String {
        case submitted = "Launched via Spotlight."
        case notIndexed = "Used native launch because the Spotlight name did not identify one installation."
        case unavailable = "Used native launch because Spotlight was unavailable or already open."
        case focus = "Used native launch because Spotlight search focus was not confirmed."
        case selection = "Used native launch because the selected Spotlight application was not confirmed."
    }

    private enum Unavailable: Error { case panel, selection }

    func submit(_ installation: NativeInstallation, discovery: ApplicationDiscovery) async throws -> Outcome {
        guard NativeInputAuthorization.globalInputAllowed else { return .unavailable }
        guard let name = SpotlightIndex.searchName(for: installation) else { return .notIndexed }
        guard let app = SpotlightPanel.available() else { return .unavailable }
        return try await NativeInputAuthorization.$globalInputRequested.withValue(true) {
            try await search(name, in: app, installation: installation, discovery: discovery)
        }
    }

    private func search(
        _ name: String, in app: AXUIElement, installation: NativeInstallation, discovery: ApplicationDiscovery
    ) async throws -> Outcome {
        var panel: SpotlightPanel?
        do {
            try await prepare("super+space", reason: "request Spotlight with Command-Space")
            panel = try await wait(for: 0.45) { SpotlightPanel.focused(in: app) }
            guard let panel, let prior = panel.text() else { throw Unavailable.panel }
            if !prior.isEmpty && panel.text(kAXSelectedTextAttribute) != prior {
                try await prepare("super+a", panel: panel, reason: "select previous Spotlight query")
            }
            try await prepare(name, panel: panel, text: true, reason: "type the application name into Spotlight")
            let selected = try await waitForSelection(
                focused: panel.hasFocus, selected: { panel.selectedApplication(named: name) })
            guard selected, discovery.runningInstances(of: installation).isEmpty,
                SpotlightIndex.applicationPaths(named: name) == [installation.url.path]
            else { throw Unavailable.selection }
            try await Input.preparedKey(
                "Return", delivery: .desktop, validate: check, onDispatch: { endpoint in
                    try endpoint()
                    try check()
                    try installation.validate()
                    guard panel.selectedApplication(named: name), panel.hasFocus() else { throw Unavailable.selection }
                    try onDispatch()
                }, onPosted: { receipt.recordAccepted() }, onCleanupUnknown: { receipt.recordCleanupUnknown() })
            return .submitted
        } catch let reason as Unavailable {
            // Only close a panel we opened and whose query we still own.
            if let panel, panel.hasFocus(), panel.text() == name {
                do { try await prepare("super+space", panel: panel, reason: "dismiss unmatched Spotlight search") }
                catch Unavailable.panel { /* Focus has moved, leave the new owner alone. */ }
            }
            return reason == .panel ? .focus : .selection
        }
    }

    private func prepare(
        _ value: String, panel: SpotlightPanel? = nil, text: Bool = false, reason: String
    ) async throws {
        let beforeDown: NativeUnitBoundary.Dispatch = { endpoint in
            try endpoint()
            try check()
            if let panel, !panel.hasFocus() { throw Unavailable.panel }
        }
        var recorded = false
        let posted: @MainActor () -> Void = {
            if !recorded {
                receipt.recordPreparation(reason)
                recorded = true
            }
        }
        let cleanup = { receipt.recordCleanupUnknown() }
        try await NativeInputActivity.$stage.withValue(.preparation) {
            if text {
                try await Input.preparedText(
                    value, delivery: .desktop, applicationPID: nil, validate: check,
                    onDispatch: beforeDown, onPosted: posted, onCleanupUnknown: cleanup)
            } else {
                try await Input.preparedKey(
                    value, delivery: .desktop, validate: check, onDispatch: beforeDown,
                    onPosted: posted, onCleanupUnknown: cleanup)
            }
        }
    }

    func waitForSelection(focused: () -> Bool, selected: () -> Bool) async throws -> Bool {
        // Refresh can transiently hide AX focus. Observe only until both
        // signals agree, then revalidate them again at the actual key down.
        try await wait(for: 0.85) {
            focused() && selected() ? true : nil
        } == true
    }

    private func wait<T>(for interval: TimeInterval, sample: () throws -> T?) async throws -> T? {
        let end = ProcessInfo.processInfo.systemUptime + interval
        repeat {
            try check()
            if let result = try sample() { return result }
            try await Task.sleep(for: .milliseconds(12))
        } while ProcessInfo.processInfo.systemUptime < end
        return nil
    }
}
