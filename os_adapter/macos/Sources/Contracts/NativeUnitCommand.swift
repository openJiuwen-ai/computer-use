// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// The write envelope references a contract already bound by inspect. Live
/// receiver/selection/geometry checks belong to the selected native unit, not
/// a client-supplied copy of InputContext. Shared with the wire contract tests.
struct NativeUnitCommand {
    let value: [String: Any]
    let kind: String
    let primitiveID: String
    let target: [String: Any]
    let foreground: Bool

    init(_ raw: Any?) throws {
        value = try object(raw, keys: ["kind", "primitiveId", "target", "foreground"])
        kind = try string(value["kind"], label: "kind")
        guard
            [
                "native_action", "native_selection", "native_text_edit", "native_value_replace", "key_sequence",
                "clipboard_paste", "pointer_sequence", "native_scroll", "prepare_receiver", "launch_application", "global_input",
                "app_drag"
            ].contains(kind)
        else { throw DriverError("unknown native unit", code: .invalidRequest) }
        primitiveID = try string(value["primitiveId"], label: "primitiveId")
        let launch = kind == "launch_application"
        target = try nativeOperationTarget(value["target"], application: launch)
        foreground = try boolean(value["foreground"], label: "foreground")
        guard (kind == "global_input") == NativeGlobalTarget.isGlobal(target),
            kind != "global_input" || primitiveID == "global" && !foreground
        else { throw DriverError("global input uses its direct primitive only", code: .invalidRequest) }
        guard kind != "app_drag" || primitiveID == "app_drag" else {
            throw DriverError("application drag uses its direct primitive only", code: .invalidRequest)
        }
        guard !foreground else {
            throw DriverError("object input cannot acquire the user's foreground", code: .invalidRequest)
        }
    }
}
