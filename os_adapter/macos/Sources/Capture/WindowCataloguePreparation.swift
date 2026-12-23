// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Only this operation's first metadata query can run alongside AX collection.
/// No pixels, visibility changes or window selection are performed here.
@MainActor final class WindowCataloguePreparation {
    private let process: NativeProcessIdentity
    private let window: CGWindowID
    private var work: Task<MediaWindow?, Error>?

    init(
        process: NativeProcessIdentity, window: CGWindowID,
        collect: @escaping @MainActor () async throws -> [MediaWindow]
    ) {
        self.process = process
        self.window = window
        work = Task { @MainActor in
            do {
                try RequestDiagnostics.checkCancellation()
                let matches = try await collect().filter { $0.windowID == window }
                try RequestDiagnostics.checkCancellation()
                return matches.count == 1 ? matches.first : nil
            } catch {
                // A metadata miss may fall back to ordinary enumeration. A
                // user refusal or revoked capture access must not be reissued.
                if let refusal = WindowCaptureRefused.systemResponse(error) { throw refusal }
                if let failure = error as? DriverError, failure.captureAccessUnavailable { throw failure }
                return nil
            }
        }
    }

    func cancel() {
        work?.cancel()
        work = nil
    }

    func take(process: NativeProcessIdentity, window: CGWindowID) async throws -> MediaWindow? {
        guard let work else { return nil }
        defer { cancel() }
        try RequestDiagnostics.checkObservationBudget()
        guard process == self.process, window == self.window else { return nil }
        let metric = RequestDiagnostics.metrics?.start(.captureEnumeration)
        defer { metric?.end() }
        // Begin could submit before capture acquired its shorter collection
        // deadline. Cancel that same media request, leaving the delivery reserve.
        let timer = RequestDiagnostics.observationBudget.map { budget in
            Task {
                try await Task.sleep(for: .seconds(max(0, budget.collectionDeadline - budget.clock())))
                work.cancel()
            }
        }
        defer { timer?.cancel() }
        let value = try await withTaskCancellationHandler {
            try await work.value
        } onCancel: { work.cancel() }
        try RequestDiagnostics.checkObservationBudget()
        return self.work == nil ? nil : value
    }
}

extension MediaWindow {
    /// The exact window has already been reselected by the capture scope.
    /// A stale catalogue is only a miss. Resolve it normally before pixels.
    func matchesCurrentWindow(_ info: [String: Any], owner: pid_t, frame: CGRect) -> Bool {
        self.frame == frame
            && (info[kCGWindowNumber as String] as? NSNumber)?.uint32Value == windowID
            && (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == owner
            && (info[kCGWindowLayer as String] as? NSNumber)?.intValue == windowLayer
            && (info[kCGWindowIsOnscreen as String] as? NSNumber)?.boolValue == isOnScreen
            && (info[kCGWindowName as String] as? String) == title
    }
}
