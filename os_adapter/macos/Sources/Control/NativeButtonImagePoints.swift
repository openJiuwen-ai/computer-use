// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ImageIO

/// Window pixels suggest additional AX queries for a clipped button. Colour and
/// component membership never establish who will receive a mouse button event.
enum NativeButtonImagePoints {
    static func candidates(_ image: CGImage, window: CGRect, visible: CGRect) -> [CGPoint] {
        guard !visible.isEmpty, !window.isEmpty, window.contains(visible) else { return [] }
        let sx = CGFloat(image.width) / window.width, sy = CGFloat(image.height) / window.height
        let region = CGRect(x: (visible.minX - window.minX) * sx, y: (visible.minY - window.minY) * sy,
                            width: visible.width * sx, height: visible.height * sy).integral
            .intersection(CGRect(x: 0, y: 0, width: image.width, height: image.height))
        guard !region.isEmpty, let crop = image.cropping(to: region) else { return [] }
        // Bound CPU and memory independently of the window size. Keep small
        // features at native resolution whenever the crop fits the sample budget.
        let scale = min(1, sqrt(65536 / (region.width * region.height)))
        let width = max(1, Int(region.width * scale)), height = max(1, Int(region.height * scale))
        guard width >= 3, height >= 3,
            let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
                bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue),
            let data = context.data else { return [] }
        context.interpolationQuality = .none
        context.draw(crop, in: CGRect(x: 0, y: 0, width: width, height: height))
        let bytes = data.assumingMemoryBound(to: UInt8.self)
        func color(_ i: Int) -> UInt32 {
            UInt32(bytes[i * 4]) << 16 | UInt32(bytes[i * 4 + 1]) << 8 | UInt32(bytes[i * 4 + 2])
        }
        let count = width * height
        var histogram = [UInt32: Int]()
        for index in 0..<count { histogram[color(index), default: 0] += 1 }
        guard let background = histogram.max(by: {
            $0.value != $1.value ? $0.value < $1.value : $0.key < $1.key
        })?.key else { return [] }
        let bg = (Int(background >> 16), Int(background >> 8 & 255), Int(background & 255))
        var marked = (0..<count).map { i in
            max(abs(Int(bytes[i * 4]) - bg.0), abs(Int(bytes[i * 4 + 1]) - bg.1),
                abs(Int(bytes[i * 4 + 2]) - bg.2)) >= 4
        }
        var parts = [(area: Int, index: Int)]()
        for first in 0..<count where marked[first] {
            marked[first] = false
            var pixels = [first], next = 0, sumX = 0, sumY = 0, touchesEdge = false
            func append(_ index: Int) {
                if marked[index] { marked[index] = false; pixels.append(index) }
            }
            while next < pixels.count {
                let i = pixels[next], x = i % width, y = i / width
                next += 1
                sumX += x
                sumY += y
                touchesEdge = touchesEdge || x == 0 || y == 0 || x == width - 1 || y == height - 1
                if x > 0 { append(i - 1) }
                if x + 1 < width { append(i + 1) }
                if y > 0 { append(i - width) }
                if y + 1 < height { append(i + width) }
            }
            guard !touchesEdge, pixels.count >= 2 else { continue }
            let midX = Double(sumX) / Double(pixels.count), midY = Double(sumY) / Double(pixels.count)
            func distance(_ i: Int) -> Double {
                let dx = Double(i % width) - midX, dy = Double(i / width) - midY
                return dx * dx + dy * dy
            }
            if let nearest = pixels.min(by: { distance($0) < distance($1) }) {
                parts.append((pixels.count, nearest))
            }
        }
        return parts.sorted { $0.area != $1.area ? $0.area > $1.area : $0.index < $1.index }
            .prefix(8).map { part in
                let x = region.minX + (CGFloat(part.index % width) + 0.5) * region.width / CGFloat(width)
                let y = region.minY + (CGFloat(part.index / width) + 0.5) * region.height / CGFloat(height)
                return CGPoint(x: window.minX + x / sx, y: window.minY + y / sy)
            }.filter { visible.contains($0) }
    }

    @MainActor static func read(
        unit: NativeElementPointerUnit, geometry: NativeElementPointerUnit.Geometry, sharing: WindowSharing,
        check: @escaping @MainActor () throws -> Void
    ) async throws -> [CGPoint] {
        try check()
        let mapping = geometry.mapping
        // A failed hint cannot consume the remaining public operation budget.
        let until = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.8)
        do {
            return try await RequestDiagnostics.$deadline.withValue(until) {
                let screen = WindowCapture(sharing: sharing)
                let result = try await screen.captureWindow(unit.application, target: unit.window, nativeTarget: mapping,
                    maxDimension: 4096, maximumAttempts: 1, validateWindowScope: check,
                    validateDelivery: { _, validate in try validate(); try check() })
                try check()
                guard result.window.id == mapping.id, result.window.pid == mapping.pid,
                    result.window.frame == mapping.frame, let bytes = Data(base64Encoded: result.image.png),
                    let source = CGImageSourceCreateWithData(bytes as CFData, nil),
                    let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
                else { return [] }
                return candidates(image, window: mapping.frame, visible: geometry.visible)
            }
        } catch {
            if error is CancellationError { throw error }
            try RequestDiagnostics.checkCancellation()
            try sharing.checkAvailable()
            try check()
            return []
        }
    }

}
