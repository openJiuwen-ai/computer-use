// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreImage
import CoreMedia
import Network
@preconcurrency import ScreenCaptureKit

/// One bounded encoder and a dedicated socket. Frames never enter an action reply.
final class PreviewFrames: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    private let maxDimension: Int
    let queue = DispatchQueue(label: "computer-use.preview.frames", qos: .utility)
    private let socket: NWConnection
    private let handshake: Data
    @MainActor private var started = false
    private var ending = false  // Used on the serial media queue.
    private let context = CIContext(options: [.cacheIntermediates: false])
    private(set) lazy var delivery: WindowPreviewDelivery = WindowPreviewDelivery(
        queue: queue, encode: { [weak self] in self?.jpeg(CIImage(cvPixelBuffer: $0)) },
        send: { [weak self] in self?.send($0) { [weak self] in self?.delivery.sent() } })
    private(set) lazy var applicationDelivery: PreviewDelivery<CIImage> = PreviewDelivery(
        queue: queue, encode: { [weak self] in self?.jpeg($0) },
        send: { [weak self] in self?.send($0) { [weak self] in self?.applicationDelivery.sent() } })

    private let reportStop: @Sendable (PreviewFrames, NSError?) -> Void

    init(port: NWEndpoint.Port, key: String, name: String, maxDimension: Int,
         reportStop: @escaping @Sendable (PreviewFrames, NSError?) -> Void) {
        self.maxDimension = maxDimension
        self.reportStop = reportStop
        socket = NWConnection(host: "127.0.0.1", port: port, using: .tcp)
        let label = Data(name.prefix(100).utf8).base64EncodedString()
        handshake = Data("\(key)\n\(label)\n".utf8)
        super.init()
    }

    @MainActor func connect() {
        started = true
        socket.stateUpdateHandler = { [weak self] state in
            if case .failed = state, let self { self.reportStop(self, nil) }
        }
        socket.start(queue: queue)
        socket.send(content: handshake, completion: .idempotent)
    }

    @MainActor func close(clearing: Bool) {
        guard clearing && started else { socket.cancel(); return }
        queue.async {
            self.ending = true
            // A zero-length frame explicitly revokes displayed pixels before this producer disconnects.
            self.socket.send(content: Data(repeating: 0, count: 4), contentContext: .finalMessage,
                             isComplete: true, completion: .contentProcessed { [socket = self.socket] _ in socket.cancel() })
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        captureStopped(error)
    }

    func captureStopped(_ error: Error) { reportStop(self, error as NSError) }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen,
              let info = (CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                          as? [[SCStreamFrameInfo: Any]])?.first,
              let raw = info[.status] as? Int, let status = SCFrameStatus(rawValue: raw)
        else { return }
        delivery.offer(status, pixels: sample.isValid ? sample.imageBuffer : nil)
    }

    private func jpeg(_ image: CIImage) -> Data? {
        func encode(longEdge: Int) -> Data? {
            let scale = min(1, CGFloat(longEdge) / max(image.extent.width, image.extent.height))
            return context.jpegRepresentation(of: image.transformed(by: .init(scaleX: scale, y: scale)),
                                              colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!,
                                              options: [kCGImageDestinationLossyCompressionQuality as CIImageRepresentationOption: 0.72])
        }
        guard let data = encode(longEdge: maxDimension) else { return nil }
        // The viewer transport accepts JPEG packets up to 2 MiB.
        return data.count > 2 * 1024 * 1024 ? encode(longEdge: 800) : data
    }

    private func send(_ bytes: Data, sent: @escaping @Sendable () -> Void) {
        guard !ending else { return }
        var size = UInt32(bytes.count).bigEndian
        var message = withUnsafeBytes(of: &size) { Data($0) }
        message.append(bytes)
        socket.send(content: message, completion: .contentProcessed { [weak self] error in
            guard let self else { return }
            if error != nil { self.reportStop(self, nil) }
            else { sent() }
        })
    }
}

/// A capture callback only replaces the pending frame. Encoding runs on the preview queue.
typealias WindowPreviewDelivery = PreviewDelivery<CVPixelBuffer>

final class PreviewDelivery<Pixels>: @unchecked Sendable {
    private enum Frame {
        case clear
        case image(Pixels)
    }
    private let lock = NSLock()
    private let queue: DispatchQueue?
    private let encode: (Pixels) -> Data?
    private let send: (Data) -> Void
    private var sending = false
    private var pending: Frame?

    init(queue: DispatchQueue? = nil, encode: @escaping (Pixels) -> Data?, send: @escaping (Data) -> Void) {
        self.queue = queue
        self.encode = encode
        self.send = send
    }

    func offer(_ status: SCFrameStatus, pixels: Pixels?) {
        let frame: Frame
        switch status {
        case .blank, .suspended, .stopped: frame = .clear
        case .complete:
            guard let pixels else { return }
            frame = .image(pixels)
        default: return
        }
        let start = lock.withLock {
            pending = frame
            guard !sending else { return false }
            sending = true
            return true
        }
        if start { schedule() }
    }

    func sent() {
        let again = lock.withLock {
            if pending != nil { return true }
            sending = false
            return false
        }
        if again { schedule() }
    }

    private func schedule() {
        if let queue { queue.async { self.sendNext() } }
        else { sendNext() }
    }

    private func sendNext() {
        let next = lock.withLock {
            defer { pending = nil }
            return pending
        }
        switch next {
        case .clear: send(Data())
        case .image(let pixels):
            if let bytes = encode(pixels) { send(bytes) }
            else { sent() }
        case nil: break
        }
    }
}

@MainActor final class WindowPreviewStream {
    private let maxDimension: Int
    private var task: Task<Void, Never>?
    private var stream: SCStream?
    private(set) var frames: PreviewFrames?
    private var application: ApplicationPreviewCapture?
    private var ownsRunningStream = false
    private var borrowedFrames: WindowStreamFrames?

    init(maxDimension: String? = ProcessInfo.processInfo.environment["COMPUTER_USE_MACOS_PREVIEW_MAX_DIMENSION"]) {
        let requested = maxDimension.flatMap(Int.init) ?? 800
        self.maxDimension = requested > 0 ? min(requested, 1600) : 800
    }

    func captureSize(_ points: CGSize, pointPixelScale: CGFloat) -> (width: Int, height: Int) {
        let scale = maxDimension > 800 && pointPixelScale.isFinite ? max(1, pointPixelScale) : 1
        return WindowCapture.pixelDimensions(CGSize(width: points.width * scale, height: points.height * scale),
                                             maxDimension: maxDimension)
    }

    func sourceEnded(_ source: SCStream) {
        if stream === source { stop() }
    }

    func stop(clearing: Bool = false) {
        task?.cancel()
        task = nil
        application?.stop()
        application = nil
        frames?.close(clearing: clearing)
        if let borrowedFrames, let frames { borrowedFrames.detachPreview(frames.delivery) }
        else if let stream, let frames {
            try? stream.removeStreamOutput(frames, type: .screen)
            if ownsRunningStream { Task { try? await stream.stopCapture() } }
        }
        borrowedFrames = nil
        frames = nil
        stream = nil
        ownsRunningStream = false
    }

    func openOutput(port: NWEndpoint.Port, key: String, name: String, sharing: WindowSharing) -> PreviewFrames {
        let output = PreviewFrames(port: port, key: key, name: name, maxDimension: maxDimension) { [weak self] source, error in
            Task { @MainActor in await self?.sourceInterrupted(source, error: error, sharing: sharing) }
        }
        frames = output
        return output
    }

    func sourceInterrupted(_ source: PreviewFrames, error: NSError?, sharing: WindowSharing) async {
        guard frames === source else { return }
        // Capture errors come from an already-stopped stream or an unsuccessful start.
        // A network disconnect still has to stop an owned capture.
        if let error {
            ownsRunningStream = false
            // Register a system user stop before EOF can cause the viewer to reconnect.
            await sharing.previewInterrupted(error)
        }
        if frames === source { stop(clearing: error.map(WindowSharing.isUserStop) == true) }
    }

    func attachBorrowed(_ source: SCStream, collector: WindowStreamFrames, output: PreviewFrames) {
        // Adding a second .screen output silently replaces the picker's original screenshot sink.
        borrowedFrames = collector
        stream = source
        collector.attachPreview(output.delivery)
    }

    func configure(_ value: Any?, directory: NativeDirectory, sharing: WindowSharing) {
        stop()
        guard let value = value as? [String: Any],
              let number = value["port"] as? UInt16, let port = NWEndpoint.Port(rawValue: number),
              let key = value["key"] as? String, key.count == 48, key.allSatisfy(\.isHexDigit)
        else { return }
        if let id = value["application"] as? String {
            guard !sharing.pickerOnly, let owner = try? directory.runningOwner(id) else { return }
            let output = openOutput(port: port, key: key, name: owner.localizedName ?? "", sharing: sharing)
            output.connect()
            guard CGPreflightScreenCaptureAccess(), (try? sharing.checkAvailable()) != nil else {
                stop(clearing: true)
                return
            }
            let capture = ApplicationPreviewCapture(output: output, maxDimension: maxDimension)
            application = capture
            task = Task { await capture.follow(owner) }
            return
        }
        guard let scope = value["surface"] as? String,
              let surface = directory.surface(scope), let native = surface.native, !surface.owner.isTerminated
        else { return }
        task = Task {
            do {
                try Task.checkCancellation()
                try sharing.checkAvailable()
                let borrowedStream = try sharing.previewPickerStream(window: native.mapping.id, owner: native.process)
                let output = openOutput(port: port, key: key, name: surface.owner.localizedName ?? "", sharing: sharing)
                defer { if stream == nil, frames === output { stop() } }
                if let borrowedStream {
                    output.connect()
                    attachBorrowed(borrowedStream.stream, collector: borrowedStream.frames, output: output)
                    return
                }
                guard CGPreflightScreenCaptureAccess() else { return }
                let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false)
                try Task.checkCancellation()
                guard !surface.owner.isTerminated, NativeProcessIdentity.read(native.process.pid) == native.process,
                      let window = content.windows.first(where: {
                          $0.windowID == native.mapping.id && $0.owningApplication?.processID == native.process.pid
                      }) else { return }
                let config = SCStreamConfiguration()
                let filter = SCContentFilter(desktopIndependentWindow: window)
                let size = captureSize(window.frame.size, pointPixelScale: CGFloat(filter.pointPixelScale))
                config.width = size.0
                config.height = size.1
                config.minimumFrameInterval = CMTime(value: 1, timescale: 8)
                config.queueDepth = 3
                config.showsCursor = false
                config.capturesAudio = false
                config.ignoreShadowsSingleWindow = true
                if #available(macOS 14.2, *) { config.includeChildWindows = false }
                let producer = SCStream(filter: filter, configuration: config, delegate: output)
                try Task.checkCancellation()
                try sharing.checkAvailable()
                output.connect()
                try producer.addStreamOutput(output, type: .screen, sampleHandlerQueue: output.queue)
                stream = producer
                do { try await producer.startCapture() }
                catch { await sourceInterrupted(output, error: error as NSError, sharing: sharing); return }
                if frames === output { ownsRunningStream = true }
                else { try? await producer.stopCapture() }
            } catch { /* Optional preview cannot affect the interaction. */ }
        }
    }
}
