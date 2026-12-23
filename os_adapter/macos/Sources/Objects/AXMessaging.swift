// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// A native request limit, separate from the whole observation/operation budget.
/// AX timeouts belong to the exact proxy object (not its provider or equal
/// proxies). Discovery may use shorter probes, so every mutation reconfigures
/// its recipient instead of inheriting the last observer's timeout.
enum AXMessaging {
    static let timeoutSeconds: Float = 2

    @discardableResult static func configure(_ element: AXUIElement, timeout: Float = timeoutSeconds) -> AXError {
        AXUIElementSetMessagingTimeout(element, timeout)
    }

    /// Bound a group of optional AX reads together. Running out of time
    /// withdraws only the optimization, never the underlying input.
    @MainActor static func sample<T>(
        for interval: TimeInterval, by deadline: TimeInterval = .infinity, _ inspect: () throws -> T?
    ) rethrows -> T? {
        let now = ProcessInfo.processInfo.systemUptime
        let limit = min(
            now + interval, deadline, RequestDiagnostics.deadline ?? .infinity,
            RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity)
        guard !Task.isCancelled, now < limit else { return nil }
        let budget = ObservationBudget(deadline: limit, startedAt: now, boundsAXReads: true)
        return try RequestDiagnostics.$observationBudget.withValue(budget) {
            let result = try inspect()
            return budget.canCollect() ? result : nil
        }
    }

    /// Only an explicitly optional read opts in. Root identity and directory
    /// getters precede tree collection, so they must share the same allowance.
    /// Expiry is missing evidence, never cancellation of the owning operation.
    static func optionalObservation<T>(
        _ element: AXUIElement, unavailable: T,
        configureTimeout: (AXUIElement, Float) -> AXError = configure, _ request: () -> T
    ) -> T {
        guard let budget = RequestDiagnostics.observationBudget, budget.boundsAXReads else { return request() }
        let remaining = budget.collectionDeadline - budget.clock()
        guard remaining >= 0.001,
              configureTimeout(element, Float(min(Double(timeoutSeconds), remaining))) == .success
        else { return unavailable }
        defer { _ = configureTimeout(element, timeoutSeconds) }
        let result = request()
        return budget.canCollect() ? result : unavailable
    }

    /// Give one read on this exact proxy the remaining time, including reads
    /// on child proxies obtained from a previously budgeted application root.
    @MainActor static func read<T>(
        _ element: AXUIElement, until deadline: TimeInterval,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        configureTimeout: (AXUIElement, Float) -> AXError = configure, _ request: () -> T?
    ) throws -> T? {
        try RequestDiagnostics.checkCancellation()
        let remaining = deadline - now()
        guard remaining >= 0.001, configureTimeout(element, Float(remaining)) == .success else { return nil }
        defer { _ = configureTimeout(element, timeoutSeconds) }
        let value = request()
        try RequestDiagnostics.checkCancellation()
        return now() < deadline ? value : nil
    }

    @MainActor static func performAction(
        allowCall: () -> Bool = { true }, _ element: AXUIElement, _ action: CFString, window: CGWindowID? = nil,
        timeout: Float = timeoutSeconds, onCall: () -> Void = {}
    ) -> AXError
    {
        let status = AXUIElementSetMessagingTimeout(element, timeout)
        guard status == .success else { return status }
        // A configuration error must not be treated as a returned action.
        return NativeInputActivity.accessibility(
            element, mechanism: action as String, focus: action as String == kAXRaiseAction, window: window, allowCall: allowCall
        ) {
            onCall()
            return AXUIElementPerformAction(element, action)
        }
    }

    // Retain the exact proxy for the one native call. The worker does not
    // query or mutate other driver state or reconfigure the proxy.
    private struct PendingMenuProxy: @unchecked Sendable {
        let element: AXUIElement

        func showMenu() -> AXError {
            AXUIElementPerformAction(element, kAXShowMenuAction as CFString)
        }
    }

    @MainActor static func performPendingMenuAction(
        _ element: AXUIElement, validate: @MainActor () throws -> Void, beforeCall: NativeUnitBoundary.Dispatch,
        whilePending: @MainActor (_ isPending: @escaping @MainActor () -> Bool) async -> Void
    ) async throws -> (status: AXError, called: Bool) {
        try RequestDiagnostics.checkCancellation()
        let effect = NativeInputActivity.beginAccessibility(element, mechanism: kAXShowMenuAction, focus: false)
        let proxy = PendingMenuProxy(element: element)
        let result: NativePendingMenuCall.Result
        do {
            result = try await NativePendingMenuCall.perform(
                deadline: RequestDiagnostics.deadline, authorize: {
                    try validate()
                    try preparePendingMenuProxy(beforeCall: beforeCall) { configure(element) }
                }, invoke: proxy.showMenu, whilePending: whilePending)
        } catch {
            effect?.returned(nativeInvoked: false)
            throw error
        }
        effect?.returned(
            nativeInvoked: result.called, status: result.called ? Int(result.status.rawValue) : nil,
            nativeInvokedAtNs: result.invokedAt, nativeReturnedAtNs: result.returnedAt)
        if !result.called { try RequestDiagnostics.checkCancellation() }
        return (result.status, result.called)
    }

    @MainActor static func preparePendingMenuProxy(
        beforeCall: NativeUnitBoundary.Dispatch, configure: @escaping () -> AXError
    ) throws {
        try RequestDiagnostics.checkCancellation()
        try beforeCall {
            // Final target reads may use a shorter timeout. Configure the exact
            // proxy after those reads and before recording requested input.
            let status = configure()
            guard status == .success else {
                throw NativeRouteUnavailable(description: "The native menu action could not be configured (AX \(status.rawValue)).")
            }
        }
    }

    @MainActor static func setAttributeValue(_ element: AXUIElement, _ attribute: CFString, _ value: CFTypeRef)
        -> AXError
    {
        setAttributeValue(element, attribute, value, onCall: {})
    }

    @MainActor static func setAttributeValue(
        _ element: AXUIElement, _ attribute: CFString, _ value: CFTypeRef, window: CGWindowID? = nil,
        timeout: Float = timeoutSeconds, onCall: () throws -> Void
    ) rethrows -> AXError
    {
        let status = configure(element, timeout: timeout)
        guard status == .success else { return status }
        try onCall()
        let focus = [
            kAXFocusedAttribute, kAXFocusedWindowAttribute, kAXMainAttribute, kAXMainWindowAttribute, kAXFrontmostAttribute
        ].contains(attribute as String)
        return NativeInputActivity.accessibility(element, mechanism: attribute as String, focus: focus, window: window) {
            AXUIElementSetAttributeValue(element, attribute, value)
        }
    }
}
