// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit
import Security

/// The launch arguments identify the one connection this signed process can ever own.
/// This also works when its event loop is stopped. No PID file or watchdog survives a crash.
struct OwnerProcess {
    let application: NSRunningApplication
    let id: UUID
    let account: String

    static func instances() -> [OwnerProcess] {
        NSRunningApplication.runningApplications(withBundleIdentifier: "org.openjiuwen.ScreenSharingConnector")
            .compactMap(inspect)
    }

    private static func inspect(_ app: NSRunningApplication) -> OwnerProcess? {
        let pid = app.processIdentifier
        guard pid != getpid(), !app.isTerminated, sameSignature(pid) else { return nil }
        let ps = Process(), out = Pipe()
        ps.executableURL = URL(fileURLWithPath: "/bin/ps")
        ps.arguments = ["-ww", "-p", String(pid), "-o", "args="]
        ps.standardOutput = out
        ps.standardError = FileHandle.nullDevice
        guard (try? ps.run()) != nil else { return nil }
        let data = out.fileHandleForReading.readDataToEndOfFile()
        ps.waitUntilExit()
        let fields = String(decoding: data, as: UTF8.self).split(whereSeparator: \.isWhitespace).suffix(3)
        guard fields.count == 3, fields.first == "--serve",
            let id = UUID(uuidString: String(fields[fields.index(after: fields.startIndex)])), let name = fields.last
        else { return nil }
        return OwnerProcess(application: app, id: id, account: String(name))
    }

    private static func sameSignature(_ pid: pid_t) -> Bool {
        var own: SecCode?, ownStatic: SecStaticCode?, peer: SecCode?, requirement: SecRequirement?
        let flags = SecCSFlags()
        let attributes = [kSecGuestAttributePid as String: pid] as CFDictionary
        guard SecCodeCopySelf(flags, &own) == errSecSuccess, let own,
            SecCodeCopyStaticCode(own, flags, &ownStatic) == errSecSuccess, let ownStatic,
            SecCodeCopyDesignatedRequirement(ownStatic, flags, &requirement) == errSecSuccess, let requirement,
            SecCodeCopyGuestWithAttributes(nil, attributes, flags, &peer) == errSecSuccess, let peer
        else { return false }
        return SecCodeCheckValidity(peer, flags, requirement) == errSecSuccess
    }

    func awaitExit(seconds: Double) async -> Bool {
        let until = ContinuousClock.now + .seconds(seconds)
        while ContinuousClock.now < until {
            if application.isTerminated || kill(application.processIdentifier, 0) < 0 && errno == ESRCH { return true }
            try? await Task.sleep(for: .milliseconds(55))
        }
        return application.isTerminated
    }

    func stop() async throws {
        if application.isTerminated { return }
        _ = try? ControlClient.send(Request(action: .disconnect, connectionID: id))
        if !(await awaitExit(seconds: 1.5)) { try await forceExit() }
    }

    private func forceExit() async throws {
        guard let current = Self.inspect(application), current.id == id else {
            if application.isTerminated { return }
            throw ConnectorError("无法核实要终止的连接器实例。")
        }
        // forceTerminate addresses an NSRunningApplication instance, not a recycled numeric PID.
        _ = current.application.forceTerminate()
        guard await awaitExit(seconds: 3) else { throw ConnectorError("系统未确认这个连接器实例已退出。") }
    }
}
