// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY/RESOURCE: resolve and retain the exact original target only after operation step admission.
@MainActor enum ResolveNativeTargetPass {
    static func run(_ command: NativeUnitCommand, op: NativeOperation, access: NativeControlAccess) throws
        -> ResolvedNativeTarget
    {
        let bound = command.target, id = command.primitiveID
        try access.sharing.checkAvailable()
        try op.check(write: true)
        // Resolve the live contract only after step deduplication.
        // A completed step remains retrievable if a later inspect
        // found different declarations or the action closed its UI.
        guard let contract = access.contracts.primitiveContracts(op.token).first(where: { $0.id == id }) else {
            throw DriverError("unknown native primitive", code: .invalidRequest)
        }
        let binding: NativeInputBinding
        if let popup = op.presentedPopupPress {
            guard contract.click == .presentedPopupPress, case .action(kAXPressAction, nil) = contract.unit,
                command.kind == "native_action", !command.foreground, contract.within.isEmpty,
                contract.actuator == nil, contract.receiver == nil, contract.basis.isEmpty
            else { throw DriverError("the original popup Press contract changed", code: .invalidRequest) }
            try popup.requireCurrent(bound)
            binding = .init(wire: popup.binding, blocked: [], node: popup.binding["node"] as? String)
        } else if contract.click?.usesPopupScope == true {
            // A popup's point and owner are qualified by popupScope, not by
            // ordinary element membership.
            binding = try access.scopes.inputBinding(bound)
        } else {
            // This synchronous admission also supplies the first boundary.
            // Only local reference retention and the preview intervene.
            binding = try access.scopes.inputBinding(bound, input: true, addressedAction: contract.addressedAction)
        }
        guard contract.node == binding.node else {
            throw DriverError("native primitive belongs to a different target", code: .staleTarget)
        }
        guard binding.blocked.isEmpty else {
            throw DriverError("A modal dialog blocks the requested target.", code: .blockedByModal)
        }
        if command.kind == "prepare_receiver", contract.click == nil {
            guard contract.preparationOptions.contains(.background) else {
                throw DriverError("selected native primitive did not offer this preparation", code: .invalidRequest)
            }
        }
        try op.bindInputTarget(bound, within: contract.within) {
            var releases = [() -> Void]()
            for ref in contract.within + (binding.node.map { [$0] } ?? []) {
                guard let release = access.objects.retainNode(ref) else {
                    releases.reversed().forEach { $0() }
                    return nil
                }
                releases.append(release)
            }
            return { releases.reversed().forEach { $0() } }
        }
        if op.presentedPopupPress == nil {
            access.scopes.aimPointer(bound, intent: op.request, receiver: contract.receiver?.reference)
        }
        if let actuator = contract.actuator {
            for ref in Set(actuator.references) { try op.retainInputReference(ref) { access.objects.retainNode(ref) } }
        }
        if let receiver = contract.receiver {
            try op.retainInputReference(receiver.reference) { access.objects.retainNode(receiver.reference) }
        }
        let menuClick: NativeMenuUnit?
        switch (contract.unit, contract.click?.routeFamily) {
        case (.menuAction, .some), (.pointer(.click), NativeMenuCommandPolicy.pointerFamily?):
            menuClick = try access.units.menuUnit(bound, within: contract.within)
        default: menuClick = nil
        }
        return ResolvedNativeTarget(contract: contract, binding: binding, menuClick: menuClick)
    }
}
