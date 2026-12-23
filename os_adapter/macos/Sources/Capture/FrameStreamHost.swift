// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreMedia
import CoreVideo
import Darwin
import FrameRingBridge
@preconcurrency import ScreenCaptureKit

/// Publishes raw BGRA frames into one POSIX shared-memory ring.
@MainActor final class FrameStreamHost {
    static let shared = FrameStreamHost()
    private var producer: FrameStreamProducer?
    private var started: [String: Any]?

    func run(_ raw: Any?) async throws -> [String: Any] {
        guard let params = raw as? [String: Any], let action = params["action"] as? String else {
            throw DriverError("frame stream request is incomplete", code: .invalidRequest)
        }
        if action == "stop" {
            guard var previous = started else {
                throw DriverError("no frame stream is running", code: .invalidRequest)
            }
            await stop()
            previous["stopped"] = true
            return previous
        }
        guard action == "start", let name = params["name"] as? String, let kind = params["kind"] as? String,
              let fps = params["fps"] as? Int, (1...60).contains(fps)
        else { throw DriverError("frame stream action must be start or stop", code: .invalidRequest) }
        await stop()
        let region = params["region"] as? [String: Any]
        let selector = params["selector"] as? String ?? ""
        let title = params["title"] as? String ?? ""
        let producer = try await FrameStreamProducer.start(
            name: name, kind: kind, fps: fps, selector: selector, title: title, region: region)
        self.producer = producer
        let reply: [String: Any] = [
            "name": name, "kind": kind, "width": producer.width, "height": producer.height, "fps": fps,
        ]
        started = reply
        return reply
    }

    func stop() async {
        let current = producer
        producer = nil
        started = nil
        await current?.stop()
    }
}

private final class FrameStreamProducer: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    let width: Int
    let height: Int
    private let queue = DispatchQueue(label: "computer-use.frame-stream")
    private let mapping: UnsafeMutableRawPointer
    private let size: Int
    private let fd: Int32
    private let shmName: String
    private let crop: CGRect?
    private var stream: SCStream?
    private var previous: Data?
    private var seq: UInt64 = 0
    private var ended = false
    private var released = false
    private let slots = 3
    private let slotBytes: Int
    private let stride: Int

    private init(
        width: Int, height: Int, mapping: UnsafeMutableRawPointer, size: Int, fd: Int32, shmName: String,
        crop: CGRect?, stride: Int, slotBytes: Int
    ) {
        self.width = width
        self.height = height
        self.mapping = mapping
        self.size = size
        self.fd = fd
        self.shmName = shmName
        self.crop = crop
        self.stride = stride
        self.slotBytes = slotBytes
    }

    @MainActor static func start(
        name: String, kind: String, fps: Int, selector: String, title: String, region: [String: Any]?
    ) async throws -> FrameStreamProducer {
        guard CGPreflightScreenCaptureAccess() else {
            throw DriverError("screen capture access is unavailable", code: .desktopUnavailable)
        }
        let content = try await ScreenCaptureReply.catalogue(false, onScreenWindowsOnly: true)
        let target = try resolve(content, kind: kind, selector: selector, title: title)
        let crop = cropRect(region, limit: target.pixelSize)
        let width = Int(crop?.width ?? target.pixelSize.width)
        let height = Int(crop?.height ?? target.pixelSize.height)
        guard width > 0, height > 0 else { throw DriverError("frame stream region is empty", code: .invalidRequest) }
        let stride = width * 4
        let slotBytes = 160 + stride * height
        let size = 256 + slotBytes * 3
        let opened = try NativeFrameRing.open(name: name, size: size)
        let producer = FrameStreamProducer(
            width: width, height: height, mapping: opened.mapping, size: size, fd: opened.fd, shmName: opened.name,
            crop: crop, stride: stride, slotBytes: slotBytes)
        producer.writeHeader(
            kind: crop == nil ? kind : "region", windowID: target.windowID, pid: target.pid, origin: target.origin,
            scale: target.scale, crop: crop)
        do {
            let config = SCStreamConfiguration()
            config.width = Int(target.pixelSize.width)
            config.height = Int(target.pixelSize.height)
            config.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(fps))
            config.queueDepth = 3
            config.showsCursor = false
            config.capturesAudio = false
            config.pixelFormat = kCVPixelFormatType_32BGRA
            let stream = SCStream(filter: target.filter, configuration: config, delegate: producer)
            try stream.addStreamOutput(producer, type: .screen, sampleHandlerQueue: producer.queue)
            let starts = ScreenCaptureReply.Starts()
            do {
                try await starts.start(stream)
            } catch {
                _ = await starts.finish()
                throw error
            }
            producer.stream = stream
            return producer
        } catch {
            await producer.stop()
            throw error
        }
    }

    func stop() async {
        if let stream { try? await ScreenCaptureReply.stop(stream) }
        stream = nil
        release()
    }

    private func release() {
        var shouldUnmap = false
        queue.sync {
            ended = true
            if !released {
                mapping.storeBytes(of: UInt32(1), toByteOffset: 76, as: UInt32.self)
                released = true
                shouldUnmap = true
            }
        }
        guard shouldUnmap else { return }
        munmap(mapping, size)
        close(fd)
        shm_unlink(shmName)
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        queue.async {
            guard !self.released else { return }
            self.mapping.storeBytes(of: UInt32(3), toByteOffset: 76, as: UInt32.self)
        }
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, !ended, !released, let pixels = sample.imageBuffer,
              CVPixelBufferGetPixelFormatType(pixels) == kCVPixelFormatType_32BGRA
        else { return }
        let sourceWidth = CVPixelBufferGetWidth(pixels)
        let sourceHeight = CVPixelBufferGetHeight(pixels)
        let expectedWidth = crop == nil ? width : Int(crop!.origin.x) + width
        let expectedHeight = crop == nil ? height : Int(crop!.origin.y) + height
        if sourceWidth < expectedWidth || sourceHeight < expectedHeight
            || (crop == nil && (sourceWidth != width || sourceHeight != height))
        {
            mapping.storeBytes(of: UInt32(3), toByteOffset: 76, as: UInt32.self)
            ended = true
            return
        }
        guard let packed = copy(pixels) else { return }
        publish(packed)
    }

    private func copy(_ pixels: CVPixelBuffer) -> Data? {
        guard CVPixelBufferLockBaseAddress(pixels, .readOnly) == kCVReturnSuccess else { return nil }
        defer { CVPixelBufferUnlockBaseAddress(pixels, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(pixels) else { return nil }
        let rowBytes = CVPixelBufferGetBytesPerRow(pixels)
        let originX = Int(crop?.origin.x ?? 0)
        let originY = Int(crop?.origin.y ?? 0)
        var data = Data(count: stride * height)
        data.withUnsafeMutableBytes { destination in
            guard let out = destination.baseAddress else { return }
            for row in 0..<height {
                let source = base.advanced(by: (originY + row) * rowBytes + originX * 4)
                memcpy(out.advanced(by: row * stride), source, stride)
            }
        }
        return data
    }

    private func publish(_ pixels: Data) {
        let stamp = Int64(Date().timeIntervalSince1970 * 1_000_000_000)
        if let previous, previous == pixels, seq > 0 {
            mapping.storeBytes(of: seq, toByteOffset: 40, as: UInt64.self)
            mapping.storeBytes(of: stamp, toByteOffset: 48, as: Int64.self)
            return
        }
        let dirty = dirtyRect(previous, pixels)
        seq += 1
        let index = Int((seq - 1) % UInt64(slots))
        let offset = 256 + index * slotBytes
        mapping.storeBytes(of: UInt64(1), toByteOffset: offset, as: UInt64.self)
        mapping.storeBytes(of: seq, toByteOffset: offset + 8, as: UInt64.self)
        mapping.storeBytes(of: stamp, toByteOffset: offset + 16, as: Int64.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: offset + 24, as: UInt32.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: offset + 28, as: UInt32.self)
        mapping.storeBytes(of: Int32(dirty.0), toByteOffset: offset + 32, as: Int32.self)
        mapping.storeBytes(of: Int32(dirty.1), toByteOffset: offset + 36, as: Int32.self)
        mapping.storeBytes(of: Int32(dirty.2), toByteOffset: offset + 40, as: Int32.self)
        mapping.storeBytes(of: Int32(dirty.3), toByteOffset: offset + 44, as: Int32.self)
        pixels.withUnsafeBytes { source in
            if let base = source.baseAddress {
                memcpy(mapping.advanced(by: offset + 160), base, pixels.count)
            }
        }
        mapping.storeBytes(of: UInt64(2), toByteOffset: offset, as: UInt64.self)
        mapping.storeBytes(of: seq, toByteOffset: 56, as: UInt64.self)
        mapping.storeBytes(of: seq, toByteOffset: 40, as: UInt64.self)
        mapping.storeBytes(of: stamp, toByteOffset: 48, as: Int64.self)
        mapping.storeBytes(of: seq, toByteOffset: 32, as: UInt64.self)
        previous = pixels
    }

    private func writeHeader(
        kind: String, windowID: UInt64, pid: UInt32, origin: CGPoint, scale: CGSize, crop: CGRect?
    ) {
        mapping.initializeMemory(as: UInt8.self, repeating: 0, count: 256)
        let code: UInt32 = kind == "desktop" ? 1 : kind == "app" ? 2 : kind == "window" ? 3 : 4
        mapping.storeBytes(of: UInt32(0x31465543), toByteOffset: 0, as: UInt32.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: 4, as: UInt32.self)
        mapping.storeBytes(of: UInt32(width), toByteOffset: 8, as: UInt32.self)
        mapping.storeBytes(of: UInt32(height), toByteOffset: 12, as: UInt32.self)
        mapping.storeBytes(of: UInt32(stride), toByteOffset: 16, as: UInt32.self)
        mapping.storeBytes(of: UInt32(slots), toByteOffset: 20, as: UInt32.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: 24, as: UInt32.self)
        mapping.storeBytes(of: code, toByteOffset: 28, as: UInt32.self)
        mapping.storeBytes(of: windowID, toByteOffset: 64, as: UInt64.self)
        mapping.storeBytes(of: pid, toByteOffset: 72, as: UInt32.self)
        let originX = origin.x + (crop?.origin.x ?? 0) / max(scale.width, 1)
        let originY = origin.y + (crop?.origin.y ?? 0) / max(scale.height, 1)
        mapping.storeBytes(of: Double(originX), toByteOffset: 80, as: Double.self)
        mapping.storeBytes(of: Double(originY), toByteOffset: 88, as: Double.self)
        mapping.storeBytes(of: Double(scale.width), toByteOffset: 96, as: Double.self)
        mapping.storeBytes(of: Double(scale.height), toByteOffset: 104, as: Double.self)
        mapping.storeBytes(of: UInt32(slotBytes), toByteOffset: 112, as: UInt32.self)
        mapping.storeBytes(of: UInt32(160), toByteOffset: 116, as: UInt32.self)
    }

    private func dirtyRect(_ previous: Data?, _ current: Data) -> (Int, Int, Int, Int) {
        guard let previous, previous.count == current.count else { return (0, 0, width, height) }
        var left = width, top = height, right = 0, bottom = 0
        previous.withUnsafeBytes { old in
            current.withUnsafeBytes { new in
                guard let a = old.baseAddress?.assumingMemoryBound(to: UInt8.self),
                      let b = new.baseAddress?.assumingMemoryBound(to: UInt8.self)
                else { return }
                for y in 0..<height {
                    for x in 0..<width {
                        let i = y * stride + x * 4
                        if a[i] == b[i], a[i + 1] == b[i + 1], a[i + 2] == b[i + 2], a[i + 3] == b[i + 3] { continue }
                        left = min(left, x)
                        top = min(top, y)
                        right = max(right, x + 1)
                        bottom = max(bottom, y + 1)
                    }
                }
            }
        }
        if right <= left || bottom <= top { return (0, 0, width, height) }
        return (left, top, right - left, bottom - top)
    }

    private struct Target {
        let filter: SCContentFilter
        let pixelSize: CGSize
        let origin: CGPoint
        let scale: CGSize
        let windowID: UInt64
        let pid: UInt32
    }

    private static func resolve(
        _ content: SCShareableContent, kind: String, selector: String, title: String
    ) throws -> Target {
        if kind == "desktop" || (kind == "region" && selector.isEmpty && title.isEmpty) {
            guard let display = content.displays.first(where: { $0.displayID == CGMainDisplayID() }) ?? content.displays.first
            else { throw DriverError("desktop display unavailable", code: .desktopUnavailable) }
            let filter = SCContentFilter(display: display, excludingWindows: [])
            let scale = CGFloat(filter.pointPixelScale)
            let frame = display.frame
            return Target(
                filter: filter, pixelSize: CGSize(width: frame.width * scale, height: frame.height * scale),
                origin: frame.origin, scale: CGSize(width: scale, height: scale), windowID: 0, pid: 0)
        }
        let windows = content.windows.filter { window in
            guard window.isOnScreen, window.frame.width > 1, window.frame.height > 1 else { return false }
            let windowTitle = window.title ?? ""
            let appName = window.owningApplication?.applicationName ?? ""
            let bundle = window.owningApplication?.bundleIdentifier ?? ""
            if !title.isEmpty && windowTitle.range(of: title, options: .caseInsensitive) == nil { return false }
            if selector.isEmpty { return !title.isEmpty }
            return windowTitle.range(of: selector, options: .caseInsensitive) != nil
                || appName.range(of: selector, options: .caseInsensitive) != nil
                || bundle.range(of: selector, options: .caseInsensitive) != nil
        }
        guard let window = windows.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height })
        else { throw DriverError("no visible window matched this frame stream", code: .staleTarget) }
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let scale = CGFloat(filter.pointPixelScale)
        return Target(
            filter: filter,
            pixelSize: CGSize(width: window.frame.width * scale, height: window.frame.height * scale),
            origin: window.frame.origin, scale: CGSize(width: scale, height: scale),
            windowID: UInt64(window.windowID), pid: UInt32(window.owningApplication?.processID ?? 0))
    }

    private static func cropRect(_ region: [String: Any]?, limit: CGSize) -> CGRect? {
        guard let region, let x = region["x"] as? Int, let y = region["y"] as? Int,
              let width = region["width"] as? Int, let height = region["height"] as? Int
        else { return nil }
        let left = max(0, x)
        let top = max(0, y)
        let croppedWidth = min(width, Int(limit.width) - left)
        let croppedHeight = min(height, Int(limit.height) - top)
        guard croppedWidth > 0, croppedHeight > 0 else { return nil }
        return CGRect(x: left, y: top, width: croppedWidth, height: croppedHeight)
    }

}

enum NativeFrameRing {
    static func open(name: String, size: Int) throws -> (fd: Int32, mapping: UnsafeMutableRawPointer, name: String) {
        // Python's SharedMemory opens the POSIX name with a leading slash.
        let path = name.hasPrefix("/") ? name : "/" + name
        let fd = path.withCString { CUCreateFrameRing($0) }
        guard fd >= 0 else {
            throw DriverError("frame ring could not be created", code: .desktopUnavailable)
        }
        guard ftruncate(fd, off_t(size)) == 0,
              let mapping = mmap(nil, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0),
              mapping != MAP_FAILED else {
            close(fd)
            shm_unlink(path)
            throw DriverError("frame ring could not be mapped", code: .desktopUnavailable)
        }
        return (fd, mapping, path)
    }
}
