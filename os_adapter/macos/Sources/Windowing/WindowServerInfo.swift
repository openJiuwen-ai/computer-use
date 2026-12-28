// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import CoreGraphics

/// A single-window query can omit an existing ordered-out/auxiliary window.
/// Absence from that query is not evidence that its lifetime has ended.
enum WindowServerInfo {
    enum Presence {
        case present([String: Any])
        case absent
        case unavailable
    }

    /// Raw WindowServer visibility evidence, before any application, alpha or
    /// geometry filtering. A missing optional IsOnscreen key is not false.
    /// Only a successful complete on-screen catalogue proves an ID absent.
    static func onScreenWindows(
        query: (CGWindowListOption, CGWindowID) -> [[String: Any]]? = {
            CGWindowListCopyWindowInfo($0, $1) as? [[String: Any]]
        }
    ) -> Set<CGWindowID>? {
        guard let rows = query(.optionOnScreenOnly, kCGNullWindowID) else { return nil }
        var ids = Set<CGWindowID>()
        for row in rows {
            guard let id = row[kCGWindowNumber as String] as? NSNumber else { return nil }
            ids.insert(id.uint32Value)
        }
        return ids
    }

    /// A successful complete catalogue can establish absence. A failed API
    /// cannot; keep this distinction for historical native-window lifetimes.
    static func read(
        _ id: CGWindowID,
        describe: (CGWindowID) -> [[String: Any]]? = exactDescription,
        query: (CGWindowListOption, CGWindowID) -> [[String: Any]]? = {
            CGWindowListCopyWindowInfo($0, $1) as? [[String: Any]]
        }
    ) -> Presence {
        func matching(_ rows: [[String: Any]]) -> [String: Any]? {
            rows.first { ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == id }
        }
        if let direct = query(.optionIncludingWindow, id), let found = matching(direct) { return .present(found) }
        // Auxiliary windows can have an exact description even when the
        // ordered list omits them. A missed ID alone cannot prove absence.
        if let descriptions = describe(id), let found = matching(descriptions) { return .present(found) }
        guard let all = query(.optionAll, kCGNullWindowID) else { return .unavailable }
        return matching(all).map(Presence.present) ?? .absent
    }

    private static func exactDescription(_ id: CGWindowID) -> [[String: Any]]? {
        descriptions([id])
    }

    static func descriptions(_ windows: [CGWindowID]) -> [[String: Any]]? {
        // Quartz takes an array of raw CGWindowID values, not CFNumber objects.
        var values = windows.filter { $0 != kCGNullWindowID }.map { UnsafeRawPointer(bitPattern: UInt($0)) }
        guard !values.isEmpty, let ids = CFArrayCreate(nil, &values, values.count, nil) else { return nil }
        return CGWindowListCreateDescriptionFromArray(ids) as? [[String: Any]]
    }

    static func window(
        _ id: CGWindowID,
        describe: (CGWindowID) -> [[String: Any]]? = exactDescription,
        query: (CGWindowListOption, CGWindowID) -> [[String: Any]] = {
            CGWindowListCopyWindowInfo($0, $1) as? [[String: Any]] ?? []
        }
    ) -> [String: Any]? {
        // Asking the WindowServer for an ordered list can block for an
        // entire display tick. An exact ID needs no z-order. A conflicting
        // owner remains visible to the caller, and a missing record still
        // gets the direct and complete catalogue fallbacks.
        if let row = describe(id)?.first(where: { ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == id }) {
            return row
        }
        if case .present(let row) = read(id, describe: { _ in nil }, query: { query($0, $1) }) { return row }
        return nil
    }
}
