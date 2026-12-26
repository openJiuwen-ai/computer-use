// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Accelerate
import CoreGraphics
import Darwin
import Foundation

/// One immutable, tightly packed sRGB frame. The SDK copies the frame before
/// sending its next request. Only the producer can create or unlink the object.
final class WindowFrameTransfer {
    private var current: String?

    static func valid(_ name: String) -> Bool {
        name.utf8.count == 19 && name.hasPrefix("cua")
            && name.utf8.dropFirst(3).allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    func close() {
        if let current { shm_unlink(current) }
        current = nil
    }

    deinit { close() }

    func publish(_ image: CGImage, name: String) -> Bool {
        guard Self.valid(name), current != "/" + name, max(image.width, image.height) <= 2048 else { return false }
        let width = image.width, height = image.height
        let stride = width * 4, size = 64 + stride * height
        close()
        guard let storage = try? NativeFrameRing.open(name: name, size: size) else { return false }
        defer {
            munmap(storage.mapping, size)
            Darwin.close(storage.fd)
            if current == nil { shm_unlink(storage.name) }
        }
        guard Self.write(image, to: storage.mapping) else { return false }
        current = storage.name
        return true
    }

    private static func write(_ image: CGImage, to mapping: UnsafeMutableRawPointer) -> Bool {
        let width = image.width, height = image.height
        let stride = width * 4
        // Darwin can page-align the mapping length. Match the requested
        // shape independently, leaving the first pixel cache-line aligned.
        mapping.storeBytes(of: UInt32(width).littleEndian, as: UInt32.self)
        mapping.storeBytes(of: UInt32(height).littleEndian, toByteOffset: 4, as: UInt32.self)
        let pixels = mapping.advanced(by: 64)
        guard let space = CGColorSpace(name: CGColorSpace.sRGB),
            let context = CGContext(
                data: pixels, width: width, height: height, bitsPerComponent: 8, bytesPerRow: stride, space: space,
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { return false }
        context.setBlendMode(.copy)
        context.interpolationQuality = .none
        context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        // Check the alpha in the actual output. Do not run a second
        // window-sized CoreGraphics render just to find a visible pixel.
        let bytes = pixels.assumingMemoryBound(to: UInt8.self)
        guard Swift.stride(from: 3, to: height * stride, by: 4).contains(where: { bytes[$0] != 0 }) else {
            return false
        }
        // PNG carries straight alpha. Preserve translucent window corners.
        var source = vImage_Buffer(
            data: pixels, height: vImagePixelCount(height), width: vImagePixelCount(width), rowBytes: stride)
        var output = source
        guard vImageUnpremultiplyData_RGBA8888(&source, &output, vImage_Flags(kvImageNoFlags)) == kvImageNoError else {
            return false
        }
        return true
    }
}
