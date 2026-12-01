// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin

/// Qualify a provider-specific semantic only against an executable image mapped in
/// the actual receiver process. Installation files and host application identities
/// do not establish which implementation serves a control.
@MainActor enum NativeMappedInputProvider: String {
    case aquaVCL = "/libvclplug_osxlo.dylib"
    case qtCocoa = "/libqcocoa.dylib"
    case electron = "/Electron Framework"

    private static var lastMappings = [Self: (owner: NativeProcessIdentity, address: UInt64)]()

    // Multiple offers inspect the same retained receiver in one native RPC.
    // Do not persist absence across requests: a lazy provider may have loaded.
    private static var misses = [Self: (owner: NativeProcessIdentity, request: Int64)]()

    func isLoaded(in process: NativeProcessIdentity) -> Bool { presence(in: process) == true }

    /// nil means the mapping catalogue could not be read to its end.
    func presence(in process: NativeProcessIdentity) -> Bool? {
        if let saved = Self.lastMappings[self], saved.owner == process,
            let region = region(process.pid, at: saved.address),
            region.prp_prinfo.pri_address == saved.address, isBackend(region)
        { return true }

        let request = RequestDiagnostics.id
        if let request, let miss = Self.misses[self], miss.owner == process, miss.request == request { return false }
        var address: UInt64 = 0
        while let region = region(process.pid, at: address) {
            let base = region.prp_prinfo.pri_address
            if isBackend(region) {
                guard NativeProcessIdentity.read(process.pid) == process else { return nil }
                Self.lastMappings[self] = (process, base)
                return true
            }
            let (next, overflow) = base.addingReportingOverflow(region.prp_prinfo.pri_size)
            guard !overflow, next > address else { return nil }
            address = next
        }
        // PROC_PIDREGIONPATHINFO reports EINVAL past the last valid region.
        // Permission failures, vanished instances and partial answers are not misses.
        guard address != 0, errno == EINVAL, NativeProcessIdentity.read(process.pid) == process else { return nil }
        if let request { Self.misses[self] = (process, request) }
        return false
    }

    private func region(_ pid: pid_t, at address: UInt64) -> proc_regionwithpathinfo? {
        var region = proc_regionwithpathinfo()
        let size = Int32(MemoryLayout.size(ofValue: region))
        errno = 0
        return proc_pidinfo(pid, PROC_PIDREGIONPATHINFO, address, &region, size) == size ? region : nil
    }

    private func isBackend(_ region: proc_regionwithpathinfo) -> Bool {
        guard region.prp_prinfo.pri_protection & UInt32(VM_PROT_EXECUTE) != 0 else { return false }
        return withUnsafeBytes(of: region.prp_vip.vip_path) { bytes in
            let path = bytes.prefix(while: { $0 != 0 })
            return path.suffix(rawValue.utf8.count).elementsEqual(rawValue.utf8)
        }
    }
}
