// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CryptoKit
import Darwin
import Foundation
import Security

/// The SCK client identity and TCC responsibility must both match. Comparing a
/// claimed PID, a socket pathname or just the user's uid would lend the
/// service's screen-recording permission to another host.
@MainActor struct CaptureEndpoint {
    let directory: URL
    let executable: URL
    private let responsibility: String
    private let codeHash: Data
    var socketPath: String { directory.appendingPathComponent("s").path }

    private static func responsible(_ pid: pid_t) throws -> String {
        typealias Query = @convention(c) (pid_t) -> pid_t
        guard let function = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "responsibility_get_pid_responsible_for_pid"),
              let identity = NativeProcessIdentity.read(unsafeBitCast(function, to: Query.self)(pid))
        else { throw DriverError("cannot establish screen capture host identity", code: .desktopUnavailable) }
        // Two builds can successively occupy the same application path while
        // the older host is still alive. Keep their capture authority separate.
        var host: SecCode?
        let attrs = [kSecGuestAttributePid as String: NSNumber(value: identity.pid)] as CFDictionary
        let status = SecCodeCopyGuestWithAttributes(nil, attrs, [], &host)
        let build = status == errSecSuccess ? try? digest(host) : nil
        guard NativeProcessIdentity.read(identity.pid) == identity else {
            throw DriverError("screen capture host changed during startup", code: .desktopUnavailable)
        }
        let scope = build?.base64EncodedString() ?? "\(identity.pid):\(identity.incarnation)"
        return identity.executable + "\0" + scope
    }

    private static func digest(_ code: SecCode?) throws -> Data {
        var disk: SecStaticCode?
        var info: CFDictionary?
        guard let code, SecCodeCopyStaticCode(code, [], &disk) == errSecSuccess, let disk,
              SecCodeCopySigningInformation(disk, [], &info) == errSecSuccess,
              let hash = (info as? [String: Any])?[kSecCodeInfoUnique as String] as? Data
        else { throw DriverError("cannot establish capture peer code identity", code: .desktopUnavailable) }
        return hash
    }

    init() throws {
        guard let origin = NativeProcessIdentity.read(getpid())?.executable else { throw POSIXError(.ESRCH) }
        executable = URL(fileURLWithPath: origin).resolvingSymlinksInPath()
        var thisCode: SecCode?
        SecCodeCopySelf([], &thisCode)
        codeHash = try Self.digest(thisCode)
        responsibility = try Self.responsible(getpid())
        var session = SecuritySessionId()
        var attributes = SessionAttributeBits()
        guard SessionGetInfo(callerSecuritySession, &session, &attributes) == errSecSuccess else {
            throw DriverError("cannot resolve the graphical login session", code: .desktopUnavailable)
        }
        // Concurrent installations and updates must discover their own compatible service.
        let key = [String(session), responsibility, executable.path, codeHash.base64EncodedString()].joined(separator: "\0")
        let digest = SHA256.hash(data: Data(key.utf8))
        let label = digest.prefix(12).map { String(format: "%02x", $0) }.joined()
        let dir = try DesktopLease.coordinationPath("computer-use-media-" + label)
        guard mkdir(dir, 0o700) == 0 || errno == EEXIST else { throw POSIXError(.EACCES) }
        var st = stat()
        guard lstat(dir, &st) == 0, st.st_uid == geteuid(), (st.st_mode & S_IFMT) == S_IFDIR,
              st.st_mode & 0o077 == 0 else { throw POSIXError(.EACCES) }
        directory = URL(fileURLWithPath: dir, isDirectory: true).resolvingSymlinksInPath()
    }

    func authenticate(_ fd: Int32) throws {
        var uid = uid_t(), gid = gid_t(), token = audit_token_t()
        var size = socklen_t(MemoryLayout.size(ofValue: token))
        guard getpeereid(fd, &uid, &gid) == 0, uid == geteuid() else { throw POSIXError(.EACCES) }
        guard getsockopt(fd, 0, LOCAL_PEERTOKEN, &token, &size) == 0, size == MemoryLayout.size(ofValue: token)
        else { throw DriverError("capture socket did not identify its peer (errno \(errno))", code: .desktopUnavailable) }
        var buffer = [UInt8](repeating: 0, count: 4 * Int(MAXPATHLEN))
        let count = proc_pidpath_audittoken(&token, &buffer, UInt32(buffer.count))
        guard count > 0 else { throw DriverError("capture peer exited before authentication", code: .desktopUnavailable) }
        let path = String(decoding: buffer.prefix(while: { $0 != 0 }), as: UTF8.self)
        let peerURL = URL(fileURLWithPath: path).resolvingSymlinksInPath()
        guard peerURL == executable else {
            throw DriverError("capture peer belongs to a different driver installation", code: .desktopUnavailable)
        }
        var peer: SecCode?
        let attrs = [kSecGuestAttributeAudit as String: withUnsafeBytes(of: token) { Data($0) }] as CFDictionary
        let status = SecCodeCopyGuestWithAttributes(nil, attrs, [], &peer)
        guard status == errSecSuccess, try Self.digest(peer) == codeHash else {
            throw DriverError("capture peer build differs (signature status \(status))",
                              code: .desktopUnavailable)
        }
        if try Self.responsible(pid_t(token.val.5)) != responsibility {
            throw DriverError("capture peer belongs to a different permission host", code: .desktopUnavailable)
        }
    }

    private func withAddress<T>(_ body: (UnsafePointer<sockaddr>, socklen_t) -> T) throws -> T {
        var address = sockaddr_un()
        let bytes = socketPath.utf8CString
        guard bytes.count <= MemoryLayout.size(ofValue: address.sun_path) else { throw POSIXError(.ENAMETOOLONG) }
        address.sun_family = sa_family_t(AF_UNIX)
        address.sun_len = UInt8(MemoryLayout<sockaddr_un>.size)
        withUnsafeMutableBytes(of: &address.sun_path) { target in bytes.withUnsafeBytes { target.copyMemory(from: $0) } }
        let length = socklen_t(address.sun_len)
        return withUnsafePointer(to: &address) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { body($0, length) } }
    }

    func connect() throws -> Int32? {
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { throw POSIXError(.EMFILE) }
        var transferred = false
        defer { if !transferred { close(fd) } }
        guard try withAddress({ Darwin.connect(fd, $0, $1) }) == 0 else {
            if errno == ENOENT || errno == ECONNREFUSED { return nil }
            throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
        }
        try authenticate(fd)
        transferred = true
        return fd
    }

    func lock(_ name: String) throws -> Int32? {
        let fd = try DesktopLease.openCoordinationFile(testPath: directory.appendingPathComponent(name).path)
        guard flock(fd, LOCK_EX | LOCK_NB) == 0 else {
            let error = errno
            close(fd)
            if error == EWOULDBLOCK { return nil }
            throw POSIXError(POSIXErrorCode(rawValue: error) ?? .EIO)
        }
        return fd
    }

    func listen() throws -> Int32 {
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { throw POSIXError(.EMFILE) }
        do {
            _ = unlink(socketPath)
            guard try withAddress({ bind(fd, $0, $1) }) == 0, Darwin.listen(fd, 32) == 0 else {
                throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
            }
            return fd
        } catch { close(fd); throw error }
    }

    func launch() throws -> Process {
        let process = Process()
        process.executableURL = executable
        process.arguments = ["--capture-service"]
        var environment = ProcessInfo.processInfo.environment
        environment.removeValue(forKey: NativeDesktopDecoration.hostWindowKey)
        process.environment = environment
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        try process.run()
        return process
    }
}
