// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit

struct PickerCaptureStartup {
    struct Window: Equatable {
        let id: CGWindowID
        let pid: pid_t
    }

    let enabled: Bool
    let windows: [Window]

    init(_ arguments: [String]) throws {
        enabled = arguments.contains("--capture-picker-only")
        var windows = [Window]()
        for index in arguments.indices where arguments[index] == "--capture-picker-window" {
            guard enabled, arguments.indices.contains(index + 1) else { throw Self.invalidWindow }
            let parts = arguments[index + 1].split(separator: ":", omittingEmptySubsequences: false)
            guard parts.count == 2,
                parts.allSatisfy({ !$0.isEmpty && $0.utf8.allSatisfy { (48...57).contains($0) } }),
                let id = CGWindowID(parts[0]), id > 0, let pid = pid_t(parts[1]), pid > 1,
                !windows.contains(where: { $0.id == id })
            else { throw Self.invalidWindow }
            windows.append(Window(id: id, pid: pid))
        }
        self.windows = windows
    }

    private static var invalidWindow: DriverError {
        DriverError("picker capture requires distinct positive WID:PID values in picker-only mode", code: .invalidRequest)
    }
}

@available(macOS 15.2, *)
@MainActor protocol PickerWindowPresentation {
    func begin(observing observer: any SCContentSharingPickerObserver, maximumWindows: Int)
    func presentWindow()
    func finishPreparing()
    func end(observing observer: any SCContentSharingPickerObserver)
}

@available(macOS 15.2, *)
@MainActor private struct SystemPickerWindowPresentation: PickerWindowPresentation {
    private let picker = SCContentSharingPicker.shared

    func begin(observing observer: any SCContentSharingPickerObserver, maximumWindows: Int) {
        var configuration = SCContentSharingPickerConfiguration()
        configuration.allowedPickerModes = [.singleWindow]
        configuration.allowsChangingSelectedContent = false
        picker.configuration = configuration
        picker.maximumStreamCount = maximumWindows
        picker.add(observer)
        picker.isActive = true
    }

    func presentWindow() { picker.present(using: .window) }
    func finishPreparing() { picker.maximumStreamCount = 0 }

    func end(observing observer: any SCContentSharingPickerObserver) {
        picker.remove(observer)
        picker.isActive = false
    }
}

@available(macOS 15.2, *)
@MainActor final class PickerCaptureSetup: NSObject, SCContentSharingPickerObserver {
    // The callback borrows the stream only to match the owned reference on
    // MainActor. Holding it prevents object-identity reuse before that match.
    private struct CallbackStream: @unchecked Sendable {
        let value: SCStream?
    }

    private struct Target {
        let window: CGWindowID
        let owner: NativeProcessIdentity
    }

    private let sharing: WindowSharing
    private let picker: any PickerWindowPresentation
    private let windowOwner: @MainActor (CGWindowID) -> NativeProcessIdentity?
    private let report: ([String: Any]) -> Void
    private var targets: [Target] = []
    private var remaining: ArraySlice<Target> = []
    private var pending: Target?
    private var loading: Task<Void, Never>?
    private var attached = false

    init(
        sharing: WindowSharing, picker: any PickerWindowPresentation = SystemPickerWindowPresentation(),
        windowOwner: @escaping @MainActor (CGWindowID) -> NativeProcessIdentity? = WindowSharing.pickerWindowOwner,
        report: @escaping ([String: Any]) -> Void = { diagnose($0) }
    ) {
        self.sharing = sharing
        self.picker = picker
        self.windowOwner = windowOwner
        self.report = report
    }

    func begin(_ windows: [PickerCaptureStartup.Window]) {
        guard !windows.isEmpty, !attached else { return }
        do {
            try sharing.checkAvailable()
            targets = try windows.map { target in
                guard let owner = windowOwner(target.id), owner.pid == target.pid else {
                    throw DriverError("the requested picker window or process is unavailable", code: .staleTarget)
                }
                return Target(window: target.id, owner: owner)
            }
        } catch {
            reportFailure(error)
            return
        }
        remaining = targets[...]
        attached = true
        sharing.onPickerPreparationInterrupted = { [weak self] window, error in
            self?.stopPreparation(window: window, error: error) ?? false
        }
        picker.begin(observing: self, maximumWindows: windows.count)
        _ = presentNext()
    }

    private func presentNext() -> Bool {
        pending = remaining.popFirst()
        guard pending != nil else { return false }
        picker.presentWindow()
        return true
    }

    private func confirmPreparedWindows() throws {
        // A window selected earlier can close or stop sharing while another
        // picker is still open. A count of successful starts cannot prove readiness.
        let confirmed = try targets.map { target -> [String: Int] in
            try sharing.requirePreparedPickerStream(window: target.window, owner: target.owner)
            return ["windowID": Int(target.window), "pid": Int(target.owner.pid)]
        }
        sharing.onPickerPreparationInterrupted = nil
        picker.finishPreparing()
        report(["kind": "picker_setup", "status": "ready", "count": confirmed.count, "windows": confirmed])
    }

    private func detach() {
        if attached {
            sharing.onPickerPreparationInterrupted = nil
            picker.end(observing: self)
        }
        attached = false
        pending = nil
        remaining = []
        targets = []
    }

    func close() async {
        detach()
        loading?.cancel()
        await loading?.value
    }

    private func failed(_ error: Error) async {
        guard attached else { return }
        detach()
        await sharing.discardPickerStreams()
        reportFailure(error)
    }

    private func stopPreparation(window: CGWindowID?, error: Error) -> Bool {
        guard attached, window == nil || targets.contains(where: { $0.window == window }) else { return false }
        // WindowSharing drains the streams. Terminate the pending picker and
        // its own wait now, even if the driver has never received an SDK command.
        detach()
        loading?.cancel()
        reportFailure(error)
        return true
    }

    private func reportFailure(_ error: Error) {
        report(["kind": "picker_setup", "status": "failed", "reason": String(describing: error)])
    }

    nonisolated func contentSharingPicker(
        _ picker: SCContentSharingPicker, didUpdateWith filter: SCContentFilter, for stream: SCStream?
    ) {
        let callback = CallbackStream(value: stream)
        Task { @MainActor in
            guard attached else { return }
            if let stream = callback.value {
                await sharing.pickerSelectionChanged(stream)
                return
            }
            guard let target = pending else { return }
            pending = nil
            loading = Task { @MainActor in
                do {
                    try await sharing.startPickerStream(filter, window: target.window, owner: target.owner)
                    try Task.checkCancellation()
                    guard attached else { return }
                    if !presentNext() { try confirmPreparedWindows() }
                } catch { await failed(error) }
            }
        }
    }

    nonisolated func contentSharingPicker(_ picker: SCContentSharingPicker, didCancelFor stream: SCStream?) {
        guard stream == nil else { return }
        Task { @MainActor in
            guard pending != nil else { return }
            await failed(DriverError("the user cancelled window selection", code: .desktopUnavailable))
        }
    }

    nonisolated func contentSharingPickerStartDidFailWithError(_ error: Error) {
        Task { @MainActor in
            guard pending != nil else { return }
            await failed(error)
        }
    }
}
