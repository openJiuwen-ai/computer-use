// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import ARDLogin
import Foundation

struct DisplaySize: Equatable {
    var width: Int
    var height: Int
    var available: Bool { width > 0 && height > 0 }
}

enum VirtualLogin {
    static func establish(_ wire: Wire, account: String) async throws -> DisplaySize {
        let banner = Data("RFB 003.889\n".utf8)
        guard try await wire.read(12) == banner else { throw ConnectorError("本机服务不支持 Apple 虚拟桌面协商。") }
        try wire.verifySystemPeer()
        try await wire.send(banner)
        let count = Int(try await wire.read(1)[0])
        guard try await wire.read(count).contains(30) else { throw ConnectorError("服务未提供 ARD 账号认证。") }
        try await wire.send(Data([30]))
        let params = try await wire.read(4)
        let length = params.u16(2)
        guard (128...1024).contains(length) else { throw ConnectorError("无效的 ARD 密钥长度。") }
        let prime = try await wire.read(length), peer = try await wire.read(length)
        var response = try loginBlock(account, generator: params.u16(0), prime: prime, peer: peer)
        defer { response.resetBytes(in: 0..<response.count) }
        try await wire.send(response)
        guard try await wire.read(4).u32(0) == 0 else { throw ConnectorError("屏幕共享拒绝了账号认证，请检查共享访问权限和已保存的密码。") }
        // Shared + enhanced ServerInit + explicit session selection. Never request the console.
        try await wire.send(Data([0xc1]))
        let header = try await wire.read(24)
        let nameLength = Int(header.u32(20))
        guard (22...65535).contains(nameLength) else { throw ConnectorError("服务未返回虚拟桌面选择信息。") }
        let info = try await wire.read(nameLength)
        let flags = info.u32(2)
        guard info[0] == 0, flags & 4 != 0, flags & 8 == 0 else { throw ConnectorError("服务未提供独立登录。") }
        let offer = try await wire.record(limit: 4096)
        try await wire.send(selection(for: offer))
        while true {
            let grant = try await wire.record(limit: 4096)
            if try granted(grant) { return DisplaySize(width: header.u16(0), height: header.u16(2)) }
        }
    }

    private static func loginBlock(_ account: String, generator: Int, prime: Data, peer: Data) throws -> Data {
        var password = try Credentials.load(account)
        defer { password.resetBytes(in: 0..<password.count) }
        var bytes = [UInt8](repeating: 0, count: 128 + prime.count)
        let code = password.withUnsafeBytes { secret in
            ard_login_response(
                UInt32(generator), [UInt8](prime), [UInt8](peer), prime.count, account,
                secret.bindMemory(to: UInt8.self).baseAddress, secret.count, &bytes)
        }
        guard code == 0 else { throw ConnectorError("系统无法完成 ARD 密钥交换（\(code)）。") }
        return Data(bytes)
    }

    static func selection(for offer: Data) throws -> Data {
        guard (10...74).contains(offer.count), offer.u16(0) == 1, offer.u32(2) & 4 != 0 else {
            throw ConnectorError("服务器未允许虚拟登录。")
        }
        var reply = Data([0, 72, 0, 1, 0, 0, 0, 0, 2, 0])
        reply.append(offer.dropFirst(10).prefix(63))
        reply.append(Data(repeating: 0, count: 74 - reply.count))
        return reply
    }

    static func granted(_ packet: Data) throws -> Bool {
        guard packet.count >= 6, packet.u16(0) == 1 else { throw ConnectorError("无效的屏幕共享登录回执。") }
        switch packet.u32(2) {
        case 0, 4: return true
        case 2, 3: return false
        default: throw ConnectorError("系统拒绝了虚拟桌面登录。")
        }
    }
}
