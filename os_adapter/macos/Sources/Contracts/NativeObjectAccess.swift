// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Query-only view of the original session registry and its native facts.
@MainActor protocol NativeQueryObjectAccess: AnyObject {
    func nativeFacts(
        _ ref: String, session: String, fields: [String], maxNodes: Int, maxDepth: Int,
        childrenPage: NativeInspectQuery.ChildrenPage?, relationPage: NativeInspectQuery.RelationPage?,
        advertisedFields: [String], followRelations: [String], textContent: Bool, actionDetail: NativeActionDetail,
        focusedElement: Bool, fullWindowRead: Bool, preserveWindowReadRefresh: Bool,
        resultRows: NativeResultRowSettling?, observedInputWindows: [AXUIElement: ApplicationElements.InputWindowWitness],
        viewport: NativeInspectQuery.Viewport?
    ) async throws -> NativeCollectedObservation
    func nativeRelation(_ ref: String, session: String, property: String, cursor: String?, limit: Int) throws
        -> NativeCollectedObservation
    func readText(_ ref: String, offset: Int, length: Int) throws -> [String: Any]
    func registerNativeRoot(_ element: AXUIElement, app: NSRunningApplication, scope: String) throws -> String
    func nativeActionFacts(_ ref: String) throws -> NativeElementControl.ActionFacts
    func nativeExplicitActionFacts(_ ref: String, request: String) throws -> NativeElementControl.ActionFacts
    func nativeSelectionContract(_ ref: String, originalWindow: () throws -> NativeFixedInputWindow?) throws
        -> NativeSelectionContract?
    func nativeTextValueFacts(
        _ ref: String, replacementText: String, originalWindow: () throws -> AXUIElement?
    ) throws -> NativeElementControl.TextValueFacts
}

/// Addressed control capabilities. These never select another route or editor.
@MainActor protocol NativeControlObjectAccess: AnyObject {
    func retainNode(_ ref: String) -> (() -> Void)?
    func observedWindowDocument(_ ref: String, matching window: AXUIElement) -> String?
    func nativeActionFacts(_ ref: String) throws -> NativeElementControl.ActionFacts
    func nativeExplicitActionFacts(_ ref: String, request: String) throws -> NativeElementControl.ActionFacts
    func executeNativeExplicitAction(
        _ ref: String, request: String, action: String, onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void) throws
    func executeNativeAction(
        _ ref: String, action: String, description: String?, requirement: NativeClickContract.ActionRequirement?,
        diagnosticWindow: CGWindowID?, onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void) throws
    func executePendingMenuOpen(
        _ ref: String, onDispatch: NativeUnitBoundary.Dispatch, onReturned: @MainActor () -> Void,
        whilePending: @MainActor (_ isPending: @escaping @MainActor () -> Bool) async -> Void
    ) async throws
    func executeNativeSelection(
        _ ref: String, contract: NativeSelectionContract, originalWindow: () throws -> NativeFixedInputWindow?,
        onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void
    ) throws -> NativeElementControl.ActionResult
    func executeNativeTextValue(
        _ ref: String, contract: NativeElementControl.TextValueContract, text: String,
        onDispatch: NativeUnitBoundary.Dispatch, originalWindow: () throws -> AXUIElement?
    ) throws -> NativeElementControl.ActionResult
}

extension NativeControlObjectAccess {
    func executePendingMenuOpen(
        _ ref: String, onDispatch: NativeUnitBoundary.Dispatch, onReturned: @MainActor () -> Void,
        whilePending: @MainActor (_ isPending: @escaping @MainActor () -> Bool) async -> Void
    ) async throws {
        try executeNativeAction(ref, action: kAXShowMenuAction, description: nil, requirement: nil, diagnosticWindow: nil,
                                onDispatch: { try onDispatch {} }, onReturned: onReturned)
    }

    func executeNativeAction(
        _ ref: String, action: String, description: String?, onDispatch: @MainActor () throws -> Void
    ) throws {
        try executeNativeAction(
            ref, action: action, description: description, requirement: nil, diagnosticWindow: nil,
            onDispatch: onDispatch, onReturned: {})
    }
}
