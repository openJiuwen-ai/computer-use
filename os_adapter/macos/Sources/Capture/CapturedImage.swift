// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ImageIO
import UniformTypeIdentifiers

/// UTC milliseconds anchored once to the monotonic clock. All observation
/// intervals in a process remain ordered if the VM adjusts its wall clock.
struct CaptureClock: Sendable {
    private static let origin = CaptureClock()
    private let wall: TimeInterval
    private let uptime: TimeInterval

    init(wall: TimeInterval = Date().timeIntervalSince1970, uptime: TimeInterval = ProcessInfo.processInfo.systemUptime) {
        self.wall = wall
        self.uptime = uptime
    }

    func milliseconds(at tick: TimeInterval) -> Double { wall * 1000 + (tick - uptime) * 1000 }

    static func now() -> Double { origin.milliseconds(at: ProcessInfo.processInfo.systemUptime) }
}

struct CaptureInterval {
    let startedAt = CaptureClock.now()
    func observation() -> [String: Any] {
        ["id": UUID().uuidString, "startedAt": startedAt, "completedAt": CaptureClock.now()]
    }
}

/// Pixel identity and collection interval, independent of the current tree.
/// The native input mapping stays in the capture owner; metadata never reconstructs it.
struct CapturedImage: Sendable {
    typealias PixelSource = [String: any Sendable]
    enum Kind: String { case window, overview, desktop }
    /// Independent window-list and foreground-owner facts collected during the
    /// capture interval. Neither fact measures occlusion or client repaint.
    struct WindowState {
        let sampledAt: Double
        let onScreen: Bool?
        let ownerForeground: Bool?

        var protocolValue: [String: Any] {
            [
                "sampledAt": sampledAt, "onScreen": onScreen.map { $0 as Any } ?? NSNull(),
                "ownerForeground": ownerForeground.map { $0 as Any } ?? NSNull()
            ]
        }
    }
    let id = UUID().uuidString
    let png: String
    let windowFrame: String?
    let width: Int
    let height: Int
    let startedAt: Double
    let completedAt: Double
    let windowState: WindowState?
    let pixelSource: PixelSource?

    init(
        png: String, width: Int, height: Int, interval: CaptureInterval, windowState: WindowState? = nil,
        pixelSource: PixelSource? = nil, windowFrame: String? = nil
    ) {
        self.png = png
        self.windowFrame = windowFrame
        self.width = width
        self.height = height
        startedAt = interval.startedAt
        completedAt = CaptureClock.now()
        self.windowState = windowState
        self.pixelSource = pixelSource
    }

    static func encodePNG(
        _ image: CGImage, creationFailure: String = "cannot create PNG encoder",
        finalizationFailure: String = "PNG encoding failed",
        checkBeforeFinalize: () throws -> Void = RequestDiagnostics.checkCancellation
    ) throws -> String {
        let bytes = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(bytes, UTType.png.identifier as CFString, 1, nil)
        else { throw DriverError(creationFailure) }
        CGImageDestinationAddImage(destination, image, nil)
        try checkBeforeFinalize()
        guard CGImageDestinationFinalize(destination) else { throw DriverError(finalizationFailure) }
        try RequestDiagnostics.checkCancellation()
        let result = (bytes as Data).base64EncodedString()
        try RequestDiagnostics.checkCancellation()
        return result
    }

    func protocolValue(kind: Kind, scope: String, includePixelSource: Bool = false) -> [String: Any] {
        var result: [String: Any] = [
            "id": id, "kind": kind.rawValue, "scope": scope, "startedAt": startedAt, "completedAt": completedAt,
            "width": width, "height": height
        ]
        if let windowFrame { result["windowFrame"] = windowFrame }
        else { result["png"] = png }
        if kind == .window, let windowState { result["windowState"] = windowState.protocolValue }
        if includePixelSource, kind == .window, let pixelSource { result["pixelSource"] = pixelSource }
        return result
    }
}
