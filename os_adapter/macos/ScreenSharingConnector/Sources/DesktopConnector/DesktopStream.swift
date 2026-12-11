// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import CoreGraphics
import Foundation

/// A visible region has one full refresh followed by server-pushed updates.
struct PreviewRegion {
    private var subscribed: DisplaySize?

    mutating func start(_ size: DisplaySize, framebufferReset: Bool = false) -> Data? {
        // Apple's initial DesktopSize consumes the pending refresh, even at the ServerInit dimensions.
        guard size.available, framebufferReset || size != subscribed else { return nil }
        subscribed = size
        var refresh = Data([3, 0, 0, 0, 0, 0])
        refresh.append16(size.width)
        refresh.append16(size.height)
        refresh.append(Self.subscription(size))
        return refresh
    }

    mutating func stop() -> Data? {
        guard subscribed != nil else { return nil }
        subscribed = nil
        return Self.subscription(nil)
    }

    private static func subscription(_ size: DisplaySize?) -> Data {
        var message = Data([9, 0, 0, size == nil ? 0 : 1, 0, 0, 0, 0, 0, 0, 0, 0])
        message.append16(size?.width ?? 0)
        message.append16(size?.height ?? 0)
        return message
    }
}

actor DesktopStream {
    nonisolated let wire = Wire()
    private var size = DisplaySize(width: 0, height: 0)
    private var visible = false
    private var configured = false
    private var region = PreviewRegion()
    private var canvas: PreviewCanvas?
    private var lastFrame = ContinuousClock.now
    private var dirty = false
    private var publishTask: Task<Void, Never>?
    private let frame: @MainActor (CGImage) -> Void

    init(frame: @escaping @MainActor (CGImage) -> Void) { self.frame = frame }

    func run(account: String, ready: @escaping @MainActor () -> Void) async throws {
        wire.start()
        defer {
            wire.close()
            publishTask?.cancel()
            publishTask = nil
            canvas = nil
        }
        size = try await VirtualLogin.establish(wire, account: account)
        await ready()
        while true {
            let type = try await wire.read(1)[0]
            switch type {
            case 0: try await framebufferUpdate()
            case 2, 7: break  // Bell and Apple keep-alive.
            case 3:
                let header = try await wire.read(7)
                try await discard(Int(header.u32(3)), limit: 16 * 1024 * 1024)
            case 20:
                _ = try await wire.read(1)
                let message = try await wire.record(limit: 65535)
                if message.count >= 4, message.u16(2) == 1 { throw ConnectorError("系统已关闭屏幕共享。") }
            case 81: try await displayInfo()
            default: throw ConnectorError("不支持的屏幕共享消息 \(type)。")
            }
        }
    }

    func preview(_ enable: Bool) async throws {
        guard enable != visible else { return }
        visible = enable
        if enable {
            var command = Data()
            if !configured {
                configured = true
                command = Self.viewerFormat()
            }
            if let start = region.start(size) { command.append(start) }
            if !command.isEmpty { try await wire.send(command) }
        } else {
            canvas = nil
            dirty = false
            publishTask?.cancel()
            publishTask = nil
            if let stop = region.stop() { try await wire.send(stop) }
        }
    }

    // ARD ViewerInfo v1 followed by lossless display mode, display metadata and disabled pasteboard.
    private static func viewerFormat() -> Data {
        var data = Data(repeating: 0, count: 66)
        data[0] = 33
        data[3] = 62
        data[5] = 1
        data[9] = 2
        data[13] = 6
        data[17] = 1
        data[25] = 15
        // Capability bitmap for framebuffer, display and viewer negotiation.
        data[34] = 0xb0
        data[36] = 0x0c
        data[37] = 0x03
        data[38] = 0x90
        data[44] = 0x40
        data.append(contentsOf: [10, 0, 0, 1, 13, 1, 0, 0, 0, 0, 0, 0, 21, 0, 0, 0, 0, 0, 0, 0])
        // RFB SetPixelFormat: little-endian 32-bit BGRX, 8 bits per color.
        data.append(contentsOf: [0, 0, 0, 0, 32, 24, 0, 1, 0, 255, 0, 255, 0, 255, 16, 8, 0, 0, 0, 0])
        let encodings: [Int32] = [0, -223, -224, 1105]
        data.append(contentsOf: [2, 0])
        data.append16(encodings.count)
        for encoding in encodings { data.append32(encoding) }
        return data
    }

    private func resized(_ next: DisplaySize, framebufferReset: Bool = false) async throws {
        if size != next {
            size = next
            canvas = nil
            dirty = false
        }
        if visible, let update = region.start(next, framebufferReset: framebufferReset) { try await wire.send(update) }
    }

    private func displayInfo() async throws {
        let body = try await wire.record(limit: 65535)
        guard body.count >= 20 else { throw ConnectorError("屏幕共享显示器信息不完整。") }
        let next = DisplaySize(width: body.u16(6), height: body.u16(8))
        if next != size, next.available { try await resized(next) }
    }

    private func framebufferUpdate() async throws {
        let header = try await wire.read(3)
        for _ in 0..<header.u16(1) {
            let rect = try await wire.read(12)
            let x = rect.u16(0), y = rect.u16(2), w = rect.u16(4), h = rect.u16(6)
            let encoding = Int32(bitPattern: rect.u32(8))
            if encoding == -224 { break }
            switch encoding {
            case -223: try await resized(DisplaySize(width: w, height: h), framebufferReset: true)
            case 1105: try await displayInfo()
            case 0: try await rawRectangle(x: x, y: y, w: w, h: h)
            default: throw ConnectorError("服务返回未请求的图像编码 \(encoding)。")
            }
        }
        if visible, dirty { await publish() }
    }

    private func rawRectangle(x: Int, y: Int, w: Int, h: Int) async throws {
        guard x + w <= size.width, y + h <= size.height else { throw ConnectorError("图像区域超出当前桌面。") }
        guard w > 0, h > 0 else { return }
        let batch = max(1, 256 * 1024 / (w * 4))
        for offset in stride(from: 0, to: h, by: batch) {
            let rows = min(batch, h - offset)
            let bytes = try await wire.read(rows * w * 4)
            if visible {
                if canvas == nil { canvas = PreviewCanvas(size) }
                canvas?.copy(bytes, x: x, y: y + offset, columns: w, rows: rows)
                dirty = true
            }
        }
    }

    private func publish() async {
        let deadline = lastFrame + .milliseconds(180)
        if ContinuousClock.now < deadline {
            if publishTask == nil {
                publishTask = Task {
                    do { try await Task.sleep(until: deadline, clock: .continuous) } catch { return }
                    await deliver()
                }
            }
        } else {
            publishTask?.cancel()
            await deliver()
        }
    }

    private func deliver() async {
        publishTask = nil
        guard visible, dirty, let image = canvas?.image() else { return }
        lastFrame = .now
        dirty = false
        await frame(image)
    }

    private func discard(_ count: Int, limit: Int) async throws {
        guard count <= limit else { throw ConnectorError("屏幕共享消息过长。") }
        var remaining = count
        while remaining > 0 {
            let chunk = min(remaining, 65536)
            _ = try await wire.read(chunk)
            remaining -= chunk
        }
    }
}
