// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import Foundation

/// A one-way visibility fence shared by the bundled driver, capture service and
/// renderer. The executable is their common, read-only inode. No files are created.
/// Only captures take locks, always shared and nonblocking. The kernel drops each
/// lock on close or process death, even if the display process is suspended.
struct AgentPointerCapture {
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
