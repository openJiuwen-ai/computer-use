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
        guard task.terminationStatus == 0 else { throw ConnectorError("netstat 未能读取已连接的 TCP 套接字。") }
        if let pid = Self.serverPID(in: String(decoding: data, as: UTF8.self), clientPort: port.rawValue) {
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

    static func serverPID(in listing: String, clientPort: UInt16) -> pid_t? {
        let lines = listing.split(separator: "\n")
        guard let header = lines.first(where: { $0.split(whereSeparator: \.isWhitespace).first == "Proto" }) else {
            return nil
        }
        // The two endpoint headings each span two words but correspond to one value in each row.
        let columns = header.split(whereSeparator: \.isWhitespace).filter { $0 != "Address" }
        guard let local = columns.firstIndex(of: "Local"), let foreign = columns.firstIndex(of: "Foreign"),
            let state = columns.firstIndex(of: "(state)"),
            let owner = columns.firstIndex(where: { $0 == "pid" || $0 == "process:pid" })
        else { return nil }
        let last = max(local, foreign, state, owner)
        let remoteEndpoint = "127.0.0.1.\(clientPort)"
        for line in lines {
            let row = line.split(whereSeparator: \.isWhitespace)
            guard row.count > last, row.first == "tcp4", row[local] == "127.0.0.1.5900",
                row[foreign] == remoteEndpoint, row[state] == "ESTABLISHED",
                let pid = pid_t(row[owner].split(separator: ":").last ?? ""), pid > 0
            else { continue }
            return pid
        }
        return nil
    }
}
