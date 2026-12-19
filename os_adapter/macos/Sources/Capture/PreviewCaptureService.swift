// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Network

/// One connection owns one preview subscription. Its JPEG output goes directly to that viewer's socket.
@MainActor final class PreviewCaptureService {
    private let sharing: WindowSharing
    private let lifetimes = PreviewStreamLifetimes()
    private var stream: WindowPreviewStream?
    private var generation = 0

    init(sharing: WindowSharing) {
        self.sharing = sharing
        sharing.onPreviewStreamEnded = { [weak self] source in self?.stream?.sourceEnded(source) }
    }

    func call(_ method: String, _ params: [String: Any]) async throws -> [String: Any] {
        guard let next = params["generation"] as? Int, next > 0 else { throw DriverError("invalid preview generation") }
        guard next > generation else { return [:] }
        generation = next
        stop(clearing: params["clearing"] as? Bool == true)
        if method == "preview.stop" { return [:] }
        guard method == "preview.start", let pid = params["pid"] as? pid_t,
              let process = NativeProcessIdentity.read(pid), process.incarnation == params["incarnation"] as? String,
              process.executable == params["executable"] as? String,
              let appPID = params["applicationPID"] as? pid_t, let application = NativeProcessIdentity.read(appPID),
              application.incarnation == params["applicationStart"] as? String,
              let owner = NSRunningApplication(processIdentifier: appPID), !owner.isTerminated,
              let number = params["port"] as? UInt16, let port = NWEndpoint.Port(rawValue: number),
              let key = params["key"] as? String, key.count == 48, key.allSatisfy(\.isHexDigit),
              let size = params["maxDimension"] as? Int, (1...1600).contains(size),
              let name = params["name"] as? String
        else { throw DriverError("invalid preview subscription or target") }
        let window = params["window"] as? CGWindowID
        guard params["window"] == nil || window != nil, window != nil || application == process
        else { throw DriverError("invalid preview window scope") }
        let current = WindowPreviewStream(maxDimension: String(size), lifetimes: lifetimes)
        stream = current
        current.start(owner, process: process, window: window, port: port, key: key, name: name, sharing: sharing)
        return [:]
    }

    func stop(clearing: Bool) {
        stream?.stop(clearing: clearing)
        stream = nil
    }

    @discardableResult func close() async -> Bool {
        stop(clearing: true)
        sharing.onPreviewStreamEnded = nil
        return await lifetimes.finish()
    }
}
