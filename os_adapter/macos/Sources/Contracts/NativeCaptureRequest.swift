// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Explicit capture scopes; a session discovery binding never becomes a
/// window or desktop input target by interpreting missing identities.
struct NativeCaptureRequest {
    enum Kind: String { case window, desktop }
    let operation: String
    let target: [String: Any]
    let kind: Kind
    let maxDimension: Int
    let retainedCaptures: Set<String>?
    let visualText: Bool
    let visualTextConfidence: Bool
    let pixelSource: Bool
    let confirmRetainedWindow: Bool
    let windowFrame: String?

    init(_ raw: Any?) throws {
        var keys: Set<String> = ["operation", "target", "kind", "maxDimension"]
        if (raw as? [String: Any])?["retainedCaptures"] != nil { keys.insert("retainedCaptures") }
        if (raw as? [String: Any])?["visualText"] != nil { keys.insert("visualText") }
        if (raw as? [String: Any])?["visualTextConfidence"] != nil { keys.insert("visualTextConfidence") }
        if (raw as? [String: Any])?["pixelSource"] != nil { keys.insert("pixelSource") }
        if (raw as? [String: Any])?["confirmRetainedWindow"] != nil { keys.insert("confirmRetainedWindow") }
        if (raw as? [String: Any])?["windowFrame"] != nil { keys.insert("windowFrame") }
        let p = try object(raw, keys: keys)
        if let value = p["visualText"] {
            visualText = try boolean(value, label: "visualText")
        } else {
            visualText = false
        }
        visualTextConfidence = try p["visualTextConfidence"].map {
            try boolean($0, label: "visualTextConfidence")
        } ?? false
        if let values = p["retainedCaptures"] {
            guard let values = values as? [Any] else {
                throw DriverError("retainedCaptures must be an array of image references", code: .invalidRequest)
            }
            retainedCaptures = Set(try values.map { try string($0, label: "retainedCaptures") })
        } else {
            retainedCaptures = nil
        }
        operation = try string(p["operation"], label: "operation")
        guard let kind = Kind(rawValue: try string(p["kind"], label: "capture.kind")) else {
            throw DriverError("unsupported capture kind", code: .invalidRequest)
        }
        self.kind = kind
        pixelSource = try p["pixelSource"].map { try boolean($0, label: "pixelSource") } ?? false
        if pixelSource, kind != .window {
            throw DriverError("pixel source requires a window capture", code: .invalidRequest)
        }
        confirmRetainedWindow = try p["confirmRetainedWindow"].map {
            try boolean($0, label: "confirmRetainedWindow")
        } ?? false
        if confirmRetainedWindow, kind != .window {
            throw DriverError("retained-window confirmation requires a window capture", code: .invalidRequest)
        }
        target = try NativeTarget(p["target"]).wire
        guard target["node"] is NSNull, target["capture"] is NSNull else {
            throw DriverError("capture needs a read scope, not an element or old image", code: .invalidRequest)
        }
        for key in ["instance", "rootWindow", "surface"] {
            if kind == .desktop {
                guard target[key] is NSNull else {
                    throw DriverError("desktop capture needs a session read scope", code: .invalidRequest)
                }
            } else {
                _ = try string(target[key], label: key)
            }
        }
        let dimension = try number(p["maxDimension"], label: "maxDimension")
        guard (1...4096).contains(dimension), dimension.rounded() == dimension else {
            throw DriverError("capture maxDimension must be an integer in 1...4096", code: .invalidRequest)
        }
        maxDimension = Int(dimension)
        windowFrame = try p["windowFrame"].map { try string($0, label: "windowFrame") }
        if let windowFrame {
            guard !visualText, kind == .window, maxDimension <= 2048, WindowFrameTransfer.valid(windowFrame)
            else { throw DriverError("invalid local frame request", code: .invalidRequest) }
        }
    }
}
