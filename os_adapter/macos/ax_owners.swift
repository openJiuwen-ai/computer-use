// SPDX-License-Identifier: Apache-2.0
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

import AppKit
import Darwin

func parent(_ pid: pid_t) -> pid_t {
    var info = kinfo_proc()
    var size = MemoryLayout<kinfo_proc>.stride
    var mib = [CTL_KERN, KERN_PROC, KERN_PROC_PID, pid]
    guard sysctl(&mib, 4, &info, &size, nil, 0) == 0, size > 0 else { return 0 }
    return info.kp_eproc.e_ppid
}

func windowDimension(_ value: Any?) -> Int? {
    guard let points = (value as? NSNumber)?.doubleValue, points > 2 else { return nil }
    return Int(exactly: points.rounded())
}

func windows(_ requested: String) -> [[String: Any]] {
    guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                                kCGNullWindowID) as? [[String: Any]] else { return [] }
    var roots = Set<pid_t>()
    for row in list {
        if let name = row["kCGWindowOwnerName"] as? String,
           name.caseInsensitiveCompare(requested) == .orderedSame,
           let pid = row["kCGWindowOwnerPID"] as? pid_t { roots.insert(pid) }
    }
    // NSWorkspace's runningApplications cache needs a running event loop.
    RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.005))
    for app in NSWorkspace.shared.runningApplications
        where app.localizedName?.caseInsensitiveCompare(requested) == .orderedSame {
        roots.insert(app.processIdentifier)
    }
    guard roots.count == 1, let root = roots.first else { return [] }
    var result = [[String: Any]]()
    for row in list {
        guard let owner = row["kCGWindowOwnerName"] as? String,
              let pid = row["kCGWindowOwnerPID"] as? pid_t,
              let id = row["kCGWindowNumber"] as? Int,
              row["kCGWindowLayer"] as? Int == 0,
              let b = row["kCGWindowBounds"] as? [String: Any],
              let w = windowDimension(b["Width"]), let h = windowDimension(b["Height"]) else { continue }
        var ancestor = pid
        for _ in 0..<16 {
            if ancestor <= 1 || ancestor == root { break }
            ancestor = parent(ancestor)
        }
        guard ancestor == root else { continue }
        result.append(["name":owner,"pid":Int(pid),"id":id,"width":w,"height":h])
    }
    return result
}

guard CommandLine.arguments.count == 2 else { exit(2) }
let requestedName = CommandLine.arguments[1]
while readLine() != nil {
    autoreleasepool {
        guard let data = try? JSONSerialization.data(withJSONObject: windows(requestedName)) else { exit(1) }
        print(String(decoding: data, as: UTF8.self))
        fflush(stdout)
    }
}
