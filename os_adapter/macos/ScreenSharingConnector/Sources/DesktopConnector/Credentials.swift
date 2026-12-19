// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit
import LocalAuthentication
import Security

struct ConnectorError: LocalizedError {
    let errorDescription: String?
    let connectionID: UUID?

    init(_ message: String, connectionID: UUID? = nil) {
        errorDescription = message
        self.connectionID = connectionID
    }
}

enum Credentials {
    static func validate(_ account: String) throws {
        guard !account.isEmpty, account.utf8.count < 64, !account.utf8.contains(0), let entry = getpwnam(account),
            String(cString: entry.pointee.pw_name) == account, entry.pointee.pw_uid != getuid(),
            entry.pointee.pw_uid != 0
        else { throw ConnectorError("请选择本机另一个登录账号的短名称。") }
    }

    private static func query(_ account: String) -> [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "org.openjiuwen.ScreenSharingConnector", kSecAttrAccount as String: account
        ]
    }

    static func load(_ account: String) throws -> Data {
        var q = query(account)
        q[kSecReturnData as String] = true
        let context = LAContext()
        context.interactionNotAllowed = true
        q[kSecUseAuthenticationContext as String] = context
        var value: CFTypeRef?
        let code = SecItemCopyMatching(q as CFDictionary, &value)
        if code == errSecItemNotFound { throw ConnectorError("请先用 configure \(account) 配置连接器的钥匙串凭据。") }
        guard code == errSecSuccess, let password = value as? Data else { throw keychainError(code) }
        return password
    }

    private static func keychainError(_ code: OSStatus) -> ConnectorError {
        ConnectorError("钥匙串 \(code)：\(SecCopyErrorMessageString(code, nil) as String? ?? "无法访问")")
    }

    static func configure(_ account: String) throws {
        try validate(account)
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let alert = NSAlert()
        alert.messageText = "配置桌面连接器"
        alert.informativeText = "输入本机账号 \(account) 的登录密码。密码将存入当前用户的登录钥匙串，供连接器连接这个账号的桌面。"
        let field = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 24))
        field.placeholderString = "账号 \(account) 的密码"
        alert.accessoryView = field
        alert.addButton(withTitle: "保存到钥匙串")
        alert.addButton(withTitle: "取消")
        alert.window.initialFirstResponder = field
        app.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { throw ConnectorError("已取消配置。") }
        var secret = Data(field.stringValue.utf8)
        field.stringValue = ""
        defer { secret.resetBytes(in: 0..<secret.count) }
        guard !secret.isEmpty, secret.count < 64, !secret.contains(0) else {
            throw ConnectorError("此认证方式支持 1 至 63 字节的 UTF-8 密码。")
        }
        let q = query(account)
        let values: [String: Any] = [kSecValueData as String: secret]
        var code = SecItemUpdate(q as CFDictionary, values as CFDictionary)
        if code == errSecItemNotFound {
            var add = q.merging(values) { _, new in new }
            add[kSecAttrLabel as String] = "桌面连接器 · \(account)"
            code = SecItemAdd(add as CFDictionary, nil)
        }
        guard code == errSecSuccess else { throw keychainError(code) }
    }
}
