// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import CoreGraphics
import Foundation

/// Sample large Retina rectangles directly into a window-sized BGRA bitmap.
struct PreviewCanvas {
    let size: DisplaySize
    let step: Int
    let width: Int
    let height: Int
    private(set) var pixels: Data

    init(_ size: DisplaySize) {
        self.size = size
        step = max(1, (size.width + 1439) / 1440, (size.height + 899) / 900)
        width = (size.width + step - 1) / step
        height = (size.height + step - 1) / step
        pixels = Data(count: width * height * 4)
    }

    mutating func copy(_ bytes: Data, x: Int, y: Int, columns: Int, rows: Int) {
        let stride = step, targetWidth = width
        pixels.withUnsafeMutableBytes { target in
            bytes.withUnsafeBytes { source in
                let dst = target.bindMemory(to: UInt32.self)
                let src = source.bindMemory(to: UInt8.self)
                for row in Swift.stride(from: (y + stride - 1) / stride * stride, to: y + rows, by: stride) {
                    let firstX = (x + stride - 1) / stride * stride
                    var to = row / stride * targetWidth + firstX / stride
                    var from = ((row - y) * columns + firstX - x) * 4
                    for _ in Swift.stride(from: firstX, to: x + columns, by: stride) {
                        dst[to] =
                            0xff000000 | UInt32(src[from + 2]) << 16 | UInt32(src[from + 1]) << 8 | UInt32(src[from])
                        to += 1
                        from += stride * 4
                    }
                }
            }
        }
    }

    func image() -> CGImage? {
        guard let provider = CGDataProvider(data: pixels as CFData) else { return nil }
        let flags = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        return CGImage(
            width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGBitmapInfo(rawValue: flags), provider: provider,
            decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }
}
