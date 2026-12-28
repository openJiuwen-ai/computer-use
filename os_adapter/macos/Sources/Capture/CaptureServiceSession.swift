// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit

/// ScreenCaptureKit runs in one process. Each execution driver retains its own stream lifetimes,
/// preview subscriptions, outstanding image transaction and immutable catalogue.
@MainActor final class CaptureServiceSession {
    private let sharing: WindowSharing
    private let frames: FrameStreamHost
    private let preview: PreviewCaptureService
    private let paste: PasteCaptureService
    /// An exact, single-use preflight for this peer's open joint read.
    /// A different window, process, geometry or expired preparation must
    /// check permission and wait for its own frame.
    struct LivePreparation {
        let key: String
        let owner: NativeProcessIdentity
        let id: CGWindowID
        let frame: CGRect
        var requestedAt = mach_absolute_time()
        let opened = ProcessInfo.processInfo.systemUptime

        static func frameStart(live: UInt64?, pixels: UInt64, repaint: UInt64?) -> UInt64 {
            // Never use a frame before this observation. Require up to two
            // 60 Hz refresh intervals after input, without waiting past the ordinary
            // pixel request when the AX reply arrived earlier.
            max(live ?? pixels, min(pixels, repaint ?? 0))
        }

        func matches(
            _ mapping: WindowGeometry.WindowMapping, key: String?, current: NativeProcessIdentity?,
            now: TimeInterval = ProcessInfo.processInfo.systemUptime
        ) -> Bool {
            self.key == key && owner == current && mapping.pid == owner.pid && mapping.id == id
                && mapping.frame == frame && now >= opened && now - opened <= 0.100
        }
    }
    private var livePreparation: LivePreparation?
    private var catalogue: (key: String, owner: NativeProcessIdentity, windows: [SCWindow])?
    private var shutdown: Task<Bool, Never>?

    init(sendEvent: @escaping ([String: Any]) -> Void) {
        let sharing = WindowSharing()
        self.sharing = sharing
        frames = FrameStreamHost(sharing: sharing)
        preview = PreviewCaptureService(sharing: sharing)
        paste = PasteCaptureService(sharing: sharing, sendEvent: sendEvent)
        sharing.onWindowStream = { id, started in sendEvent(["kind": "sharing.window", "id": id, "started": started]) }
        sharing.onUserStop = { [weak preview, weak frames] in
            frames?.revoke()
            preview?.stop(clearing: true)
            sendEvent(["kind": "sharing.userStopped"])
        }
    }

    func call(_ method: String, _ params: [String: Any]) async throws -> [String: Any] {
        if method == "session.close" {
            // Focus teardown needs only the retirement of this peer's exact window streams.
            // All other media is drained on EOF, including when this acknowledgement is lost.
            await frames.stop()
            await sharing.stop()
            guard sharing.windowCleanupConfirmed else {
                throw DriverError("capture stream cleanup remains unconfirmed", code: .desktopUnavailable)
            }
            return [:]
        }
        guard shutdown == nil else { throw CancellationError() }
        if method == "frame.stream" { return try await frames.run(params) }
        if method == "window.commit" || method == "window.abort" {
            try await sharing.finishRemoteCapture(try string(params["claim"], label: "claim"), commit: method == "window.commit")
            return [:]
        }
        if method.hasPrefix("preview.") { return try await preview.call(method, params) }
        if method.hasPrefix("paste.") { return try await paste.call(method, params) }
        try sharing.checkAvailable()
        let requested = mach_absolute_time()
        let preparation = livePreparation
        livePreparation = nil
        let liveStart: UInt64?
        if method == "window.pixels", params["windowFrame"] != nil, let preparation,
            let mapping = try? MediaWindowMapping.decode(params), sharing.hasLiveStream(mapping.id),
            preparation.matches(mapping, key: params["catalogue"] as? String, current: NativeProcessIdentity.read(mapping.pid)) {
            liveStart = preparation.requestedAt
        } else { liveStart = nil }
        guard liveStart != nil || CGPreflightScreenCaptureAccess() else {
            throw DriverError("screen recording permission denied", code: .desktopUnavailable, captureAccessUnavailable: true)
        }
        switch method {
        case "window.catalogue":
            guard let pid = params["pid"] as? pid_t, let owner = NativeProcessIdentity.read(pid) else {
                throw ObservationChanged("capture window owner exited")
            }
            let key = UUID().uuidString
            if let id = params["streaming"] as? CGWindowID, sharing.hasLiveStream(id),
                let window = MediaWindow.current(id, owner: pid) {
                catalogue = nil
                livePreparation = LivePreparation(key: key, owner: owner, id: id, frame: window.frame, requestedAt: requested)
                return ["catalogue": key, "windows": [window.fields], "streaming": true]
            }
            let windows = try await MediaWindow.localWindows(pid: pid)
            try RequestDiagnostics.checkCancellation()
            guard shutdown == nil, NativeProcessIdentity.read(pid) == owner else { throw ObservationChanged("capture owner changed") }
            catalogue = (key, owner, windows)
            return ["catalogue": key, "windows": windows.map { MediaWindow($0, catalogue: key).fields }]
        case "window.pixels":
            let mapping = try MediaWindowMapping.decode(params)
            let frameName = params["windowFrame"] as? String
            let source: SCWindow?
            if frameName != nil, sharing.startedWindowIDs.contains(mapping.id),
                let key = params["catalogue"] as? String, key.isEmpty || key == preparation?.key {
                source = nil
            } else if let catalogue, catalogue.key == params["catalogue"] as? String, catalogue.owner.pid == mapping.pid,
                  catalogue.owner == NativeProcessIdentity.read(mapping.pid),
                  let window = catalogue.windows.first(where: { $0.windowID == mapping.id }),
                  window.frame == mapping.frame {
                source = window
            } else { throw WindowCapturePending(description: "original window capture catalogue expired") }
            guard CGFloat(mapping.width) <= ceil(mapping.frame.width), CGFloat(mapping.height) <= ceil(mapping.frame.height)
            else { throw DriverError("invalid window dimensions", code: .invalidRequest) }
            self.catalogue = nil
            return try await sharing.stageRemoteCapture(params["claim"] as? String) {
                if let frameName, WindowFrameTransfer.valid(frameName), let requestedAt = params["requestedAt"] as? UInt64,
                    max(mapping.width, mapping.height) <= 2048 {
                    let start = LivePreparation.frameStart(
                        live: liveStart, pixels: requestedAt, repaint: params["repaint"] as? UInt64)
                    let pixels = try await self.sharing.windowPixels(mapping, source: source, after: start)
                    if try WindowCapture.transfer(pixels.image, mapping: mapping, sharing: self.sharing, name: frameName) {
                        return ["windowFrame": frameName, "pixelSource": pixels.pixelSource(mapping)]
                    }
                    return ["png": try pixels.encodePNG(), "pixelSource": pixels.pixelSource(mapping)]
                }
                guard let window = source else { throw DriverError("missing window source", code: .invalidRequest) }
                let pixels = try await WindowCapture.readPixels(window, mapping: mapping, sharing: self.sharing)
                guard pixels.image.width == mapping.width, pixels.image.height == mapping.height else {
                    throw DriverError("unexpected window screenshot dimensions")
                }
                try WindowCapture.requireVisiblePixels(pixels.image)
                let metric = RequestDiagnostics.metrics?.start(.capturePNGEncoding)
                defer { metric?.end() }
                return ["png": try pixels.encodePNG(), "pixelSource": pixels.pixelSource(mapping)]
            }
        case "desktop.pixels":
            guard let maximum = params["maxDimension"] as? Int, let displays = params["displays"] as? [[String: Any]] else {
                throw DriverError("invalid desktop capture parameters", code: .invalidRequest)
            }
            let geometry = try DesktopCapture.geometry(maxDimension: maximum)
            guard NSArray(array: geometry.captureLayout).isEqual(to: displays) else {
                throw ObservationChanged("desktop layout changed before capture")
            }
            let overlay = (params["passiveWindow"] as? String).flatMap(NativeDesktopDecoration.PassiveWindow.init)
            return try await DesktopCapture.localPixels(geometry, host: overlay).fields
        default:
            throw DriverError("unknown media request", code: .invalidRequest)
        }
    }

    @discardableResult func close() async -> Bool {
        if let shutdown { return await shutdown.value }
        catalogue = nil
        let task = Task { @MainActor in
            await frames.stop()
            await sharing.stop()
            let previewEnded = await preview.close()
            let pasteEnded = await paste.close()
            return previewEnded && pasteEnded && sharing.windowCleanupConfirmed
        }
        shutdown = task
        return await task.value
    }
}
