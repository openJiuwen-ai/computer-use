// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// The caller's complete, immutable intent belongs to the operation. A later
/// step selects a native contract; it cannot replace the payload or the intent.
/// Unit-specific parameter validation still runs before any preparation/input.
struct NativeIntent {
    let kind: String
    let parameters: [String: Any]
    let globalInput: Bool
    let activateOnLaunch: Bool
    let preferSpotlight: Bool
    let windowVisibility: Bool
    let windowCaptureCatalogue: Bool
    let windowCloseControl: Bool
    let windowCloseControlRecovery: Bool

    var isApplicationLifecycle: Bool { kind == "launch" || kind == "reopen" }

    var isPlainAddressedClick: Bool {
        kind == "click" && !globalInput && parameters.keys.allSatisfy { $0 == "button" || $0 == "count" }
            && (parameters["button"] as? String ?? "left") == "left" && (parameters["count"] as? Int ?? 1) == 1
    }

    init(_ raw: Any?, mode: String) throws {
        let keys = Set((raw as? [String: Any])?.keys.map { $0 } ?? [])
        let hasGlobalInput = keys.contains("globalInput")
        let value = try object(raw, keys: keys.intersection(
            ["kind", "parameters", "globalInput", "activateOnLaunch", "preferSpotlight"]))
        kind = try string(value["kind"], label: "intent.kind")
        activateOnLaunch = keys.contains("activateOnLaunch")
        if activateOnLaunch {
            guard kind == "launch", try boolean(value["activateOnLaunch"], label: "intent.activateOnLaunch")
            else { throw DriverError("activation on launch requires an explicit launch", code: .invalidRequest) }
        }
        preferSpotlight = keys.contains("preferSpotlight")
        if preferSpotlight {
            guard activateOnLaunch, try boolean(value["preferSpotlight"], label: "intent.preferSpotlight")
            else { throw DriverError("Spotlight requires a foreground launch", code: .invalidRequest) }
        }
        globalInput = hasGlobalInput ? try boolean(value["globalInput"], label: "intent.globalInput") : false
        guard !globalInput || mode == "write" && NativeGlobalInputKind(rawValue: kind) != nil
        else { throw DriverError("global input requires an explicit input intent", code: .invalidRequest) }
        guard var parameters = value["parameters"] as? [String: Any], JSONSerialization.isValidJSONObject(parameters),
            (mode == "read" && kind == "read")
                || (mode == "write"
                    && (globalInput || [
                        "click", "focus", "selectText", "insert", "replace", "paste", "key", "openMenu", "action", "scroll", "drag",
                        "launch", "reopen", "drag_begin", "drag_move", "drag_end"
                    ].contains(kind))),
            kind != "showWindow" || globalInput && Set(parameters.keys) == ["window"],
            !globalInput || NativeGlobalInputKind(rawValue: kind)?.requiresWindowPoint != true || parameters["windowPoint"] is [String: Any],
            globalInput || !["launch", "reopen", "focus"].contains(kind) || parameters.isEmpty
        else { throw DriverError("invalid operation intent or mode", code: .invalidRequest) }
        if let marker = parameters.removeValue(forKey: "windowCaptureCatalogue") {
            guard kind == "read", try boolean(marker, label: "windowCaptureCatalogue")
            else { throw DriverError("invalid window capture preparation", code: .invalidRequest) }
            windowCaptureCatalogue = true
        } else {
            windowCaptureCatalogue = false
        }
        if kind == "read", !parameters.isEmpty {
            guard Set(parameters.keys) == ["windowVisibility"],
                try boolean(parameters["windowVisibility"], label: "windowVisibility")
            else { throw DriverError("invalid read preparation", code: .invalidRequest) }
            windowVisibility = true
        } else {
            windowVisibility = false
        }
        let recovery = parameters.removeValue(forKey: "windowCloseControlRecovery")
        if let marker = parameters.removeValue(forKey: "windowCloseControl") {
            guard mode == "write", kind == "click", !globalInput, parameters.isEmpty,
                try boolean(marker, label: "windowCloseControl")
            else { throw DriverError("window close requires an addressed primary click", code: .invalidRequest) }
            windowCloseControl = true
        } else {
            windowCloseControl = false
        }
        if let recovery {
            guard windowCloseControl, try boolean(recovery, label: "windowCloseControlRecovery") else {
                throw DriverError("window close recovery requires a bound close control", code: .invalidRequest)
            }
            windowCloseControlRecovery = true
        } else {
            windowCloseControlRecovery = false
        }
        self.parameters = parameters
    }
}

struct NativeBeginRequest {
    let value: [String: Any]
    let mode: String
    let intent: NativeIntent
    let clickContract: String?
    let intentEvidence: Bool
    let actionIntentOffers: Bool
    let activityScope: String?

    init(_ raw: Any?) throws {
        let rawKeys = (raw as? [String: Any])?.keys
        let extended = rawKeys?.contains("clickContract") == true
        actionIntentOffers = rawKeys?.contains("actionIntentOffers") == true
        intentEvidence = rawKeys?.contains("intentEvidence") == true
        value = try object(raw, keys: Set(["mode", "target", "intent"] + (extended ? ["clickContract"] : [])
            + (actionIntentOffers ? ["actionIntentOffers"] : []) + (intentEvidence ? ["intentEvidence"] : []) + (rawKeys?.contains("activityScope") == true ? ["activityScope"] : [])))
        activityScope = try value["activityScope"].map { try NativeApplicationUse.scopeID($0) }
        mode = try string(value["mode"], label: "mode")
        intent = try NativeIntent(value["intent"], mode: mode)
        clickContract = extended ? try string(value["clickContract"], label: "clickContract") : nil
        guard
            clickContract == nil || (["v1", "v2", "v3"].contains(clickContract!) && mode == "write" && intent.kind == "click")
        else { throw DriverError("unsupported click contract for this operation", code: .invalidRequest) }
        _ = try nativeOperationTarget(value["target"], application: intent.isApplicationLifecycle)
        if intentEvidence {
            let bound = try NativeTarget(value["target"])
            guard value["intentEvidence"] as? String == "v1", mode == "write", bound.node != nil,
                  ["insert", "replace", "paste", "openMenu", "action"].contains(intent.kind) else {
                throw DriverError("intent evidence requires an addressed element edit, menu or action", code: .invalidRequest)
            }
        }
        let globalScope = NativeGlobalTarget.isGlobal(value["target"])
        if actionIntentOffers {
            guard value["actionIntentOffers"] as? String == "v1", mode == "write", !globalScope,
                  intent.kind == "openMenu" || intent.kind == "click" && clickContract == "v3"
            else { throw DriverError("action intent offers require an object menu or v3 click", code: .invalidRequest) }
        }
        guard activityScope == nil || mode == "write" && !globalScope else {
            throw DriverError("application activity requires a directed write", code: .invalidRequest)
        }
        if intent.windowVisibility || intent.windowCaptureCatalogue {
            let target = try NativeTarget(value["target"])
            guard target.instance != nil, target.rootWindow != nil, target.surface != nil,
                target.capture == nil, !intent.windowCaptureCatalogue || target.node == nil
            else { throw DriverError("preparation requires an exact window read", code: .invalidRequest) }
        }
        if intent.windowCloseControl {
            let target = try NativeTarget(value["target"])
            guard clickContract != nil, target.instance != nil, target.rootWindow != nil, target.surface != nil,
                target.node != nil, target.capture == nil
            else { throw DriverError("window close requires the original window and its control", code: .invalidRequest) }
        }
        guard !intent.globalInput || globalScope,
            !globalScope || mode == "write" && intent.globalInput && clickContract == nil
                && NativeGlobalInputKind(rawValue: intent.kind) != nil
        else { throw DriverError("global input requires an explicit global scope and primitive intent", code: .invalidRequest) }
    }
}

func nativeOperationTarget(_ raw: Any?, application: Bool) throws -> [String: Any] {
    if NativeGlobalTarget.isGlobal(raw) { return try NativeGlobalTarget(raw).wire }
    guard application else { return try NativeTarget(raw).wire }
    let target = try object(raw, keys: ["session", "application"])
    _ = try string(target["session"], label: "session")
    _ = try string(target["application"], label: "application")
    return target
}

/// Global input has no App, Window, Element or observation identity. The
/// session scopes its operation lifetime; the OS chooses the input recipient.
struct NativeGlobalTarget {
    let session: String

    static func isGlobal(_ raw: Any?) -> Bool { (raw as? [String: Any])?["global"] != nil }

    init(_ raw: Any?) throws {
        let value = try object(raw, keys: ["session", "global"])
        session = try string(value["session"], label: "session")
        guard try boolean(value["global"], label: "global") else {
            throw DriverError("global scope must be explicit", code: .invalidRequest)
        }
    }

    var wire: [String: Any] { ["session": session, "global": true] }
}
