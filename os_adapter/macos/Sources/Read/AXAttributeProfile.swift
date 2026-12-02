// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Native attribute names are read-only query data, not an execution capability
/// allowlist. Keep request-size/name validation without restricting inspection
/// to the fields used by the default presentation profile.
enum AXAttributeProfile {
    static func attribute(_ name: String) -> Bool {
        name.hasPrefix("AX") && name.utf16.count > 2 && name.utf16.count <= 256
            && !name.unicodeScalars.contains { CharacterSet.controlCharacters.contains($0) }
    }
    static let defaultWritableFields = ["settable.AXFocused", "settable.AXValue", "settable.AXSelectedText"]
    private static let explicitSelectionFields = ["settable.AXSelectedChildren", "settable.AXSelectedRows", "settable.AXSelected"]

    static func writableAttribute(_ field: String) -> String? {
        guard defaultWritableFields.contains(field) || explicitSelectionFields.contains(field) else { return nil }
        return String(field.dropFirst("settable.".count))
    }

    static func selectionProbe(role: String?, isRoot: Bool, requested: [String]) -> (String, String)? {
        guard requested.contains("AXSelected") else { return nil }
        let attribute: String
        switch role {
        case "AXTable", "AXOutline": attribute = "AXSelectedRows"
        case "AXRow" where isRoot: attribute = "AXSelected"
        default: return nil
        }
        let key = "settable." + attribute
        return requested.contains(key) ? nil : (key, attribute)
    }

    static func field(_ name: String) -> Bool {
        attribute(name) || writableAttribute(name) != nil
    }
}

/// Supplemental relation needed when a sampled row leaves selection to its owner.
/// Explicitly requested relations remain entirely under the caller's query.
struct AXOwnerSelectionRead {
    private let requested: Bool
    private var rowsWithoutState = Set<String>()

    init(fields: [String], followed: Set<String>, relations: [String]) {
        requested = fields.contains("AXSelected") && followed.contains("AXRows") && !relations.contains("AXSelectedRows")
    }

    mutating func sampled(_ id: String, role: String, values: [String: Any]) {
        if requested && role == "AXRow" && values["AXSelected"] as? Bool == nil {
            rowsWithoutState.insert(id)
        }
    }

    func considers(role: String) -> Bool { requested && (role == "AXTable" || role == "AXOutline") }
    func needsSelection(for rows: [String]) -> Bool { !rowsWithoutState.isDisjoint(with: rows) }
}
