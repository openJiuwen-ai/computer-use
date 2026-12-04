// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// The handshake chooses one Quartz endpoint. A gesture uses that same endpoint
/// for its complete packet sequence, including releases after cancellation.
final class NativeDesktopEventEndpoint: @unchecked Sendable {
    enum Route {
        case shared
        case isolated(@Sendable () throws -> Void)
    }

    private let verify: (@Sendable () throws -> Void)?
    private let tap: CGEventTapLocation
    private let transport: NativeInputActivity.Transport
    private let mechanism: String
    private let submit: @Sendable (CGEvent, CGEventTapLocation) -> Void
    // Normal posts and deadline releases share the same sticky login revocation.
    private let lock = NSLock()
    private var revoked: Error?

    init(_ route: Route, submit: @escaping @Sendable (CGEvent, CGEventTapLocation) -> Void = { $0.post(tap: $1) }) {
        self.submit = submit
        switch route {
        case .shared:
            verify = nil
            tap = .cghidEventTap
            transport = .globalHID
            mechanism = "CGEvent.post.cghidEventTap"
        case .isolated(let validate):
            verify = validate
            tap = .cgSessionEventTap
            transport = .sessionEvent
            mechanism = "CGEvent.post.cgSessionEventTap"
        }
    }

    func requireCurrent() throws { try lock.withLock { try checkLogin() } }

    private func checkLogin() throws {
        if let revoked { throw revoked }
        do { try verify?() }
        catch {
            revoked = error
            throw error
        }
    }

    var canRelease: Bool { (try? requireCurrent()) != nil }
    var isIsolated: Bool { verify != nil }
    var isRevoked: Bool { lock.withLock { revoked != nil } }

    /// The held-drag watchdog can fire while MainActor is blocked in an AX read.
    func submitCurrent(_ event: CGEvent) throws {
        try lock.withLock {
            try checkLogin()
            submit(event, tap)
        }
    }

    @MainActor func post(_ event: CGEvent, device: NativeInputActivity.Device, beforeSubmit: () throws -> Void = {}) throws {
        let activity = NativeInputActivity.begin(device: device, transport: transport, mechanism: mechanism, event: event)
        // Sampling can call WindowServer. Check *after* sampling and before the
        // native call, while a refusal still proves this packet was not sent.
        do {
            try beforeSubmit()
            try submitCurrent(event)
        } catch {
            activity?.returned(nativeInvoked: false)
            throw error
        }
        activity?.returned()
    }
}
