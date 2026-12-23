// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Construct only the explicitly requested native unit from the original registry.
/// Fact queries do not obtain a complete execution owner through this view.
@MainActor protocol NativeInputUnitAccess: AnyObject {
    func receiverRelation(
        _ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver?
    ) throws -> NativeReceiverRelation?
    func checkInputContextReceiver(
        _ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver,
        optionalFocusRow: AXUIElement?
    ) throws
    func actionContextUnit(_ binding: [String: Any], action: String) throws -> (any NativeApplicationContextInput)?
    func keyboardUnit(
        _ source: NativeUnitTarget, actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver?
    ) throws -> NativeKeyboardUnit
    func applicationKeyboardUnit(_ binding: [String: Any]) throws -> NativeApplicationKeyboardUnit?
    func selectedTextUnit(
        _ source: NativeUnitTarget, actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver?
    ) throws -> NativeSelectedTextUnit
    func elementPointerUnit(_ source: NativeUnitTarget, actuator: NativeInspectQuery.Actuator?) throws
        -> NativeElementPointerUnit
    func popupPointerUnit(_ binding: [String: Any], qualification: NativePopupPointerQualification) throws
        -> any NativePopupPointerInput
    func menuUnit(_ binding: [String: Any], within: [String]) throws -> NativeMenuUnit
    func scrollUnit(_ binding: [String: Any], actuator: NativeInspectQuery.Actuator) throws -> NativeScrollUnit
}

extension NativeInputUnitAccess {
    func checkInputContextReceiver(
        _ binding: [String: Any], actuator: NativeInspectQuery.Actuator?, receiver: NativeInspectQuery.Receiver,
        optionalFocusRow: AXUIElement?
    ) throws {
        _ = try receiverRelation(binding, actuator: actuator, receiver: receiver)
    }

    func actionContextUnit(_ binding: [String: Any], action: String) throws -> (any NativeApplicationContextInput)? { nil }
    func applicationKeyboardUnit(_ binding: [String: Any]) throws -> NativeApplicationKeyboardUnit? { nil }
    func popupPointerUnit(_ binding: [String: Any], qualification: NativePopupPointerQualification) throws
        -> any NativePopupPointerInput
    { NativePopupPointerUnit(element: try elementPointerUnit(.live(binding), actuator: nil), qualification: qualification) }
    func elementPointerUnit(_ source: NativeUnitTarget) throws -> NativeElementPointerUnit {
        try elementPointerUnit(source, actuator: nil)
    }
    func menuUnit(_ binding: [String: Any]) throws -> NativeMenuUnit { try menuUnit(binding, within: []) }
}
