// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A native file transfer can hand off to an independent drop destination
/// on the first displacement. A process address only binds the mouse events.
@MainActor final class NativeFileDrag {
    typealias Window = WindowGeometry.WindowMapping
    private let host: Window
    private let original: URL
    private let nativeWindow: AXUIElement?
    private var scope: NativeForegroundRestorationScope?
    private var ownsScope = false
    private var dispatched = false
    private var cleanup = true

    static func file(
        role: String?, url: @autoclosure () -> URL?, filename: @autoclosure () -> String?
    ) -> URL? {
        // A canvas can expose the URL of its local backing image. Only a
        // named file representation warrants preparing a system drop.
        guard role == kAXImageRole, let file = url(), file.isFileURL,
            let name = filename(), !name.isEmpty else { return nil }
        return file
    }

    private static func source(_ hit: AXUIElement?, host: Window, nativeWindow: AXUIElement?) -> URL? {
        guard let hit, let url = file(role: AXAccess.read(hit, kAXRoleAttribute).value as? String,
                                      url: AXAccess.read(hit, kAXURLAttribute).value as? URL,
                                      filename: AXAccess.read(hit, kAXFilenameAttribute).value as? String),
              NativePointerRecipient.belongs(hit, to: nativeWindow, host: host) else { return nil }
        return url
    }

    init?(_ recipient: NativePointerRecipient, host: Window, nativeWindow: AXUIElement?) {
        guard let url = Self.source(recipient.localDragHit, host: host, nativeWindow: nativeWindow) else { return nil }
        self.host = host
        self.nativeWindow = nativeWindow
        original = url
    }

    private func hit(_ point: CGPoint) -> NativeInputWindowHit {
        BackgroundEvents.inputWindowHit(at: point, retained: host, nativeWindow: nativeWindow)
    }

    /// The system drop destination is independent of our process address.
    /// An empty WindowServer hit is conclusive. A failed lookup is not.
    static func obstructed(_ result: NativeInputWindowHit, window: CGWindowID) -> Bool {
        result.windowServer == .noWindow || result.windowID.map { $0 != window } == true
    }

    func require(_ point: CGPoint) throws {
        if Self.obstructed(hit(point), window: host.id) {
            throw DriverError("the original window cannot receive this file drop", code: .inputUnavailable)
        }
    }

    static func checkSource(original: URL, current: URL?) throws {
        if let current, current != original {
            throw DriverError("the file at the original drag point changed", code: .staleTarget)
        }
    }

    func requireSource(_ recipient: NativePointerRecipient, at point: CGPoint) throws {
        // The initial classification already established a named file. A
        // missing filename, role or reverse AX path does not identify a new one.
        let current = recipient.localDragHit.flatMap { AXAccess.read($0, kAXURLAttribute).value as? URL }
        try Self.checkSource(original: original, current: current)
        try require(point)
    }

    static func expose(
        window: CGWindowID, start: CGPoint, end: CGPoint?, hit: (CGPoint) -> NativeInputWindowHit,
        prepare: () async throws -> Void
    ) async throws {
        let points = [start, end].compactMap { $0 }
        let covered = points.contains { point in
            let first = hit(point)
            if first.windowID == window { return false }
            return obstructed(first, window: window) || obstructed(hit(point), window: window)
        }
        guard covered else { return }
        try await prepare()
        if points.contains(where: { obstructed(hit($0), window: window) }) {
            throw DriverError("the original file drag window is still covered", code: .inputUnavailable)
        }
    }

    func prepare(
        _ application: NSRunningApplication, start: CGPoint, end: CGPoint?, held: Bool,
        check: @escaping @MainActor () throws -> Void, onPreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws {
        try await Self.expose(window: host.id, start: start, end: end, hit: hit) {
            let target = BackgroundTarget(application)
            try check()
            try target.validate(input: true)
            try BackgroundEvents.requireWindowOwner(host)
            if !held, let current = NativeForegroundRestorationScope.current {
                scope = current
            } else {
                // A held pair outlives its begin operation. Its own foreground
                // claim stays with the pair until its one release has settled.
                ownsScope = true
                let record: @MainActor (String) -> Void
                if held { record = { _ in } } else { record = onPreparation }
                let owner = held ? nil : NativeForegroundResponsibility.current
                scope = NativeForegroundResponsibility.$current.withValue(owner) {
                    NativeForegroundRestorationScope(
                        target: target.capturedProcessIdentity, onPreparation: record,
                        onCleanupUnknown: { [weak self] in self?.cleanup = false }, afterInput: true,
                        inputState: { [weak self] in self?.dispatched == true ? .completed : .notDispatched },
                        presentation: { .absent })
                }
            }
            scope?.willActivate(recoverOriginal: true)
            var recovery: ForegroundActivation.Recovery?
            defer { recovery?.stop() }
            if !target.isForeground {
                // A file drop borrows the foreground. Do not renew the request
                // over an intervening app switch or the user's subsequent input.
                let activity = NativeForegroundResponsibility.desktopSnapshot().activity
                recovery = .watchingPrevious(for: application) {
                    NativeForegroundResponsibility.desktopSnapshot().activity == activity
                }
                onPreparation("request the original file drag window in front")
                _ = try await ForegroundActivation.request(
                    target, check: check, onCleanupUnknown: onCleanupUnknown, stage: .preparation)
            }
            try check()
            let started = ProcessInfo.processInfo.systemUptime
            let deadline = min(RequestDiagnostics.deadline ?? .infinity, started + 0.9)
            lazy var root = AXUIElementCreateApplication(application.processIdentifier)
            try await Self.awaitExposure(
                pending: {
                    guard ProcessInfo.processInfo.systemUptime < deadline else { return false }
                    return [start, end].compactMap { $0 }.contains { Self.obstructed(hit($0), window: host.id) }
                }, foreground: { target.isForeground },
                raise: {
                    guard let nativeWindow, BackgroundEvents.nativeWindowID(nativeWindow) == host.id else { return }
                    try check()
                    try target.validate(input: true)
                    try BackgroundEvents.requireWindowOwner(host)
                    NativeInputActivity.$stage.withValue(.preparation) {
                        _ = AXMessaging.performAction(nativeWindow, kAXRaiseAction as CFString, window: host.id, timeout: 0.15) {
                            onPreparation("raise the original file drag window")
                        }
                    }
                }, recover: {
                    try recovery?.prepareForeground(
                        started: started, deadline: deadline, application: root, window: host.id,
                        validate: {
                            try check()
                            try target.validate(input: true)
                            try BackgroundEvents.requireWindowOwner(host)
                        }, record: {
                            onPreparation("request foreground for the original file drag through accessibility")
                        })
                }, wait: {
                    try await Task.sleep(for: .milliseconds(12))
                    try check()
                })
        }
    }

    static func awaitExposure(
        pending: () -> Bool, foreground: () -> Bool, raise: () throws -> Void,
        recover: () throws -> Void, wait: () async throws -> Void
    ) async throws {
        var raised = false
        while pending() {
            if foreground() {
                if !raised { try raise(); raised = true }
            } else { try recover() }
            try await wait()
        }
    }

    func willPress() {
        if ownsScope { scope?.willDispatchInput() }
        dispatched = true
    }

    static func afterRelease(
        scope: NativeForegroundRestorationScope, images: () -> NativePointerEvents.DragImages?,
        wait: () async throws -> Bool, finish: () async throws -> Void
    ) async throws {
        // The source may reactivate while the drag image animates back. Give
        // only this new desktop-sized image time to leave before returning
        // the foreground once. The original scope still checks ownership.
        if let before = scope.windowsWhileBorrowed(), let current = images()?.spanningDisplays,
            current.count == 1, let image = current.first, !before.contains(image) {
            repeat {
                guard (try? await wait()) == true else { break }
            } while scope.windowsWhileBorrowed() != nil && images()?.visible.contains(image) == true
        }
        try await finish()
    }

    func finish() async -> Bool {
        guard ownsScope, let scope else { return true }
        ownsScope = false
        do {
            let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.9)
            try await Self.afterRelease(scope: scope, images: {
                guard self.dispatched,
                    let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]]
                else { return nil }
                return NativePointerEvents.dragImages(in: rows, owner: self.host.pid, window: self.host.id,
                                                       displayBounds: NativePointerEvents.activeDisplayBounds)
            }, wait: {
                try RequestDiagnostics.checkCancellation()
                guard ProcessInfo.processInfo.systemUptime + 0.016 < deadline else { return false }
                try await Task.sleep(for: .milliseconds(16))
                return true
            }, finish: {
                _ = try await NativeForegroundRestorationScope.$current.withValue(scope) { try await scope.finish() }
            })
        } catch { cleanup = false }
        return cleanup
    }
}
