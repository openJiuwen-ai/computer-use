// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin

// A focused-window application post has no pending title or pointer step.
enum NativeActivationPost { case process, focusedWindow, window }

/// Some providers always return false from AXFrontmost, even while sending
/// AXApplicationActivated. Only a contradiction observed during our own post
/// can disambiguate that report. A normal true -> false edge must still win.
enum NativeLocalActivationObservation {
    case idle, awaitingNotification, notified, inconsistent

    mutating func didActivate() {
        if self == .awaitingNotification { self = .notified }
    }

    mutating func activity(_ reported: Bool?, afterPost: Bool, hasPost: Bool) -> Bool? {
        if reported == true || !hasPost { self = .idle }
        guard reported == false else { return reported }
        if afterPost && self == .notified { self = .inconsistent }
        return self == .inconsistent
    }
}

/// Submission ownership only. A retained lease never proves that the process
/// consumed its local activation notification or became an input receiver.
/// Retiring a record does not authorize an opposite activation notification.
struct NativeLocalActivationLeases {
    private var posted: [pid_t: (process: NativeProcessIdentity, form: NativeActivationPost)] = [:]

    @discardableResult mutating func recordPosted(_ process: NativeProcessIdentity, form: NativeActivationPost) -> NativeProcessIdentity? {
        let prior = posted[process.pid]
        if prior?.process != process || prior?.form != .process {
            posted[process.pid] = (process, form)
        }
        return prior?.process
    }

    func currentPost(_ process: NativeProcessIdentity) -> NativeActivationPost? {
        guard let prior = posted[process.pid], prior.process == process else { return nil }
        return prior.form
    }

    /// Retire only the original incarnation; this never sends input or rewinds UI.
    mutating func take(_ pid: pid_t, matching process: NativeProcessIdentity? = nil) -> NativeProcessIdentity? {
        guard let retained = posted[pid], process == nil || process == retained.process else { return nil }
        return posted.removeValue(forKey: pid)?.process
    }

    /// A current real activation supersedes this target's synthetic ownership.
    /// The caller validates the notification lifetime and current foreground;
    /// an unrelated activation must leave other background receivers intact.
    mutating func takeForWorkspaceActivation(_ process: NativeProcessIdentity?) -> NativeProcessIdentity? {
        guard let process else { return nil }
        return take(process.pid, matching: process)
    }

    mutating func takeAll() -> [NativeProcessIdentity] {
        let result = posted.values.map(\.process).sorted { $0.pid < $1.pid }
        posted.removeAll(keepingCapacity: true)
        return result
    }
}
