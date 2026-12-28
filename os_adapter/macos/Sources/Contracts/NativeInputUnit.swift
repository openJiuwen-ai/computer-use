// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Closed set of native contracts. Only declaration formatting lives here;
/// readiness sampling and execution stay with the selected route.
enum NativeInputUnit: Equatable {
    case action(String, String?)
    case menuAction(String, String?)
    case selection(NativeSelectionContract)
    case textValue(NativeElementControl.TextValueContract)
    case selectedText(NativeSelectedTextUnit.Contract)
    case literalSelection
    case documentText(NativeDocumentTextEdit.Contract)
    case receiverContext(NativeReceiverPreparation.Contract)
    case cellSelection(NativeCellSelectionPreparation.Contract)
    case pointerFocus(NativePointerFocusUnit.TargetKind)
    case keyboard(
        NativeKeyboardIntent.Kind, NativeReplacementUnit.Selection? = nil,
        NativeKeyboardInterpreterEvidence.Policy = .existing)
    case windowPointKey
    case presentedMenuKey(NativePresentedMenu.Proof)
    case applicationCommand(NativeApplicationKeyboardUnit.Command)
    case pointer(NativePointerIntent.Kind)
    case scroll
    case launch(NativeInstallation)

    func declaration(id: String, supported: Bool, readiness: NativeReadiness) -> [String: Any] {
        let options = supported ? readiness.preparationOptions : []
        var wire: [String: Any] = [
            "id": id, "channel": "object",
            "supported": supported ? "yes" : "no",
            "readiness": readiness.state,
            "pending": readiness.pending,
            "backgroundPreparation": options.contains(.background) ? "yes" : "no",
            "preparationOptions": options.map(\.rawValue), "globalInput": "no",
            "preparationImpact": preparationImpact
        ]
        switch self {
        case .launch: wire["unit"] = "launch_application"
        case .selection: wire["unit"] = "native_selection"
        case .action(let name, let description), .menuAction(let name, let description):
            wire["unit"] = "native_action"
            var action = ["name": name]
            if let description { action["description"] = description }
            wire["action"] = action
        case .textValue(let contract): wire["unit"] = contract.unit
        case .documentText, .literalSelection: wire["unit"] = "native_text_edit"
        case .selectedText(let contract):
            wire["unit"] = "native_text_edit"
            if contract.webKitRange == nil || contract.webKitRange?.markedField != nil { wire["channel"] = "editor" }
        case .receiverContext, .cellSelection:
            wire["unit"] = "prepare_receiver"
            wire["channel"] = "editor"
        case .scroll: wire["unit"] = "native_scroll"
        case .pointerFocus:
            wire["unit"] = "prepare_receiver"
            wire["channel"] = "pointer"
        case .keyboard(let kind, let replacement, _):
            wire["unit"] = kind.unit
            wire["channel"] = "keyboard"
            if kind == .replace, replacement == .structuredScalarShortcut, supported, readiness.ready {
                wire["keyboardEditing"] = kind.rawValue
            }
        case .applicationCommand, .presentedMenuKey, .windowPointKey:
            wire["unit"] = "key_sequence"
            wire["channel"] = "keyboard"
        case .pointer:
            wire["unit"] = "pointer_sequence"
            wire["channel"] = "pointer"
        }
        return wire
    }

    /// Potential preparation resources of this complete recipe, not evidence
    /// of effects and not permission to use a transport. Unknown stays local
    /// to this candidate and cannot veto another independent mechanism.
    private var preparationImpact: [String: String] {
        var value = ["mouse": "no", "keyboard": "no", "activation": "no", "clipboard": "no"]
        switch self {
        case .literalSelection: break
        case .textValue, .documentText, .selection, .cellSelection, .scroll, .launch, .applicationCommand, .presentedMenuKey: break
        case .selectedText(let contract):
            if contract.webKitRange == nil, contract.chromiumRange == nil { value["activation"] = "yes" }
        case .receiverContext:
            value["activation"] = "yes"
        case .action, .menuAction:
            value["activation"] = "unknown"
        case .windowPointKey: value["mouse"] = "yes"
        case .pointerFocus, .pointer:
            value["mouse"] = "yes"
            value["activation"] = "yes"
        case .keyboard(let kind, _, _):
            value["activation"] = "yes"
            // Whole-cell replacement may enter an editor with a pointer.
            if kind == .replace { value["mouse"] = "unknown" }
            if kind == .paste { value["clipboard"] = "yes" }
        }
        return value
    }
}
