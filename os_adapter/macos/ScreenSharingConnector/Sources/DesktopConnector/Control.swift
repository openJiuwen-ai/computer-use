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
        guard let account = request.account else { throw ConnectorError("缺少目标账号。") }
        return try await connect(account)
    }

    struct Launch {
        let id: UUID
        let stop: () async throws -> Void
    }

    private static func launchOwner(_ account: String) async throws -> Launch {
        let id = UUID()
        let config = NSWorkspace.OpenConfiguration()
        config.activates = false
        config.createsNewApplicationInstance = true
        config.arguments = ["--serve", id.uuidString, account]
        let url = Bundle.main.bundleURL
        guard url.pathExtension == "app" else { throw ConnectorError("请使用构建后的 .app 内的命令。") }
        let app = try await NSWorkspace.shared.openApplication(at: url, configuration: config)
        let owner = OwnerProcess(application: app, id: id, account: account)
        return Launch(id: id, stop: owner.stop)
    }

    static func connect(
        _ account: String, send: (Request) throws -> Reply? = ControlClient.send,
        launch: (String) async throws -> Launch = ControlClient.launchOwner,
        startupTimeout: Duration = .seconds(6), loginTimeout: Duration = .seconds(35)
    ) async throws -> Status {
        let clock = ContinuousClock()
        let request = Request(action: .connect, account: account)
        var owned: Launch?
        var acceptedID: UUID?
        let connected: Status
        do {
            var reply = try send(request)
            if reply == nil {
                owned = try await launch(account)
                let deadline = clock.now + startupTimeout
                while reply == nil && clock.now < deadline {
                    try await Task.sleep(for: .milliseconds(50))
                    reply = try send(request)
                }
            }
            guard var current = reply?.status else { throw ConnectorError("等待连接器启动超时。") }
            guard let id = current.connectionID else { throw ConnectorError(current.detail ?? "连接请求未受理。") }
            acceptedID = id
            let deadline = clock.now + loginTimeout
            while current.connectionID == id, current.state == .connecting, clock.now < deadline {
                try await Task.sleep(for: .milliseconds(80))
                current = try send(Request(action: .status))?.status ?? Status()
            }
            guard current.connectionID == id else { throw ConnectorError("连接已被关闭或替换。") }
            guard current.state == .connected else {
                throw ConnectorError(current.detail ?? (current.state == .connecting ? "等待独立桌面登录超时。" : "连接未完成。"))
            }
            connected = current
        } catch {
            let detail = error.localizedDescription
            if let owned {
                do { try await owned.stop() } catch {
                    throw ConnectorError("\(detail) 未能确认本次启动的实例已退出：\(error.localizedDescription)", connectionID: owned.id)
                }
            }
            throw ConnectorError(detail, connectionID: acceptedID ?? owned?.id)
        }
        // A simultaneous caller may have acquired the control port first.
        if let owned, owned.id != connected.connectionID {
            do { try await owned.stop() } catch {
                throw ConnectorError("无法回收本次并发启动的实例：\(error.localizedDescription)", connectionID: owned.id)
            }
        }
        return connected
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
        try await owner.stop()
        return Status()
    }
}
