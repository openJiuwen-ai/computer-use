// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A possible AXShowMenu effect is attributable only to a newly tracked
/// popup attached to a container of the original addressed opener.
@MainActor struct NativeMenuOpenObservation {
    static func restoreWhilePending(
        isPending: @MainActor () -> Bool, observe: @MainActor () -> NativePresentedMenu.Proof?,
        restore: @MainActor (NativePresentedMenu.Proof) async -> Bool,
        pause: @MainActor () async throws -> Void = { try await Task.sleep(for: .milliseconds(15)) }
    ) async -> Bool {
        while isPending(), !Task.isCancelled {
            if let popup = observe() {
                guard isPending(), !Task.isCancelled else { return false }
                return await restore(popup)
            }
            guard isPending(), !Task.isCancelled else { return false }
            do { try await pause() } catch { return false }
        }
        return false
    }

    private let process: NativeProcessIdentity
    private let document: NativeMenuWindowOrder.Document
    private let containers: [AXUIElement]
    private let activity: [UInt32]

    static func capture(binding: [String: Any], scopes: any NativeScopeAccess, operation: NativeOperation) -> Self? {
        let activity = NativeUserWindowOrder.inputCounts()
        let limit = min(operation.deadline, RequestDiagnostics.deadline ?? .infinity)
        let query = boundedQuery(until: min(limit, ProcessInfo.processInfo.systemUptime + 0.09))
        guard let scope = binding["surface"] as? String, let retained = scopes.retainedWindowReadInput(scope),
            let source = scopes.retainedForegroundSource(binding), let opener = source.element,
            source.application.processIdentifier == retained.process.pid,
            NativeProcessIdentity.read(retained.process.pid) == retained.process,
            let window = query.parentWindow(opener),
            let document = NativeMenuWindowOrder.contextualDocument(
                opener, in: window, subrole: query.subrole, parentWindow: { _ in window }),
            document.id == retained.window,
            let containers = openerContainers(opener, document: window, query: query.menu),
            let rows = NativeUserWindowOrder.rows(), containsDocument(rows, document.id, retained.process.pid),
            !rows.contains(where: { NativePresentedMenu.isPopup($0, of: retained.process.pid) }),
            NativeUserWindowOrder.inputCounts() == activity
        else { return nil }
        return Self(process: retained.process, document: document, containers: containers, activity: activity)
    }

    static func openerContainers(
        _ opener: AXUIElement, document: AXUIElement, query: NativeMenuSurfaces.Query
    ) -> [AXUIElement]? {
        var chain = [opener]
        let deadline = query.now() + 0.05
        for _ in 0..<40 {
            guard query.now() < deadline, let child = chain.last else { return nil }
            query.configure(child)
            guard let parent = query.parent(child), !chain.contains(where: { CFEqual($0, parent) }) else { return nil }
            query.configure(parent)
            guard query.children(parent)?.contains(where: { CFEqual($0, child) }) == true else { return nil }
            if CFEqual(parent, document) { return chain }
            guard let role = query.role(parent), !role.isEmpty,
                ![kAXUnknownRole, kAXWindowRole, kAXSheetRole, kAXApplicationRole, kAXMenuRole,
                  kAXMenuItemRole, kAXMenuBarRole, kAXMenuBarItemRole, "AXPopover"].contains(role)
            else { return nil }
            chain.append(parent)
        }
        return nil
    }

    func matches(_ order: NativeMenuWindowOrder) -> Bool {
        guard let original = document.element, let expected = order.document.element else { return false }
        return process == order.owner && document.id == order.document.id && CFEqual(original, expected)
    }

    func isFreshAtDispatch() -> Bool {
        guard NativeUserWindowOrder.inputCounts() == activity, let rows = NativeUserWindowOrder.rows()
        else { return false }
        return Self.containsDocument(rows, document.id, process.pid)
            && !rows.contains { NativePresentedMenu.isPopup($0, of: process.pid) }
            && NativeUserWindowOrder.inputCounts() == activity
    }

    func current(
        operation: NativeOperation, sampledRows: [[String: Any]]? = nil,
        isActive: @escaping @MainActor () -> Bool = { true }
    ) -> NativePresentedMenu.Proof? {
        let now = { ProcessInfo.processInfo.systemUptime }
        let deadline = min(operation.deadline, RequestDiagnostics.deadline ?? .infinity, now() + 0.12)
        func canObserve() -> Bool {
            isActive() && now() < deadline && (try? operation.check(write: true)) != nil
                && (try? RequestDiagnostics.checkCancellation()) != nil
        }
        guard canObserve(), NativeUserWindowOrder.inputCounts() == activity,
            let original = document.element, let rows = sampledRows ?? NativeUserWindowOrder.rows(),
            Self.containsDocument(rows, document.id, process.pid)
        else { return nil }
        let query = Self.boundedQuery(until: deadline, isActive: isActive).menu
        guard let proof = NativePresentedMenu.current(
            pid: process.pid, localDocument: original, rows: { rows }, query: query
        ), proof.process == process, let parent = query.parent(proof.menu),
            containers.contains(where: { CFEqual($0, parent) }), canObserve(),
            NativeUserWindowOrder.inputCounts() == activity,
            let currentRows = NativeUserWindowOrder.rows(),
            Self.containsDocument(currentRows, document.id, process.pid),
            currentRows.filter({ NativePresentedMenu.isPopup($0, of: process.pid) }).map({
                ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value
            }) == [proof.popup], canObserve(),
            NativeUserWindowOrder.inputCounts() == activity
        else { return nil }
        return proof
    }

    static func boundedQuery(
        until deadline: TimeInterval, isActive: @escaping @MainActor () -> Bool = { true },
        base: NativeMenuSurfaces.Query = .init(),
        configure: @escaping @MainActor (AXUIElement, Float) -> AXError = { AXMessaging.configure($0, timeout: $1) }
    ) -> (
        menu: NativeMenuSurfaces.Query, parentWindow: (AXUIElement) -> AXUIElement?, subrole: (AXUIElement) -> String?
    ) {
        // Bound each AX read by the time remaining in this observation.
        func bounded<Value>(_ element: AXUIElement, _ read: () -> Value?) -> Value? {
            guard isActive() else { return nil }
            let limit = min(deadline, ProcessInfo.processInfo.systemUptime + 0.025)
            return try? AXMessaging.read(element, until: limit, configureTimeout: { configure($0, $1) }, read)
        }
        var query = base
        query.configure = { _ in }
        query.role = { target in bounded(target) { base.role(target) } }
        query.parent = { target in bounded(target) { base.parent(target) } }
        query.children = { target in bounded(target) { base.children(target) } }
        query.frame = { target, pid in bounded(target) { base.frame(target, pid) } }
        query.hit = { target, point in bounded(target) { base.hit(target, point) } }
        return (query,
                { target in bounded(target) { AXAccess.element(target, kAXWindowAttribute) } },
                { target in bounded(target) { AXAccess.read(target, kAXSubroleAttribute).value as? String } })
    }

    private static func containsDocument(_ rows: [[String: Any]], _ id: CGWindowID, _ pid: pid_t) -> Bool {
        rows.contains {
            ($0[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid
                && ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == id
        }
    }
}
