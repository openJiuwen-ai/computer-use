// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import Foundation
import FrameRingBridge

/// The capture service owns the pixels. Only the requesting driver owns this
/// reader's authorization. An already mapped ring can outlive either connection.
@MainActor final class FrameReaderValidity {
    final class Page {
        private let bytes: UnsafeMutableRawPointer
        private var valid = true
        let name: String
        let fd: Int32
        var connection: CaptureWire?

        init() throws {
            let id = "cuv" + UUID().uuidString.replacingOccurrences(of: "-", with: "").prefix(24)
            let page = try NativeFrameRing.open(name: String(id), size: 8)
            name = String(id)
            fd = page.fd
            bytes = page.mapping
            bytes.storeBytes(of: UInt32(1), as: UInt32.self)
            bytes.storeBytes(of: getpid(), toByteOffset: 4, as: pid_t.self)
            CUFrameRingFence()
        }

        func invalidate() {
            guard valid else { return }
            valid = false
            // Unlink alone would leave existing readers able to use the old mapping.
            bytes.storeBytes(of: UInt8(0), as: UInt8.self)
            CUFrameRingFence()
            shm_unlink("/" + name)
            munmap(bytes, 8)
            Darwin.close(fd)
        }

        deinit { invalidate() }
    }

    private var pages = [String: Page]()

    subscript(_ token: String) -> Page? { pages[token] }

    func reserve(_ token: String) throws -> Page {
        guard !token.isEmpty, pages[token] == nil else {
            throw DriverError("invalid frame subscription name", code: .invalidRequest)
        }
        let page = try Page()
        pages[token] = page
        return page
    }

    func release(_ token: String) {
        pages.removeValue(forKey: token)?.invalidate()
    }

    func disconnected() {
        for (token, page) in pages where page.connection != nil { release(token) }
    }

    /// Return only the wire on which the driver still holds remote leases.
    func releaseAll() -> CaptureWire? {
        let wire = pages.values.lazy.compactMap(\.connection).first
        for page in pages.values { page.invalidate() }
        pages.removeAll()
        return wire
    }
}
