// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import Foundation

/// A captured installation identity. An observed bundle selector is not a
/// persistent capability to launch whatever later occupies the same path.
struct NativeInstallation: Hashable {
    struct FileIdentity: Hashable {
        let device: dev_t
        let inode: ino_t
        let seconds: time_t
        let nanoseconds: Int
        let size: off_t

        init(_ url: URL) throws {
            // Only these stat fields identify a file. Avoid fetching extended
            // attributes, owner names and permissions for every application.
            var info = stat()
            guard lstat(url.path, &info) == 0 else {
                throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
            }
            device = info.st_dev
            inode = info.st_ino
            seconds = info.st_mtimespec.tv_sec
            nanoseconds = info.st_mtimespec.tv_nsec
            size = info.st_size
        }
    }
    let url: URL
    let executable: URL
    let files: [FileIdentity]

    init(path: String) throws {
        let canonical = URL(fileURLWithPath: path).standardizedFileURL.resolvingSymlinksInPath()
        // Foundation may retain a different directory slash for a symlink and
        // its target. That is presentation, not a new installation identity.
        url = URL(fileURLWithPath: canonical.path, isDirectory: true)
        guard url.pathExtension.lowercased() == "app", let executable = Bundle(url: url)?.executableURL else {
            throw DriverError("observed installation is not an executable application bundle", code: .invalidRequest)
        }
        // Keep the bundle's own entry point. Resolving the final symlink is
        // appropriate for file identity, but can erase which .app owns it.
        self.executable = executable.standardizedFileURL
        let binary = self.executable.resolvingSymlinksInPath()
        files = try [url, binary, url.appendingPathComponent("Contents/Info.plist")].map(FileIdentity.init)
    }

    /// A registered process may publish its URLs after openApplication returns.
    /// The executable can identify it while the bundle is still unavailable.
    func confirmsLaunch(bundle: URL?, executable process: URL?) throws -> Bool {
        if let bundle {
            guard bundle.standardizedFileURL.resolvingSymlinksInPath().path == url.path else {
                throw DriverError("LaunchServices returned a different application installation", code: .staleTarget)
            }
            return true
        }
        return executable.path.hasPrefix(url.path + "/") && process?.standardizedFileURL.path == executable.path
    }

    func validate() throws {
        guard let current = try? NativeInstallation(path: url.path), current == self else {
            throw DriverError(
                "the observed application installation changed or disappeared", code: .staleTarget,
                next: "read the application directory again before launching")
        }
    }
}
