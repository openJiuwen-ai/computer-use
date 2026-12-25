// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Owned by a single authorised producer. No image can outlive its producer through this cache.
@MainActor final class FrameRendering {
    private struct Spec: Hashable {
        let jpeg: Bool
        let width: Int
        let height: Int
        let budget: Int

        init(_ image: CGImage, _ params: [String: Any]) throws {
            guard let format = params["format"] as? String, ["jpeg", "png"].contains(format),
                  let w = params["maxWidth"] as? Int, w > 0, let h = params["maxHeight"] as? Int, h > 0,
                  let limit = params["maxBytes"] as? Int, limit > 0
            else { throw DriverError("invalid frame output specification", code: .invalidRequest) }
            jpeg = format == "jpeg"
            width = min(image.width, w)
            height = min(image.height, h)
            budget = limit
        }
    }

    private struct Result {
        let data: String
        let width: Int
        let height: Int

        func reply(cached: Bool) -> [String: Any] {
            ["image": data, "width": width, "height": height, "cached": cached]
        }
    }

    private var current: UInt64?
    private var entries: [Spec: Result] = [:]
    private var retained = 0

    func render(_ image: CGImage, sequence: UInt64, params: [String: Any]) throws -> [String: Any] {
        let spec = try Spec(image, params)
        // An earlier screenshot can finish its sharing checks after another
        // reader has already rendered a newer frame.
        if let current, sequence < current { return try Self.fit(image, spec).reply(cached: false) }
        if current != sequence {
            current = sequence
            entries.removeAll()
            retained = 0
        }
        if let hit = entries[spec] { return hit.reply(cached: true) }
        let output = try Self.fit(image, spec)
        let cost = output.data.utf8.count
        if cost <= 16 * 1024 * 1024 {
            if entries.count >= 8 || retained + cost > 16 * 1024 * 1024 {
                entries.removeAll()
                retained = 0
            }
            entries[spec] = output
            retained += cost
        }
        return output.reply(cached: false)
    }

    private static func fit(_ image: CGImage, _ spec: Spec) throws -> Result {
        var scale = min(Double(spec.width) / Double(image.width), Double(spec.height) / Double(image.height))
        while true {
            try RequestDiagnostics.checkCancellation()
            let width = max(1, Int((Double(image.width) * scale).rounded()))
            let height = max(1, Int((Double(image.height) * scale).rounded()))
            let scaled = try resize(image, width: width, height: height, jpeg: spec.jpeg)
            var byteCount = 0
            for quality in spec.jpeg ? [0.88, 0.68] : [1.0] {
                let bytes = NSMutableData()
                let type = spec.jpeg ? UTType.jpeg : UTType.png
                guard let destination = CGImageDestinationCreateWithData(bytes, type.identifier as CFString, 1, nil)
                else { throw DriverError("cannot create frame image encoder") }
                let options = [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary
                CGImageDestinationAddImage(destination, scaled, spec.jpeg ? options : nil)
                guard CGImageDestinationFinalize(destination) else { throw DriverError("frame encoding failed") }
                byteCount = bytes.length
                if byteCount <= spec.budget {
                    return Result(data: (bytes as Data).base64EncodedString(), width: width, height: height)
                }
            }
            guard max(width, height) > 1 else { throw DriverError("frame exceeds output byte limit") }
            scale *= min(0.9, sqrt(0.95 * Double(spec.budget) / Double(byteCount)))
        }
    }

    private static func resize(_ source: CGImage, width: Int, height: Int, jpeg: Bool) throws -> CGImage {
        if !jpeg, width == source.width, height == source.height { return source }
        let alpha: CGImageAlphaInfo = jpeg ? .noneSkipLast : .premultipliedLast
        guard let space = CGColorSpace(name: CGColorSpace.sRGB),
              let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
                                      bytesPerRow: 0, space: space, bitmapInfo: alpha.rawValue)
        else { throw DriverError("cannot create frame image context") }
        let bounds = CGRect(x: 0, y: 0, width: width, height: height)
        if jpeg {
            context.setFillColor(gray: 1, alpha: 1)
            context.fill(bounds)
        }
        context.interpolationQuality = .high
        context.draw(source, in: bounds)
        guard let result = context.makeImage() else { throw DriverError("cannot resize frame") }
        return result
    }
}

/// An immutable screenshot retains its exact sequence while the sharing/UI
/// checks finish. One-shot and picker images do not enter the stream cache.
struct WindowPixels: Sendable {
    struct StreamTiming: Sendable {
        let generation: String
        var capturedNs: Int64 = 0
        var confirmedNs: Int64 = 0
        var capturedMonotonicNs: UInt64 = 0
        var confirmedMonotonicNs: UInt64 = 0
    }

    let image: CGImage
    let sequence: UInt64
    private let rendering: FrameRendering?
    private let timing: StreamTiming?

    init(_ image: CGImage, sequence: UInt64 = 0, rendering: FrameRendering? = nil, timing: StreamTiming? = nil) {
        self.image = image
        self.sequence = sequence
        self.rendering = rendering
        self.timing = timing
    }

    func pixelSource(_ mapping: WindowGeometry.WindowMapping) -> CapturedImage.PixelSource {
        guard let timing else {
            return ["kind": "native", "pid": Int(mapping.pid), "windowId": Int(mapping.id)]
        }
        // Preserve nanoseconds through JSON consumers with a 53-bit integer limit.
        return [
            "kind": "stream", "pid": Int(mapping.pid), "windowId": Int(mapping.id),
            "frameId": "\(timing.generation):\(sequence)",
            "capturedNs": String(timing.capturedNs), "confirmedNs": String(timing.confirmedNs),
            "capturedMonotonicNs": String(timing.capturedMonotonicNs),
            "confirmedMonotonicNs": String(timing.confirmedMonotonicNs)
        ]
    }

    @MainActor func encodePNG() throws -> String {
        guard let rendering else { return try CapturedImage.encodePNG(image) }
        let result = try rendering.render(image, sequence: sequence, params: [
            "format": "png", "maxWidth": image.width, "maxHeight": image.height, "maxBytes": Int.max
        ])
        guard let png = result["image"] as? String, result["width"] as? Int == image.width,
              result["height"] as? Int == image.height else {
            throw DriverError("unexpected live screenshot dimensions")
        }
        diagnose(["kind": "window_capture_png", "cached": result["cached"] as? Bool == true])
        return png
    }
}
