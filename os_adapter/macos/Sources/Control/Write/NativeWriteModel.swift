// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

struct ResolvedNativeTarget {
    let contract: NativePrimitiveContract
    let binding: (wire: [String: Any], blocked: [String], node: String?)
    // The boundary, preparation and dispatch borrow the same menu path for this step only.
    var menuClick: NativeMenuUnit?
}

@MainActor struct NativeWriteRequest {
    let operation: NativeOperation
    let step: Int64
    let command: NativeUnitCommand
}
