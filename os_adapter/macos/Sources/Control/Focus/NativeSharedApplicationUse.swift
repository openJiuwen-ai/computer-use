// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import CryptoKit
import Foundation
import CoreGraphics
import ApplicationServices
import Security

/// The writable operation already owns DesktopLease when joining. Keep only a
/// shared flock between calls. The kernel releases it even on a forced exit.
@MainActor final class NativeSharedApplicationUse {
    enum Retirement { case last, peer, unknown }
    struct RowPoint: Codable, Equatable {
        let window: CGWindowID
        let x: CGFloat
        let y: CGFloat
    }
    struct RowWitness: Codable {
        enum Address: Codable, Equatable { case identifier(Data), index(Int) }
        let holderID: UUID
        let address: Address?
    }
    struct Evidence: Codable {
        let epoch: UUID
        let window: CGWindowID
        var observed = false
        var row: RowPoint?
        var rowWitness: RowWitness?
        var preserve = false
    }
    private var descriptor: Int32
    private var ticketDescriptor: Int32 = -1
    let holderID = UUID()
    // A process-local reference lives as long as this driver's membership.
    var retainedRow: AXUIElement?
    let generation: UUID
    private let path: String
    // Membership and observation continuity are independent. Only an
    // invalidation writes the second slot while this group has live holders.
    private static let uuidSize = 36
    private static let evidenceOffset = off_t(2 * uuidSize)

    private init(descriptor: Int32, generation: UUID, path: String) {
        self.descriptor = descriptor
        self.generation = generation
        self.path = path
    }

    private static func path(for process: NativeProcessIdentity) throws -> String {
        var session: SecuritySessionId = 0
        var attributes = SessionAttributeBits()
        guard SessionGetInfo(callerSecuritySession, &session, &attributes) == errSecSuccess,
              attributes.contains(.sessionHasGraphicAccess) else { throw LeaseError("no graphical security session") }
        return try DesktopLease.coordinationPath("computer-use-activity-\(session)-\(process.pid)-\(process.incarnation).lock")
    }

    static func join(_ process: NativeProcessIdentity, existingOnly: Bool, testPath: String? = nil) -> NativeSharedApplicationUse? {
        guard let path = try? testPath ?? Self.path(for: process),
              let fd = try? DesktopLease.openCoordinationFile(testPath: path, create: !existingOnly) else { return nil }
        var transferred = false
        defer { if !transferred { close(fd) } }
        let generation: UUID
        if flock(fd, LOCK_EX | LOCK_NB) == 0 {
            // A previous driver may have crashed. A fresh first holder cannot
            // inherit even an earlier SDK-owned activation of this same app.
            guard !existingOnly else { return nil }
            generation = UUID()
            let bytes = Array((generation.uuidString + generation.uuidString).utf8)
            guard ftruncate(fd, 0) == 0, pwrite(fd, bytes, bytes.count, 0) == bytes.count else { return nil }
        } else {
            guard errno == EWOULDBLOCK, flock(fd, LOCK_SH | LOCK_NB) == 0 else { return nil }
            var bytes = [UInt8](repeating: 0, count: uuidSize)
            guard pread(fd, &bytes, bytes.count, 0) == bytes.count,
                  let current = UUID(uuidString: String(decoding: bytes, as: UTF8.self)) else { return nil }
            generation = current
        }
        guard flock(fd, LOCK_SH | LOCK_NB) == 0 else { return nil }
        transferred = true
        return NativeSharedApplicationUse(descriptor: fd, generation: generation, path: path)
    }

    // The desktop write lease serializes updates. A fresh acquisition truncates
    // this trailing record. A partial write cannot decode into a cleanup right.
    var evidence: Evidence? {
        var bytes = [UInt8](repeating: 0, count: 1024)
        let count = pread(descriptor, &bytes, bytes.count, Self.evidenceOffset)
        guard count > 0, count < bytes.count else { return nil }
        return try? JSONDecoder().decode(Evidence.self, from: Data(bytes.prefix(count)))
    }

    func update(_ value: Evidence) {
        guard let bytes = try? JSONEncoder().encode(value), bytes.count < 1024,
              ftruncate(descriptor, Self.evidenceOffset) == 0,
              bytes.withUnsafeBytes({ pwrite(descriptor, $0.baseAddress, $0.count, Self.evidenceOffset) }) == bytes.count
        else { invalidateCleanup(); return }
    }

    var cleanupEpoch: UUID? {
        var bytes = [UInt8](repeating: 0, count: Self.uuidSize)
        guard pread(descriptor, &bytes, bytes.count, off_t(Self.uuidSize)) == bytes.count else { return nil }
        return UUID(uuidString: String(decoding: bytes, as: UTF8.self))
    }

    func allowsCleanup(for epoch: UUID) -> Bool {
        cleanupEpoch == epoch
    }

    // The companion file stores the posted (form, group, activity epoch) followed
    // by the current activity epoch. Handoff locks start at byte 4096. These
    // are independent of the row witness and cannot authorize cleanup.
    private static let activityEpochOffset = off_t(2 * uuidSize)

    var submissionEpoch: UUID? {
        guard descriptor >= 0 else { return nil }
        let fd = ticketFile(create: true)
        var bytes = [UInt8](repeating: 0, count: Self.uuidSize)
        let count = pread(fd, &bytes, bytes.count, Self.activityEpochOffset)
        if count == 0 { return generation }
        guard count == bytes.count else { return nil }
        return UUID(uuidString: String(decoding: bytes, as: UTF8.self))
    }

    // Keep the fixed-size ticket separate from the activity epoch and from cleanup rights.
    private func activationTicket(_ form: NativeActivationPost, epoch: UUID) -> [UInt8] {
        let tag = switch form {
        case .process: "app:"
        case .focusedWindow: "key:"
        case .window: "win:"
        }
        return Array((tag + generation.uuidString.replacingOccurrences(of: "-", with: "") + epoch.uuidString).utf8)
    }

    @discardableResult func recordActivationPost(_ form: NativeActivationPost, during epoch: UUID) -> Bool {
        guard submissionEpoch == epoch else { return false }
        if form != .process && currentActivationPost == .process { return submissionEpoch == epoch }
        let bytes = activationTicket(form, epoch: epoch)
        return pwrite(ticketDescriptor, bytes, bytes.count, 0) == bytes.count && submissionEpoch == epoch
    }

    var currentActivationPost: NativeActivationPost? {
        guard let epoch = submissionEpoch else { return nil }
        var bytes = [UInt8](repeating: 0, count: 2 * Self.uuidSize)
        guard pread(ticketDescriptor, &bytes, bytes.count, 0) == bytes.count, submissionEpoch == epoch else { return nil }
        if bytes == activationTicket(.process, epoch: epoch) { return .process }
        if bytes == activationTicket(.focusedWindow, epoch: epoch) { return .focusedWindow }
        // Older drivers recorded both forms in one untyped slot.
        if bytes == activationTicket(.window, epoch: epoch) || bytes.elementsEqual((generation.uuidString + epoch.uuidString).utf8) {
            return .window
        }
        return nil
    }

    /// Even a peer whose selection receipt is being updated must observe the
    /// interruption. The callback does not read or overwrite that receipt.
    func invalidateCleanup() {
        let bytes = Array(UUID().uuidString.utf8)
        if pwrite(descriptor, bytes, bytes.count, off_t(Self.uuidSize)) != bytes.count {
            _ = ftruncate(descriptor, off_t(Self.uuidSize))
        }
    }

    func invalidateObservation() {
        guard descriptor >= 0 else { return }
        invalidateCleanup()
        let fd = ticketFile(create: true)
        let bytes = Array(UUID().uuidString.utf8)
        if pwrite(fd, bytes, bytes.count, Self.activityEpochOffset) != bytes.count {
            _ = ftruncate(fd, 0)
        }
    }

    // Darwin treats a whole-file flock as overlapping every byte-range lock.
    // All scopes of this application group therefore share one companion
    // inode. Its tickets expire at driver exit and the last holder removes it.
    private func ticketFile(create: Bool) -> Int32 {
        if ticketDescriptor < 0 {
            ticketDescriptor = (try? DesktopLease.openCoordinationFile(testPath: path + ".handoff", create: create)) ?? -1
        }
        return ticketDescriptor
    }

    private func ticket(_ scope: String, holder: UUID, type: Int16) -> flock {
        let digest = SHA256.hash(data: Data((scope + holder.uuidString).utf8))
        let offset = digest.prefix(7).reduce(Int64(0)) { ($0 << 8) | Int64($1) }
        return flock(l_start: 4096 + offset, l_len: 1, l_pid: 0, l_type: type, l_whence: Int16(SEEK_SET))
    }

    func advertise(_ scope: String) -> String? {
        var lock = ticket(scope, holder: holderID, type: Int16(F_WRLCK))
        guard descriptor >= 0, fcntl(ticketFile(create: true), F_SETLK, &lock) == 0 else { return nil }
        return generation.uuidString + ":" + holderID.uuidString + ":" + String(getpid())
    }

    func withdraw(_ scope: String) {
        guard ticketDescriptor >= 0 else { return }
        var lock = ticket(scope, holder: holderID, type: Int16(F_UNLCK))
        _ = fcntl(ticketDescriptor, F_SETLK, &lock)
    }

    func hasReceiver(_ holder: UUID, pid: pid_t, for scope: String) -> Bool {
        guard descriptor >= 0, holder != holderID, pid != getpid() else { return false }
        var lock = ticket(scope, holder: holder, type: Int16(F_RDLCK))
        return fcntl(ticketFile(create: false), F_GETLK, &lock) == 0 && lock.l_type == Int16(F_WRLCK) && lock.l_pid == pid
    }

    /// The desktop lease serializes this probe with joins and normal retirements.
    /// A last member keeps its membership and all its original cleanup evidence.
    func retireOnlyTo(_ holder: UUID, pid: pid_t, for scope: String) -> Bool {
        guard descriptor >= 0 else { return false }
        if flock(descriptor, LOCK_EX | LOCK_NB) == 0 {
            _ = flock(descriptor, LOCK_SH)
            return false
        }
        // A failed flock upgrade may remove the previous shared lock. Rejoin
        // under the desktop lease before checking the recipient at commitment.
        guard errno == EWOULDBLOCK, flock(descriptor, LOCK_SH | LOCK_NB) == 0,
              hasReceiver(holder, pid: pid, for: scope) else { return false }
        close(descriptor)
        descriptor = -1
        return true
    }

    /// Run the last-holder decision while its exclusive marker is still held.
    /// Joins and last-holder actions serialize on the short desktop write lease.
    func retire(whenLast: () -> Void = {}) -> Retirement {
        guard descriptor >= 0 else { return .unknown }
        defer { close(descriptor); descriptor = -1 }
        guard flock(descriptor, LOCK_EX | LOCK_NB) == 0 else {
            return errno == EWOULDBLOCK ? .peer : .unknown
        }
        whenLast()
        // Retire is called under the desktop write lock. A driver cannot
        // already be opening this inode for a new turn while it is unlinked.
        _ = unlink(path)
        _ = unlink(path + ".handoff")
        return .last
    }

    deinit {
        if descriptor >= 0 { close(descriptor) }
        if ticketDescriptor >= 0 { close(ticketDescriptor) }
    }
}
