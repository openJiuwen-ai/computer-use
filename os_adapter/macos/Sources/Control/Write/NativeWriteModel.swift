// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

extension NativePrimitiveContract {
    /// Only an addressed action can use the retained local-menu path for
    /// membership. Resolution and every later live boundary use the same rule.
    var addressedAction: Bool {
        if case .action = unit { return true }
        return false
    }
}

struct ResolvedNativeTarget {
    let contract: NativePrimitiveContract
    let binding: NativeInputBinding
    // The boundary, preparation and dispatch borrow the same menu path for this step only.
    var menuClick: NativeMenuUnit?
}

@MainActor struct NativeWriteRequest {
    let operation: NativeOperation
    let step: Int64
    let command: NativeUnitCommand
}
