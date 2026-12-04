// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Only gestures physically equivalent to the requested object action may use
/// an element click. Named actions retain the original resolved declaration.
struct IsolatedClickAction {
    let name: String
    let requestedName: String?

    static func primaryClick(for action: String, role: String) -> Bool {
        let menus = [kAXPopUpButtonRole, kAXMenuButtonRole, kAXMenuBarItemRole]
        if action == kAXShowMenuAction { return menus.contains(role) }
        return action == kAXPressAction && (menus + [kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole,
                                                      kAXMenuItemRole, "AXLink"]).contains(role)
    }

    static func resolve(
        requestedName: String?, resolveName: (String) throws -> String?
    ) throws -> Self {
        guard let requestedName else { return Self(name: kAXShowMenuAction, requestedName: nil) }
        guard let name = try resolveName(requestedName) else {
            throw DriverError("the original object does not advertise the requested action", code: .unsupportedOperation)
        }
        return Self(name: name, requestedName: requestedName)
    }

    /// Read the original opener after its mouse pair. No input is replayed here.
    @MainActor static func confirmMenu(
        until deadline: TimeInterval, check: () throws -> Void, presented: () throws -> Bool,
        refresh: () throws -> Void, now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        pause: () async throws -> Void = { try await Task.sleep(for: .milliseconds(15)) }
    ) async throws -> Bool {
        try check()
        if try presented() { return true }
        guard now() < deadline else { return false }
        // Some providers publish a renderer-side DOM change only after a fresh
        // accessibility hit. The returned hit is not proof that the menu opened.
        try refresh()
        while now() < deadline {
            try check()
            if try presented() { return true }
            try await pause()
        }
        return false
    }

    /// The opener can change while being brought to the front.
    func alreadySatisfied(
        role: String?, resolveName: (String) throws -> String?, menuPresented: () throws -> Bool
    ) throws -> Bool {
        if let requestedName, try resolveName(requestedName) != name {
            throw DriverError("the original object's action declaration changed", code: .staleTarget)
        }
        if name == kAXShowMenuAction, try menuPresented() { return true }
        guard let role, Self.primaryClick(for: name, role: role) else {
            throw DriverError("the requested action has no qualified foreground gesture", code: .unsupportedOperation)
        }
        return false
    }
}

/// A menu became open after pointer preparation but before its first press.
struct IsolatedMenuAlreadyOpen: Error {}
