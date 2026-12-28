// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One session's native objects, raw facts, window catalogue and addressed units.
/// This facade does not find editors, project observations or choose input routes.
@MainActor final class NativeApplicationAccess: NativeQueryObjectAccess, NativeControlObjectAccess {
    typealias ReadRoot = NativeApplicationReader.ReadRoot
    typealias Window = NativeApplicationReader.Window
    let chromiumWindowReads = NativeChromiumWindowRead()
    private let registry: ApplicationElements
    private let reader: NativeApplicationReader
    private let control: NativeElementControl
    private let facts: NativeFactCollector
    init(windowQuery: NativeWindowQueryAPI? = nil, registry: ApplicationElements = ApplicationElements()) {
        let inspection = NativeElementInspection(registry: registry)
        self.registry = registry
        self.reader = NativeApplicationReader(registry: registry, inspection: inspection, query: windowQuery)
        self.control = NativeElementControl(registry: registry, inspection: inspection)
        self.facts = NativeFactCollector(registry: registry, inspection: inspection, peerQuery: AXPeerRead.read)
    }

    func eventNode(_ element: AXUIElement, owner: NSRunningApplication) -> String? {
        registry.eventNode(element, owner: owner)
    }

    func valueSource(_ ids: [String]) -> String? {
        if ids.count == 1 { return ids.first }
        guard ids.count == 2 else { return nil }
        for index in 0...1 {
            guard let doc = registry.target(ids[index]), doc.role == "AXWebArea",
                let leaf = registry.target(ids[1 - index]), leaf.role != "AXWebArea",
                leaf.scope == doc.scope, leaf.application.isEqual(doc.application),
                leaf.ancestors.contains(where: { CFEqual($0, doc.element) }) else { continue }
            return ids[1 - index]
        }
        return nil
    }

    func retainNode(_ ref: String) -> (() -> Void)? { registry.retain(ref) }

    /// Only an existing window boundary may constrain a movement. A sheet,
    /// a web document, or a now-readable attribute cannot create one.
    func observedWindowDocument(_ ref: String, matching window: AXUIElement) -> String? {
        guard let target = registry.target(ref) else { return nil }
        return Self.windowDocument(of: target, matching: window)
    }

    static func windowDocument(of target: ApplicationElements.Target, matching window: AXUIElement) -> String? {
        if target.role == kAXWindowRole, CFEqual(target.element, window) {
            return target.identity.attributes[kAXDocumentAttribute]
        }
        return target.context.last {
            $0.identity.attributes[kAXRoleAttribute] == kAXWindowRole
                && $0.native.element.map { CFEqual($0, window) } == true
        }?.identity.attributes[kAXDocumentAttribute]
    }

    /// Consume a directory's positive end-of-lifetime evidence, never a missing
    /// node in a partial content observation or a cache capacity decision.
    func retireScope(owner: NSRunningApplication, scope: String) {
        chromiumWindowReads.retire(scope)
        registry.invalidate { $0.application.isEqual(owner) && $0.scope == scope }
    }

    /// Decoration reads retained identities only. Geometry is resolved on the
    /// pointer's separate queue, never by adding AX work to the input path.
    func visualElement(_ ref: String) -> AXUIElement? { registry.target(ref)?.element }

    /// Borrows the original scoped object. The caller validates the specific
    /// relation or geometry for which it needs that object.
    func retainedElement(_ ref: String, scope: String?) throws -> AXUIElement {
        try retainedTarget(ref, scope: scope).element
    }

    func retainedTarget(_ ref: String, scope: String?) throws -> ApplicationElements.Target {
        guard let target = registry.target(ref), target.scope == scope,
            !target.application.isTerminated, target.application.launchDate == target.launched
        else { throw DriverError("original scoped element expired", code: .staleTarget) }
        return target
    }

    func observationScope(_ app: NSRunningApplication, window: AXUIElement?, reference: String? = nil) -> String {
        return registry.observationScope(app, window: window, reference: reference)
    }

    func windowReference(_ window: NativeWindows.Window, element: AXUIElement? = nil) -> String {
        return registry.windowReference(window, element: element)
    }

    func retireWindowReference(_ window: NativeWindows.Window) {
        registry.retireWindowReference(window)
    }

    func nativeScope(_ window: NativeWindows.Window, owner: NSRunningApplication) -> String {
        return registry.nativeScope(window, owner: owner)
    }

    func readRoot(_ ref: String) throws -> ReadRoot { return try reader.readRoot(ref) }

    func nativeFacts(
        _ ref: String, session: String, fields: [String], maxNodes: Int, maxDepth: Int,
        childrenPage: NativeInspectQuery.ChildrenPage? = nil, relationPage: NativeInspectQuery.RelationPage? = nil,
        advertisedFields: [String] = [], followRelations: [String] = [], textContent: Bool = false,
        actionDetail: NativeActionDetail = .full, focusedElement: Bool = false, fullWindowRead: Bool = false,
        preserveWindowReadRefresh: Bool = false, resultRows: NativeResultRowSettling? = nil,
        observedInputWindows: [AXUIElement: ApplicationElements.InputWindowWitness] = [:],
        viewport: NativeInspectQuery.Viewport? = nil
    ) async throws -> NativeCollectedObservation {
        var prepared: NativeFactCollector.ReadStart?
        if fullWindowRead, childrenPage == nil, relationPage == nil {
            prepared = try await facts.startWindowRead(
                ref, updates: chromiumWindowReads, preserveRefresh: preserveWindowReadRefresh)
        }
        if let viewport, let prepared, prepared.target.role == kAXWindowRole {
            let visible = try VisibleWindow.collect(until: prepared.budget.collectionDeadline) {
                try facts.visibleWindow(
                    ref, session: session, fields: fields, maxNodes: maxNodes, maxDepth: maxDepth, prepared: prepared,
                    observedInputWindows: observedInputWindows, viewport: viewport)
            }
            if let visible { return visible }
        }
        let collection = try facts.collect(
            ref, session: session, fields: fields, maxNodes: maxNodes, maxDepth: maxDepth, childrenPage: childrenPage,
            relationPage: relationPage, advertisedFields: advertisedFields, followRelations: followRelations,
            textContent: textContent, actionDetail: actionDetail, focusedElement: focusedElement,
            windowRead: fullWindowRead ? chromiumWindowReads : nil, prepared: prepared,
            resultRows: resultRows, observedInputWindows: observedInputWindows, leafHints: reader.leafHints)
        if let resultRows { return try await resultRows.settle(original: collection) }
        return collection
    }

    func nativeReadTarget(_ ref: String) throws -> ApplicationElements.Target { try facts.readTarget(ref) }

    func nativeRelation(_ ref: String, session: String, property: String, cursor: String?, limit: Int) throws
        -> NativeCollectedObservation
    { try facts.relation(ref, session: session, property: property, cursor: cursor, limit: limit) }

    func registerNativeRoot(_ element: AXUIElement, app: NSRunningApplication, scope: String) throws -> String {
        try facts.registerRoot(element, app: app, scope: scope)
    }

    func registerMenuBranch(_ branch: ArraySlice<AXUIElement>, below anchor: String) throws -> [String] {
        try facts.registerMenuBranch(branch, below: anchor)
    }

    func retireMenuItem(_ element: AXUIElement, in root: String) {
        guard let bar = registry.target(root),
            let id = observedNativeNode(element, app: bar.application, scope: bar.scope)
        else { return }
        registry.retire(id)
    }

    /// Reuse exact content already acquired in its host scope. This lookup
    /// neither samples AX again nor changes an existing element's binding.
    func observedNativeNode(_ element: AXUIElement, app: NSRunningApplication, scope: String) -> String? {
        registry.observed(.init(
            pid: app.processIdentifier, launched: app.launchDate, element: element, scope: scope))?.id
    }

    func readText(_ ref: String, offset: Int, length: Int) throws -> [String: Any] {
        return try reader.readText(ref, offset: offset, length: length)
    }

    func windows(
        _ app: NSRunningApplication, nativeWindows: [NativeWindows.Window] = [], contentRoot: AXUIElement? = nil,
        purpose: NativeWindowQueryPurpose = .observation, profile: NativeInspectQuery.SurfaceProfile = .accessibility,
        modalHints: [NativeApplicationReader.ModalHint] = [],
        response: NativeResponseEvidence.Request? = nil,
        reportIssue: ((NativeApplicationReader.WindowIssue) -> Void)? = nil
    ) throws -> [Window] {
        return try reader.windows(
            app, nativeWindows: nativeWindows, contentRoot: contentRoot, purpose: purpose, profile: profile,
            modalHints: modalHints, response: response, reportIssue: reportIssue)
    }

    func inputBoundary(
        _ app: NSRunningApplication, nativeWindows: [NativeWindows.Window], contentRoot: AXUIElement?,
        required: [AXUIElement], modalHints: [NativeApplicationReader.ModalHint] = [],
        expandMissingRequired: Bool = true
    ) throws -> NativeApplicationReader.InputBoundary {
        try reader.inputBoundary(app, nativeWindows: nativeWindows, contentRoot: contentRoot, required: required,
                                 modalHints: modalHints, expandMissingRequired: expandMissingRequired)
    }

    func confirmsDeclaredRoot(_ window: AXUIElement, native: NativeWindows.Window, ref: String) throws -> Bool {
        try reader.confirmsDeclaredRoot(window, native: native, ref: ref)
    }

    func knownWindowReference(_ element: AXUIElement, app: NSRunningApplication, process: NativeProcessIdentity)
        -> String?
    {
        registry.knownReference(
            for: .init(pid: process.pid, launched: app.launchDate, element: element, incarnation: process.incarnation))
    }

    func windowParents(_ windows: [Window], native: [NativeWindows.Window], pid: pid_t) -> NativeWindowParents.Result {
        reader.windowParents(windows, native: native, pid: pid)
    }

    /// Read the current native focus against this exact catalogue. Titles,
    /// z-order and the app's main window cannot substitute for AXFocusedWindow.
    func focusedWindow(_ app: NSRunningApplication, windows: [Window]) -> String? {
        reader.focusedWindow(app, windows: windows)
    }

    func nativeActionFacts(_ ref: String) throws -> NativeElementControl.ActionFacts {
        try control.nativeActionFacts(ref)
    }

    func nativeExplicitActionFacts(_ ref: String, request: String) throws -> NativeElementControl.ActionFacts {
        try control.nativeActionFacts(ref, explicitRequest: request)
    }

    func nativeSelectionContract(_ ref: String, originalWindow: () throws -> NativeFixedInputWindow?) throws
        -> NativeSelectionContract?
    {
        try control.nativeSelectionContract(ref, originalWindow: originalWindow)
    }

    func executeNativeSelection(
        _ ref: String, contract: NativeSelectionContract, originalWindow: () throws -> NativeFixedInputWindow?,
        onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void
    ) throws -> NativeElementControl.ActionResult {
        try control.executeNativeSelection(
            ref, contract: contract, originalWindow: originalWindow, onDispatch: onDispatch, onReturned: onReturned)
    }

    func executeNativeAction(
        _ ref: String, action: String, description: String?, requirement: NativeClickContract.ActionRequirement?,
        diagnosticWindow: CGWindowID?, onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void = {}
    ) throws {
        try control.executeNativeAction(
            ref, action: action, description: description, requirement: requirement,
            diagnosticWindow: diagnosticWindow, onDispatch: onDispatch, onReturned: onReturned)
    }

    func executePendingMenuOpen(
        _ ref: String, onDispatch: NativeUnitBoundary.Dispatch, onReturned: @MainActor () -> Void,
        whilePending: @MainActor (_ isPending: @escaping @MainActor () -> Bool) async -> Void
    ) async throws {
        try await control.executePendingMenuOpen(ref, onDispatch: onDispatch, onReturned: onReturned, whilePending: whilePending)
    }

    func executeNativeExplicitAction(
        _ ref: String, request: String, action: String, onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void
    ) throws {
        try control.executeNativeAction(
            ref, action: action, description: nil, explicitRequest: request,
            onDispatch: onDispatch, onReturned: onReturned)
    }

    func nativeTextValueFacts(
        _ ref: String, replacementText: String, originalWindow: () throws -> AXUIElement?
    ) throws -> NativeElementControl.TextValueFacts {
        try control.nativeTextValueFacts(ref, replacementText: replacementText, originalWindow: originalWindow)
    }

    func executeNativeTextValue(
        _ ref: String, contract: NativeElementControl.TextValueContract, text: String,
        onDispatch: NativeUnitBoundary.Dispatch, originalWindow: () throws -> AXUIElement?
    ) throws -> NativeElementControl.ActionResult {
        try control.executeNativeTextValue(
            ref, contract: contract, text: text, onDispatch: onDispatch, originalWindow: originalWindow)
    }

}
