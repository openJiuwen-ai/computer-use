// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Opaque selections survive focus/title changes, but never a closed root or process restart.
@MainActor final class AppSelections {
    struct Entry {
        let id: String
        let owner: NSRunningApplication
        let root: String?
    }
    private var entries = [String: Entry]()
    private let namespace = UUID().uuidString
    private let validateOwner: (NSRunningApplication) throws -> Void

    init(validateOwner: @escaping (NSRunningApplication) throws -> Void = { try BackgroundTarget($0).validate() }) {
        self.validateOwner = validateOwner
    }

    func entry(_ id: String) throws -> Entry {
        guard let entry = entries[id] else {
            throw DriverError(
                "App id is unknown or expired; window references are not App ids", code: .staleTarget,
                next: """
                    use list_apps() and app(id) on the same Computer, then app.read(window=window_ref) \
                    for a window on that application
                    """)
        }
        try validateOwner(entry.owner)
        return entry
    }

    func get(owner: NSRunningApplication, root: String?) -> Entry {
        if let existing = entries.values.first(where: { $0.owner.isEqual(owner) && $0.root == root }) {
            return existing
        }
        let id = "app:\(namespace):\(entries.count)"
        let entry = Entry(id: id, owner: owner, root: root)
        entries[id] = entry
        return entry
    }
}
