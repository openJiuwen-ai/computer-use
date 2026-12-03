// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit
import CoreFoundation

enum Phase: String, Codable { case disconnected, connecting, connected, stopping, failed, unresponsive }

struct Status: Codable {
    var state: Phase = .disconnected
    var account: String?
    var connectionID: UUID?
    var pid: Int32?
    var detail: String?
}

enum Action: String, Codable { case status, connect, disconnect }

struct Request: Codable {
    let action: Action
    var account: String?
    var connectionID: UUID?
}

struct Reply: Codable {
    let status: Status
    var error: String?
}

private let controlPortName = "org.openjiuwen.ScreenSharingConnector.\(getuid())" as CFString

/// A login-session Mach port disappears with its owner, including on SIGKILL.
final class ControlServer {
    private var port: CFMessagePort?
    private let handle: (Request) -> Reply

    init(handle: @escaping (Request) -> Reply) throws {
        self.handle = handle
        var context = CFMessagePortContext(
            version: 0, info: Unmanaged.passUnretained(self).toOpaque(), retain: nil, release: nil, copyDescription: nil
        )
        guard
            let port = CFMessagePortCreateLocal(
                nil, controlPortName,
                { _, _, data, pointer in
                    guard let pointer, let data, CFDataGetLength(data) <= 4096,
                        let request = try? JSONDecoder().decode(Request.self, from: data as Data)
                    else { return nil }
                    let owner = Unmanaged<ControlServer>.fromOpaque(pointer).takeUnretainedValue()
                    guard let bytes = try? JSONEncoder().encode(owner.handle(request)) else { return nil }
                    return .passRetained(bytes as CFData)
                }, &context, nil)
        else { throw ConnectorError("连接器控制端口已在使用。") }
        self.port = port
        let source = CFMessagePortCreateRunLoopSource(nil, port, 0)
        CFRunLoopAddSource(CFRunLoopGetMain(), source, .commonModes)
    }

    deinit { if let port { CFMessagePortInvalidate(port) } }
}

enum ControlClient {
    static func send(_ request: Request) throws -> Reply? {
        guard let port = CFMessagePortCreateRemote(nil, controlPortName) else { return nil }
        let bytes = try JSONEncoder().encode(request)
        var response: Unmanaged<CFData>?
        let code = CFMessagePortSendRequest(
            port, 1, bytes as CFData, 1, 2, CFRunLoopMode.defaultMode.rawValue, &response)
        guard code == kCFMessagePortSuccess, let received = response?.takeRetainedValue() else {
            throw ConnectorError("连接器控制接口未响应（\(code)）。")
        }
        let reply = try JSONDecoder().decode(Reply.self, from: received as Data)
        if let error = reply.error { throw ConnectorError(error) }
        return reply
    }

    static func run(_ request: Request) async throws -> Status {
        let clock = ContinuousClock()
        if request.action == .status { return try status() }
        if request.action == .disconnect {
            guard let id = request.connectionID else { throw ConnectorError("缺少连接 ID。") }
            return try await disconnect(id)
        }
        if let old = try send(Request(action: .status))?.status, old.state == .stopping || old.state == .failed,
            let id = old.connectionID
        {
            _ = try await disconnect(id)
        }
        var reply = try send(request)
        if reply == nil, let account = request.account {
            let config = NSWorkspace.OpenConfiguration()
            config.activates = false
            config.createsNewApplicationInstance = true
            config.arguments = ["--serve", UUID().uuidString, account]
            let url = Bundle.main.bundleURL
            guard url.pathExtension == "app" else { throw ConnectorError("请使用构建后的 .app 内的命令。") }
            _ = try await NSWorkspace.shared.openApplication(at: url, configuration: config)
            let until = clock.now + .seconds(6)
            while reply == nil && clock.now < until {
                try await Task.sleep(for: .milliseconds(50))
                reply = try send(request)
            }
            guard reply != nil else { throw ConnectorError("连接器未能启动。") }
        }
        guard let accepted = reply?.status else { return Status() }
        guard let id = accepted.connectionID else { throw ConnectorError(accepted.detail ?? "连接请求未受理。") }
        let until = clock.now + .seconds(35)
        var current = accepted
        while current.connectionID == id, current.state == .connecting, clock.now < until {
            try await Task.sleep(for: .milliseconds(80))
            current = try send(Request(action: .status))?.status ?? Status()
        }
        guard current.connectionID == id, current.state == .connected else {
            throw ConnectorError(current.detail ?? "连接未完成或已被关闭。")
        }
        return current
    }

    private static func status() throws -> Status {
        do { if let reply = try send(Request(action: .status)) { return reply.status } } catch {
            guard let owner = OwnerProcess.instances().first else { throw error }
            return Status(
                state: .unresponsive, account: owner.account, connectionID: owner.id,
                pid: owner.application.processIdentifier, detail: error.localizedDescription)
        }
        if let owner = OwnerProcess.instances().first {
            return Status(
                state: .connecting, account: owner.account, connectionID: owner.id,
                pid: owner.application.processIdentifier)
        }
        return Status()
    }

    private static func disconnect(_ id: UUID) async throws -> Status {
        let owners = OwnerProcess.instances()
        guard let owner = owners.first(where: { $0.id == id }) else {
            if !owners.isEmpty { throw ConnectorError("连接 ID 已过期。") }
            // An unreachable owner is different from an unverified process identity.
            if let live = try send(Request(action: .status)), live.status.connectionID != nil {
                throw ConnectorError("无法核实要关闭的连接器实例。")
            }
            return Status()
        }
        _ = try? send(Request(action: .disconnect, connectionID: id))
        if !(await owner.awaitExit(seconds: 1.5)) { try await owner.forceExit() }
        return Status()
    }
}
