// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A sheet's editor can belong to a view service while Select All belongs to
/// the presenter's menu. Keep the service's focused-object proof when addressing the chord to the host.
@MainActor struct NativeHostedSelectAll {
    let recipient: NativeKeyboardRecipient
    private let sheet: AXUIElement
    private let field: AXUIElement
    private let menu: NativeApplicationKeyboardUnit
    private let command: NativeApplicationKeyboardUnit.Command

    static func capture(
        key: String, unit: NativeKeyboardUnit, state: NativeReceiverSnapshot, recipient: NativeKeyboardRecipient?,
        string: (AXUIElement, String) -> String? = { AXAccess.read($0, $1).value as? String },
        menu: (NSRunningApplication) -> NativeApplicationKeyboardUnit? = { app in
            AXAccess.element(AXUIElementCreateApplication(app.processIdentifier), kAXMenuBarAttribute).map {
                NativeApplicationKeyboardUnit(application: app, menu: $0)
            }
        }
    ) throws -> Self? {
        guard key == "super+a", unit.windowCommandScope, unit.element == nil, unit.receiverRelation == nil,
              let recipient, case .viewService(let scope) = recipient.remoteRoute,
              scope.process.pid == unit.application.processIdentifier, scope.window.pid == scope.process.pid,
              scope.window.id != 0, let field = recipient.remoteElement,
              sameReceiver(state, sheet: unit.window, field: field),
              string(unit.window, kAXRoleAttribute) == kAXSheetRole,
              let role = string(field, kAXRoleAttribute), [kAXTextFieldRole, kAXTextAreaRole].contains(role),
              string(field, kAXSubroleAttribute) != kAXSecureTextFieldSubrole,
              let menu = menu(unit.application) else { return nil }
        let command: NativeApplicationKeyboardUnit.Command?
        do { command = try menu.command(key) }
        catch let error as DriverError where error.code == .observationIncomplete || error.code == .inputUnavailable {
            try RequestDiagnostics.checkCancellation()
            return nil // An optional menu read cannot disqualify the original service transport.
        }
        guard let command, command.process == scope.process, identifiesSelectAll(menu, command) else { return nil }

        let host = NativeKeyboardRecipient(
            pid: scope.window.pid, window: scope.window.id, remoteElement: field, presenter: recipient.presenter,
            process: recipient.process, axWindow: recipient.axWindow, remoteRoute: recipient.remoteRoute,
            endpoint: recipient.endpoint, endpointProcess: recipient.endpointProcess)
        return Self(recipient: host, sheet: unit.window, field: field, menu: menu, command: command)
    }

    private static func sameReceiver(_ state: NativeReceiverSnapshot, sheet: AXUIElement, field: AXUIElement) -> Bool {
        state.foreground && state.window.map { CFEqual($0, sheet) } == true
            && state.focusedWindowRead?.value.map { CFEqual($0, sheet) } == true
            && state.rawFocusOwner.map { CFEqual($0, sheet) } == true && state.rawFocus.map { CFEqual($0, field) } == true
    }

    private static func identifiesSelectAll(_ menu: NativeApplicationKeyboardUnit,
                                            _ command: NativeApplicationKeyboardUnit.Command) -> Bool {
        guard let item = command.path.last, let title = menu.queries.read(item, kAXTitleAttribute).value as? String
        else { return false }
        return title == "Select All"
            || title == Bundle(for: NSMenu.self).localizedString(forKey: "Select All", value: nil, table: "MenuCommands")
    }

    func requireCurrent(_ state: NativeReceiverSnapshot) throws {
        let root = AXUIElementCreateApplication(command.process.pid)
        guard Self.sameReceiver(state, sheet: sheet, field: field),
              let currentMenu = menu.queries.read(root, kAXMenuBarAttribute).value, CFEqual(currentMenu, menu.menu),
              Self.identifiesSelectAll(menu, command) else {
            throw DriverError("the sheet's focused text field or its Select All command changed", code: .staleTarget)
        }
        try menu.requireCurrent(command)
    }
}
