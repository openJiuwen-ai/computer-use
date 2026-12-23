// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A click can change an embedded dialog without publishing a window or
/// posting an AX notification. Compare two live walks, including presentation
/// changes on the same objects. Only a revision leaves the driver. Evidence
/// is discarded with this click and cannot authorize an input.
@MainActor final class NativeResponseEvidence {
    // Bound comparisons independently of the directory's 512-node walk.
    // Leave room for ordinary groups and labels around a 160-control form.
    static let nodeLimit = 256
    nonisolated static let fields = [
        "AXSubrole", "AXRoleDescription", "AXTitle", "AXDescription", "AXValue", "AXHelp", "AXPlaceholderValue",
        "AXEnabled", "AXExpanded", "AXSelected", "AXHidden", "AXModal", "AXPosition", "AXSize", "AXFocused",
        "AXIdentifier", "AXElementBusy", "AXDisclosing", "AXHasPopup", "AXValueDescription"
    ]

    struct Request {
        let window: String
        let publish: (Sample) -> Void
    }

    struct Sample: Equatable {
        let process: NativeProcessIdentity
        let roots: [AXUIElement]
        let focus: [AXUIElement]
        let roles: [AXUIElement: String]
        let children: [AXUIElement: [AXUIElement]]
        let display: [AXUIElement: NSArray]
    }

    private var previous: Sample?
    private var revision: String?

    func clear() {
        previous = nil
        revision = nil
    }

    /// An optional comparison must never take time away from discovering
    /// another window. Query only after discovery, in small, joined groups.
    static func display(
        _ root: AXUIElement, children: [AXUIElement: [AXUIElement]], otherWindows: Set<AXUIElement>,
        until deadline: TimeInterval, query: NativeWindowQueryAPI
    ) throws -> [AXUIElement: NSArray]? {
        guard let batch = query.batch else { return nil }
        // The directory covers the app. Display verification belongs only
        // to the original window and must never expand its observation.
        var scanned = Set<AXUIElement>(), pending = [root]
        while let node = pending.popLast() {
            guard scanned.insert(node).inserted else { continue }
            guard scanned.count <= nodeLimit, !otherWindows.contains(node), let edges = children[node] else {
                return nil
            }
            pending.append(contentsOf: edges)
        }
        let end = min(deadline, RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.06)
        let nodes = Array(scanned)[...]
        var peers = AXPeerRead.Page(), result = [AXUIElement: NSArray]()
        var characters = 0
        for index in nodes.indices {
            try RequestDiagnostics.checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < end else { return nil }
            let element = nodes[index]
            let raw: CFArray?
            if let read = query.peerQuery,
                let packet = try peers.take(
                    index, from: nodes, until: end, demand: .response, eligible: { _ in true }, query: read)
            {
                raw = packet.response
            } else {
                raw = try AXMessaging.read(element, until: end, configureTimeout: query.configureMessaging) {
                    let (status, values) = batch(element, fields)
                    return status == .success ? values : nil
                }
            }
            guard let raw, CFArrayGetCount(raw) == fields.count else { return nil }
            let row = raw as NSArray
            for value in row {
                let object = value as CFTypeRef
                let type = CFGetTypeID(object)
                switch type {
                case CFStringGetTypeID():
                    characters += CFStringGetLength(unsafeDowncast(object, to: CFString.self))
                    guard characters <= 65536 else { return nil }
                case AXValueGetTypeID():
                    let slot = unsafeDowncast(object, to: AXValue.self)
                    if AXValueGetType(slot) == .axError {
                        var error = AXError.failure
                        guard AXValueGetValue(slot, .axError, &error),
                            error == .noValue || error == .attributeUnsupported
                        else { return nil }
                    }
                case CFNumberGetTypeID(), CFBooleanGetTypeID(), AXUIElementGetTypeID(): break
                default: return nil
                }
            }
            result[element] = row
        }
        return result
    }

    func record(_ sample: Sample) -> String {
        if let revision, previous == sample { return revision }
        previous = sample
        let token = UUID().uuidString
        revision = token
        return token
    }
}
