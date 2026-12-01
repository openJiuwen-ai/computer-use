// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Darwin

/// Coordinates this project's drivers for the same macOS user. This does not
/// lock out the human or other software, and never changes the desktop mode.
@MainActor final class DesktopLease {
    private var descriptor: Int32

    private init(_ descriptor: Int32) { self.descriptor = descriptor }

    static func coordinationPath(_ name: String) throws -> String {
        let size = confstr(_CS_DARWIN_USER_TEMP_DIR, nil, 0)
        guard size > 1 else { throw LeaseError("cannot resolve the user's native temporary directory") }
        var bytes = [CChar](repeating: 0, count: size)
        guard confstr(_CS_DARWIN_USER_TEMP_DIR, &bytes, size) == size else {
            throw LeaseError("native temporary directory changed")
        }
        let directory = String(decoding: bytes.dropLast().map { UInt8(bitPattern: $0) }, as: UTF8.self)
        return URL(fileURLWithPath: directory, isDirectory: true).appendingPathComponent(name)
            .path
    }

    static func openCoordinationFile(testPath: String?, create: Bool = true) throws -> Int32 {
        let path = try testPath ?? coordinationPath("computer-use-desktop-v3.lock")
        let fd = open(path, (create ? O_CREAT : 0) | O_RDWR | O_NOFOLLOW | O_CLOEXEC, S_IRUSR | S_IWUSR)
        guard fd >= 0 else { throw LeaseError("cannot open desktop coordination file: \(errno)") }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_uid == getuid(), (info.st_mode & S_IFMT) == S_IFREG, info.st_nlink == 1
        else {
            close(fd)
            throw LeaseError("desktop coordination file is not a private regular file owned by this user")
        }
        return fd
    }

    /// Chromium's application hit test can change a provider cache used by an
    /// ongoing pointer gesture. Skip this optional query whenever an SDK writer owns the desktop.
    static func tryAcquireForObservation(testPath: String? = nil) -> DesktopLease? {
        guard let fd = try? openCoordinationFile(testPath: testPath) else { return nil }
        guard flock(fd, LOCK_EX | LOCK_NB) == 0 else { close(fd); return nil }
        return DesktopLease(fd)
    }

    static func acquireForCleanup(until deadline: TimeInterval, testPath: String? = nil) async -> DesktopLease? {
        try? await acquire(testPath: testPath, until: deadline)
    }

    /// Nonblocking flock keeps AppKit and disconnect handling responsive. A
    /// cancelled waiter never becomes an input owner. Do not unlink the file:
    /// replacing its inode would split coordination between waiting drivers.
    static func acquire(testPath: String? = nil, until deadline: TimeInterval? = nil) async throws -> DesktopLease {
        let fd = try openCoordinationFile(testPath: testPath)
        var transferred = false
        defer { if !transferred { close(fd) } }
        while true {
            try Task.checkCancellation()
            if let deadline, ProcessInfo.processInfo.systemUptime >= deadline { throw RequestDeadlineExceeded() }
            if flock(fd, LOCK_EX | LOCK_NB) == 0 {
                do { try Task.checkCancellation() } catch {
                    _ = flock(fd, LOCK_UN)
                    throw error
                }
                transferred = true
                return DesktopLease(fd)
            }
            guard errno == EWOULDBLOCK || errno == EAGAIN || errno == EINTR else {
                throw LeaseError("cannot acquire desktop coordination: \(errno)")
            }
            let delay = deadline.map { min(0.02, max(0, $0 - ProcessInfo.processInfo.systemUptime)) } ?? 0.02
            try await Task.sleep(for: .seconds(delay))
        }
    }

    func release() {
        guard descriptor >= 0 else { return }
        _ = flock(descriptor, LOCK_UN)
        close(descriptor)
        descriptor = -1
    }

    deinit { if descriptor >= 0 { close(descriptor) } }
}

struct LeaseError: Error, CustomStringConvertible {
    let description: String
    init(_ message: String) { description = message }
}
