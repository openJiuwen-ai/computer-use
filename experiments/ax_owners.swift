import AppKit
import Darwin

func parent(_ pid: pid_t) -> pid_t {
    var info = kinfo_proc()
    var size = MemoryLayout<kinfo_proc>.stride
    var mib = [CTL_KERN, KERN_PROC, KERN_PROC_PID, pid]
    guard sysctl(&mib, 4, &info, &size, nil, 0) == 0, size > 0 else { return 0 }
    return info.kp_eproc.e_ppid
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
              let w = b["Width"] as? Int, let h = b["Height"] as? Int,
              w > 2, h > 2 else { continue }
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

while readLine() != nil {
    autoreleasepool {
        let data = try! JSONSerialization.data(withJSONObject: windows(CommandLine.arguments[1]))
        print(String(decoding: data, as: UTF8.self))
        fflush(stdout)
    }
}
