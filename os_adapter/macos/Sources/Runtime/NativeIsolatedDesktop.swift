// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation
import Security

/// A B driver remains bound to the broker's graphical login for its entire lifetime.
/// A regular driver never joins this path, including after a failed B handshake.
@MainActor enum NativeIsolatedDesktop {
    struct Binding {
        let uid: uid_t
        let securitySession: SecuritySessionId

        func matches(quartz: [String: Any]?, uid currentUID: uid_t, securitySession currentSession: SecuritySessionId,
                     graphical: Bool) -> Bool {
            guard graphical, currentUID == uid, securitySession == currentSession, let quartz,
                  quartz[kCGSessionUserIDKey] as? uid_t == uid else { return false }
            func flag(_ key: String) -> Bool? {
                guard let value = quartz[key], CFGetTypeID(value as CFTypeRef) == CFBooleanGetTypeID() else { return nil }
                return value as? Bool
            }
            // Quartz omits the lock key on an unlocked session.
            return flag(kCGSessionLoginDoneKey) == true && flag(kCGSessionOnConsoleKey) == false
                && (quartz["CGSSessionScreenIsLocked"] == nil || flag("CGSSessionScreenIsLocked") == false)
        }

        func check() throws {
            var current: SecuritySessionId = 0
            var attributes = SessionAttributeBits()
            guard SessionGetInfo(callerSecuritySession, &current, &attributes) == errSecSuccess,
                  matches(quartz: CGSessionCopyCurrentDictionary() as? [String: Any], uid: geteuid(),
                          securitySession: current, graphical: attributes.contains(.sessionHasGraphicAccess)),
                  CGDisplayIsActive(CGMainDisplayID()) != 0
            else { throw DriverError("the dedicated graphical desktop is unavailable", code: .desktopUnavailable) }
        }
    }

    private static let environment = ProcessInfo.processInfo.environment
    static let isConfigured = environment["COMPUTER_USE_ISOLATED_DESKTOP"] != nil
        || environment["COMPUTER_USE_ISOLATED_UID"] != nil || environment["COMPUTER_USE_ISOLATED_SESSION"] != nil
    private static var endpoint: NativeDesktopEventEndpoint?
    static var isRevoked: Bool { endpoint?.isRevoked == true }

    static func bind() throws -> [String: Any] {
        guard isConfigured else {
            if endpoint == nil { endpoint = NativeDesktopEventEndpoint(.shared) }
            return [:]
        }
        guard environment["COMPUTER_USE_ISOLATED_DESKTOP"] == "1",
              let uid = environment["COMPUTER_USE_ISOLATED_UID"].flatMap(uid_t.init), uid != 0,
              let session = environment["COMPUTER_USE_ISOLATED_SESSION"].flatMap(SecuritySessionId.init), session != 0
        else { throw DriverError("missing dedicated graphical desktop identity", code: .desktopUnavailable) }
        let verified = Binding(uid: uid, securitySession: session)
        let selected = endpoint ?? NativeDesktopEventEndpoint(.isolated { try verified.check() })
        try selected.requireCurrent()
        endpoint = selected
        return ["isolatedDesktop": ["uid": uid, "securitySession": session]]
    }

    static func requireCurrent() throws {
        if let endpoint { try endpoint.requireCurrent() }
        else if isConfigured { throw DriverError("desktop handshake has not completed", code: .desktopUnavailable) }
    }

    static func requireCurrent(recording activity: NativeInputActivity.Effect?) throws {
        do { try requireCurrent() }
        catch {
            activity?.returned(nativeInvoked: false)
            throw error
        }
    }

    static func eventEndpoint() throws -> NativeDesktopEventEndpoint {
        guard let endpoint else { throw DriverError("desktop handshake has not completed", code: .desktopUnavailable) }
        return endpoint
    }

    /// Only an explicit capture RPC in B asks ScreenCaptureKit to decide access.
    /// Internal samples (e.g. click preparation) retain their passive preflight.
    static func mayEnumerateForCapture(
        requested: Bool, configured: Bool = isConfigured, preflight: () -> Bool = CGPreflightScreenCaptureAccess,
        verify: @MainActor () throws -> Void = { try requireCurrent() }
    ) throws -> Bool {
        guard requested && configured else { return preflight() }
        try verify()
        return true
    }

    static func capture<Value>(
        _ stage: String, configured: Bool = isConfigured, verify: @MainActor () throws -> Void = { try requireCurrent() },
        using service: @MainActor () async throws -> Value
    ) async throws -> Value {
        guard configured else { return try await service() }
        try verify()
        let result: Value
        do { result = try await service() }
        catch {
            let native = error as NSError
            diagnose(["kind": "isolated_capture", "stage": stage, "domain": native.domain, "code": native.code])
            if let refusal = WindowCaptureRefused.systemResponse(error) {
                throw WindowCaptureRefused(description: "\(stage): \(refusal.description) (\(native.domain) \(native.code))")
            }
            throw error
        }
        try verify()
        return result
    }

    /// This entry is used only by the one-shot, operator-invoked permission command.
    static func requestScreenCapture(
        configured: Bool = isConfigured, verify: () throws -> Void = { _ = try bind() },
        request: () -> Bool = CGRequestScreenCaptureAccess
    ) throws -> Bool {
        guard configured else {
            throw DriverError("request screen recording from the agent's dedicated desktop", code: .desktopUnavailable)
        }
        try verify()
        return request()
    }
}
