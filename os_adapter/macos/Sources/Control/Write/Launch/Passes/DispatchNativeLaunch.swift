// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// The installation lease spans Spotlight preparation and the single launch dispatch.
@MainActor enum DispatchNativeLaunchPass {
    static func run(_ op: NativeOperation, command: NativeUnitCommand, access: NativeLaunchAccess) async -> NativeExecutionReceipt
    {
        let receipt = NativeExecutionReceipt(
            target: command.target, detail: "Application launch pending.", confirmation: "notRequested",
            onEffect: access.recordEffect)
        do {
            try access.sharing.checkAvailable()
            try op.check(write: true)
            guard
                let contract = access.contracts.primitiveContracts(op.token).first(where: {
                    $0.id == command.primitiveID
                }), case .launch(let installation) = contract.unit,
                try access.directory.installation(command.target).identity == installation
            else { throw DriverError("unknown or changed installation launch contract", code: .staleTarget) }
            let unit = NativeLaunchUnit(
                installation: installation, discovery: access.discovery, activateOnLaunch: op.request.activateOnLaunch)
            let launch = try await unit.perform(
                check: {
                    try access.sharing.checkAvailable()
                    try op.check(write: true)
                    try RequestDiagnostics.checkCancellation()
                },
                onDispatch: {
                    try op.check(write: true)
                    try RequestDiagnostics.checkCancellation()
                    receipt.dispatch = "unknown"
                    op.recordInputDispatch()
                    access.recordEffect()
                    access.directory.recordLaunch(nil, for: installation)
                },
                spotlightReceipt: op.request.preferSpotlight ? receipt : nil,
                opened: { access.directory.recordLaunch($0, for: installation) })
            receipt.dispatch = launch.launched ? "dispatched" : "notDispatched"
            receipt.application = launch.application
            receipt.confirmation = "confirmed"
            if launch.launched {
                receipt.detail = op.request.activateOnLaunch
                    ? "The selected application started. Foreground activation was requested."
                    : "The selected application started."
                if let spotlight = launch.spotlight { receipt.detail += " " + spotlight.rawValue }
            } else {
                receipt.detail = "The selected installation is already running; no launch or activation was sent."
            }
        } catch { receipt.recordFailure(error) }
        return receipt
    }
}
