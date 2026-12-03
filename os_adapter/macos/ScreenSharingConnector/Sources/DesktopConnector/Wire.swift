// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import Foundation
import Network

extension Data {
    func u16(_ index: Int) -> Int { Int(self[startIndex + index]) << 8 | Int(self[startIndex + index + 1]) }
    func u32(_ index: Int) -> UInt32 { UInt32(u16(index)) << 16 | UInt32(u16(index + 2)) }
    mutating func append16(_ n: Int) {
        append(UInt8(truncatingIfNeeded: n >> 8))
        append(UInt8(truncatingIfNeeded: n))
    }
    mutating func append32(_ n: Int32) {
        append16(Int(n >> 16))
        append16(Int(n))
    }
}

final class Wire {
    private let connection: NWConnection
    private let queue = DispatchQueue(label: "org.openjiuwen.ScreenSharingConnector.network")

    init() {
        let tcp = NWProtocolTCP.Options()
        tcp.noDelay = true
        connection = NWConnection(host: "127.0.0.1", port: 5900, using: NWParameters(tls: nil, tcp: tcp))
    }

    func start() { connection.start(queue: queue) }
    func close() { connection.cancel() }

    func read(_ count: Int) async throws -> Data {
        var result = Data()
        while result.count < count {
            let remaining = count - result.count
            let part: Data = try await withCheckedThrowingContinuation { continuation in
                connection.receive(minimumIncompleteLength: remaining, maximumLength: remaining) { data, _, _, error in
                    if let error {
                        continuation.resume(throwing: error)
                    } else if let data, !data.isEmpty {
                        continuation.resume(returning: data)
                    } else {
                        continuation.resume(throwing: ConnectorError("屏幕共享连接已关闭。"))
                    }
                }
            }
            result.append(part)
        }
        return result
    }

    func send(_ data: Data) async throws {
        try await withCheckedThrowingContinuation { (cont: CheckedContinuation<Void, Error>) in
            connection.send(
                content: data,
                completion: .contentProcessed { error in
                    if let error { cont.resume(throwing: error) } else { cont.resume() }
                })
        }
    }

    func record(limit: Int) async throws -> Data {
        let length = try await read(2).u16(0)
        guard length <= limit else { throw ConnectorError("屏幕共享返回了过长的协商消息。") }
        return try await read(length)
    }

    // ARD type 30 authenticates the user to the server. On loopback, independently bind
    // the *connected* peer to Apple's system daemon before sending the login block.
    func verifySystemPeer() throws {
        guard case let .hostPort(_, port)? = connection.currentPath?.localEndpoint else {
            throw ConnectorError("无法获取已连接套接字的本机端口。")
        }
        let task = Process(), output = Pipe()
        task.executableURL = URL(fileURLWithPath: "/usr/sbin/netstat")
        task.arguments = ["-anv", "-p", "tcp"]
        task.standardOutput = output
        task.standardError = FileHandle.nullDevice
        var environment = ProcessInfo.processInfo.environment
        environment["LC_ALL"] = "C"
        task.environment = environment
        try task.run()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        let peer = "127.0.0.1.\(port.rawValue)"
        for line in String(decoding: data, as: UTF8.self).split(separator: "\n") {
            let fields = line.split(whereSeparator: \.isWhitespace)
            guard fields.count > 10, fields[0] == "tcp4", fields[3] == "127.0.0.1.5900", fields[4] == peer,
                fields[5] == "ESTABLISHED", let pid = Int32(fields[10].split(separator: ":").last ?? "")
            else { continue }
            var path = [CChar](repeating: 0, count: 4 * Int(MAXPATHLEN))
            if proc_pidpath(pid, &path, UInt32(path.count)) > 0,
                String(cString: path)
                    == "/System/Library/CoreServices/RemoteManagement/screensharingd.bundle/Contents/MacOS/screensharingd"
            {
                return
            }
        }
        throw ConnectorError("无法确认连接的对端是本机的 Apple 屏幕共享服务。")
    }
}
