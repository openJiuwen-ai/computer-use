// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin
import Foundation

/// Only noninteractive driver decorations are omitted from the native directory.
/// The identity check also covers helpers before their first panel is ordered in.
@MainActor enum NativeDesktopDecoration {
    static let windowTitle = "Computer Use Agent Pointer · v1"

    // A helper registers with LaunchServices before it has any visible windows.
    // Track its actual process lifetime, not an application name or a reusable PID.
    private static var renderers = [pid_t: NativeProcessIdentity]()

    static func register(_ identity: NativeProcessIdentity) {
        renderers[identity.pid] = identity
    }

    static func unregister(_ identity: NativeProcessIdentity) {
        if renderers[identity.pid] == identity { renderers[identity.pid] = nil }
    }

    static func isRenderer(_ app: NSRunningApplication) -> Bool {
        guard let owner = renderers[app.processIdentifier] else { return false }
        return NativeProcessIdentity.read(owner.pid) == owner
    }

    /// A parent-driver host may declare one click-through HUD at launch.
    /// Use the same identity for pixels, catalogue, and occlusion checks.
    struct PassiveWindow {
        let owner: pid_t
        let number: CGWindowID

        init?(_ value: String) {
            let pair = value.split(separator: ":", omittingEmptySubsequences: false)
            guard pair.count == 2, let owner = pid_t(pair[0]), owner > 0,
                  let number = CGWindowID(pair[1]), number != kCGNullWindowID else { return nil }
            self.owner = owner
            self.number = number
        }
    }

    static let hostWindowKey = "COMPUTER_USE_MACOS_PASSIVE_WINDOW"
    static let hostWindow = ProcessInfo.processInfo.environment[hostWindowKey]
        .flatMap(PassiveWindow.init)

    static func isDecoration(id: CGWindowID, pid: pid_t, title: String?, host: PassiveWindow? = hostWindow) -> Bool {
        if let host, host.owner == pid, host.number == id { return true }
        return title == windowTitle && NSRunningApplication(processIdentifier: pid)?.executableURL == Bundle.main.executableURL
    }
    static func isDecoration(_ info: [String: Any]) -> Bool {
        guard let id = (info[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
            let pid = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
        else { return false }
        return isDecoration(id: id, pid: pid, title: info[kCGWindowName as String] as? String)
    }
}

/// A one-way visibility fence shared by the bundled driver, capture service and
/// renderer. The executable is their common, read-only inode. No files are created.
/// Only captures take locks, always shared and nonblocking. The kernel drops each
/// lock on close or process death, even if the display process is suspended.
struct NativeDecorationCapture {
    private let descriptor: Int32

    init() {
        descriptor = Bundle.main.executablePath.map {
            open($0, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_SHLOCK)
        } ?? -1
    }

    func finish() {
        if descriptor >= 0 { close(descriptor) }
    }

    /// Check only after WindowServer has registered the hidden panel. An earlier
    /// catalogue may have missed it. A later one will include its window ID.
    static var inProgress: Bool {
        guard let path = Bundle.main.executablePath else { return false }
        let fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK)
        guard fd >= 0 else { return false }
        defer { close(fd) }
        var query = flock()
        query.l_type = Int16(F_WRLCK)
        query.l_whence = Int16(SEEK_SET)
        return fcntl(fd, F_GETLK, &query) == 0 && query.l_type == F_RDLCK
    }
}
