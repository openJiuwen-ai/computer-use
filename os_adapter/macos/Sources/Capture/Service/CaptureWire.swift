// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import Foundation

/// One socket per driver. A slow reader can only block its own output queue.
final class CaptureWire: @unchecked Sendable {
    private static let maximum = 64 * 1024 * 1024
    private let fd: Int32
    private let writer = DispatchQueue(label: "computer-use.media.write", qos: .userInitiated)
    private let queueLimit: Int
    private let lock = NSLock()
    private var queuedBytes = 0

    init(_ fd: Int32, queueLimit: Int = 128 * 1024 * 1024) {
        self.fd = fd
        self.queueLimit = queueLimit
        var yes: Int32 = 1
        _ = setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout.size(ofValue: yes)))
        _ = fcntl(fd, F_SETFD, FD_CLOEXEC)
    }

    deinit { Darwin.close(fd) }

    func stop() { _ = Darwin.shutdown(fd, SHUT_RDWR) }

    func send(_ data: Data) {
        let size = data.count + MemoryLayout<UInt32>.size
        guard !data.isEmpty, data.count <= Self.maximum, lock.withLock({
            guard size <= queueLimit - queuedBytes else { return false }
            queuedBytes += size
            return true
        }) else { stop(); return }
        writer.async { [self] in
            defer { lock.withLock { queuedBytes -= size } }
            var length = UInt32(data.count).bigEndian
            guard withUnsafeBytes(of: &length, { writeAll($0) }),
                  data.withUnsafeBytes({ writeAll($0) }) else { stop(); return }
        }
    }

    private func writeAll(_ bytes: UnsafeRawBufferPointer) -> Bool {
        guard let base = bytes.baseAddress else { return bytes.isEmpty }
        var offset = 0
        while offset < bytes.count {
            let n = Darwin.write(fd, base.advanced(by: offset), bytes.count - offset)
            if n < 0 && errno == EINTR { continue }
            guard n > 0 else { return false }
            offset += n
        }
        return true
    }

    private func readAll(_ bytes: UnsafeMutableRawBufferPointer) -> Bool {
        guard let base = bytes.baseAddress else { return bytes.isEmpty }
        var offset = 0
        while offset < bytes.count {
            let n = Darwin.read(fd, base.advanced(by: offset), bytes.count - offset)
            if n < 0 && errno == EINTR { continue }
            guard n > 0 else { return false }
            offset += n
        }
        return true
    }

    func start(_ receive: @escaping @MainActor @Sendable (Data) -> Void,
               disconnected: @escaping @MainActor @Sendable () -> Void) {
        DispatchQueue.global(qos: .userInitiated).async { [self] in
            while true {
                var length: UInt32 = 0
                guard withUnsafeMutableBytes(of: &length, { readAll($0) }) else { break }
                let size = Int(UInt32(bigEndian: length))
                guard size > 0, size <= Self.maximum else { break }
                var data = Data(count: size)
                guard data.withUnsafeMutableBytes({ readAll($0) }) else { break }
                let frame = data
                DispatchQueue.main.sync { receive(frame) }
            }
            stop()
            DispatchQueue.main.async { disconnected() }
        }
    }
}

enum CaptureServiceFailure {
    static func encode(_ error: Error) -> [String: Any] {
        let ns = error as NSError
        var result: [String: Any] = ["message": String(describing: error), "domain": ns.domain, "number": ns.code]
        switch error {
        case let e as DriverError:
            result["code"] = e.code.rawValue
            result["access"] = e.captureAccessUnavailable
            result["next"] = e.next
            result["effect"] = e.effect?.rawValue
        case is WindowCapturePending: result["type"] = "pending"
        case is WindowCaptureRefused: result["type"] = "refused"
        case is ObservationBudgetExceeded: result["type"] = "budget"
        case is RequestDeadlineExceeded: result["type"] = "deadline"
        case is CancellationError: result["type"] = "cancel"
        case let e as ClassifiedFailure: result["code"] = e.code.rawValue
        default: break
        }
        return result
    }

    static func decode(_ value: [String: Any]) -> Error {
        let detail = value["message"] as? String ?? "capture service disconnected"
        switch value["type"] as? String {
        case "pending": return WindowCapturePending(description: detail)
        case "refused": return WindowCaptureRefused(description: detail)
        case "budget": return ObservationBudgetExceeded()
        case "deadline": return RequestDeadlineExceeded()
        case "cancel": return CancellationError()
        default: break
        }
        if let code = value["code"] as? String, let failure = FailureCode(rawValue: code) {
            return DriverError(detail, code: failure, effect: (value["effect"] as? String).flatMap(FailureEffect.init),
                               next: value["next"] as? String, captureAccessUnavailable: value["access"] as? Bool == true)
        }
        return NSError(domain: value["domain"] as? String ?? "ComputerUseCapture", code: value["number"] as? Int ?? -1,
                       userInfo: [NSLocalizedDescriptionKey: detail])
    }
}
