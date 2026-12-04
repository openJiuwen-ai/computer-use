// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// An original App or Element binding executed in its dedicated foreground session.
@MainActor final class IsolatedTargetInput {
    enum Scope: String {
        case application, window, element, container, closeControl
    }

    let kind: String
    let parameters: [String: Any]
    let target: IsolatedObjectTarget
    let end: IsolatedObjectTarget?
    let scope: Scope
    private var clickAction: IsolatedClickAction?
    private var command: NativeApplicationKeyboardUnit.Command?

    static func run(
        _ descriptor: Any, kind: String, parameters: [String: Any], gesture: NativeGlobalGesture,
        resolve: (Any) throws -> IsolatedObjectTarget
    ) async throws {
        guard gesture.endpoint.isIsolated else {
            throw DriverError("object foreground input requires the dedicated desktop", code: .invalidRequest)
        }
        try gesture.operation.check(write: true)
        let fields = try object(descriptor, keys: ["scope", "target"])
        let binding = try NativeTarget(fields["target"])
        try binding.requireSession(NativeGlobalTarget(gesture.operation.target).session)
        guard let scope = Scope(rawValue: try string(fields["scope"], label: "isolated target scope")),
              binding.instance != nil, binding.surface != nil,
              scope != .window || binding.rootWindow != nil,
              ![.element, .container, .closeControl].contains(scope) || binding.node != nil,
              scope != .container || ["key", "paste", "insert", "focus"].contains(kind),
              scope != .closeControl || kind == "click" && parameters.isEmpty && binding.rootWindow != nil,
              scope != .application || kind == "key" && binding.node == nil && binding.rootWindow == nil
        else { throw DriverError("invalid isolated target scope", code: .invalidRequest) }
        if try gesture.completeEmptyText(kind: kind, parameters: parameters) { return }
        try gesture.check()
        let input = try Self(binding: binding, scope: scope, kind: kind, parameters: parameters, resolve: resolve)
        try await input.execute(gesture)
    }

    private init(binding: NativeTarget, scope: Scope, kind: String, parameters: [String: Any],
                 resolve: (Any) throws -> IsolatedObjectTarget) throws {
        self.scope = scope
        func locate(_ ref: NativeTarget, _ point: CGPoint? = nil) throws -> IsolatedObjectTarget {
            let pixel: Any = point.map { ["x": $0.x, "y": $0.y] } as Any? ?? NSNull()
            return try resolve(["target": ref.wire, "point": pixel, "kind": kind])
        }
        if ["click", "scroll", "drag"].contains(kind) {
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: kind, parameters: parameters,
                                                  foreground: false, element: binding.node != nil)
            if let pair = request.addressedDrag {
                try NativeAddressedDrag.validateBinding(pair, primary: binding.wire)
                func locateEndpoint(_ ep: NativePointerIntent.AddressedDrag.Endpoint) throws -> IsolatedObjectTarget {
                    switch ep {
                    case .element(let ref): return try locate(ref)
                    case .pixel(let pixel): return try locate(binding, pixel)
                    }
                }
                target = try locateEndpoint(pair.from)
                end = try locateEndpoint(pair.to)
            } else {
                target = try locate(binding, request.start)
                end = try request.end.map { try locate(binding, $0) }
            }
            if let end, !target.samePhysicalWindow(as: end) {
                throw DriverError("drag endpoints belong to different windows", code: .inputUnavailable)
            }
            self.kind = kind
            switch request.kind {
            case .click: self.parameters = ["button": request.button, "count": request.count]
            case .scroll: self.parameters = ["direction": request.direction!, "pages": request.pages!]
            case .drag: self.parameters = [:]
            }
            return
        }
        target = try locate(binding)
        end = nil
        if kind == "action" || kind == "openMenu" {
            let requestedName: String?
            if kind == "action" {
                let value = try object(parameters, keys: ["action"])
                requestedName = try string(value["action"], label: "element action")
            } else {
                _ = try object(parameters, keys: [])
                requestedName = nil
            }
            self.kind = "click"
            self.parameters = [:]
            clickAction = try IsolatedClickAction.resolve(requestedName: requestedName, resolveName: declaredAction)
        } else {
            self.kind = kind
            self.parameters = parameters
        }
    }

    private func execute(_ gesture: NativeGlobalGesture) async throws {
        let receipt = gesture.receipt
        switch kind {
        case "click", "scroll", "drag":
            let point: CGPoint?
            do { point = try await IsolatedPointerInput.run(self, gesture: gesture) }
            catch is IsolatedMenuAlreadyOpen { return }
            if receipt.confirmation == "confirmed" { return }
            receipt.dispatch = "dispatched"
            if let submitted = Self.readPoint(after: gesture.operation.request.kind, scope: scope,
                                              parameters: parameters, releasedAt: point) {
                (end ?? target).recordCompletedWebGesture(submitted)
            }
            if clickAction?.name == kAXShowMenuAction, let point { try await confirmOpenMenu(gesture, at: point) }
        case "focus", "replace", "key", "insert", "paste":
            let request = try NativeKeyboardIntent(
                unit: kind == "paste" ? "clipboard_paste" : kind == "focus" ? "prepare_receiver" : "key_sequence",
                kind: kind, parameters: parameters, foreground: false)
            try await prepareKeyboard(gesture)
            switch request.kind {
            case .focus:
                try checkReceiver()
                receipt.confirmation = "confirmed"
                receipt.detail = "The addressed receiver has focus."
            case .replace:
                guard scope == .element, let editor = target.foreground.element,
                      let entry = NativeKeyboardTextEntry.read(editor) else {
                    throw DriverError("full replacement requires an editable text receiver", code: .inputUnavailable)
                }
                let empty = try await NativeReplacementUnit(element: editor).deliver(
                    text: request.value!, selection: .keyboardSelectAll(entry), delivery: .desktop(gesture.endpoint),
                    applicationPID: target.foreground.application.processIdentifier, check: gesture.check,
                    validateReceiver: checkReceiver, onDispatch: gesture.keyboardDispatch(checkReceiver: checkReceiver),
                    onPosted: gesture.recordPosted, onCleanupUnknown: receipt.recordCleanupUnknown)
                if empty {
                    receipt.confirmation = "confirmed"
                    receipt.detail = "The addressed editor is already empty."
                } else { receipt.dispatch = "dispatched" }
            case .key, .insert, .paste:
                try await gesture.sendKeyboard(request, checkReceiver: checkReceiver)
                receipt.dispatch = "dispatched"
            }
        default: throw DriverError("unsupported isolated gesture", code: .unsupportedOperation)
        }
    }

    /// Only a completed ordinary object gesture qualifies its next window read.
    /// openMenu owns its own postcondition query. A prepared or cancelled press has no release point.
    static func readPoint(after intent: String, scope: Scope, parameters: [String: Any], releasedAt point: CGPoint?) -> CGPoint? {
        let single = intent == "click" && parameters["button"] as? String == "left" && parameters["count"] as? Int == 1
        guard scope != .closeControl, single || intent == "drag" else { return nil }
        return point
    }

    private func declaredAction(_ request: String) throws -> String? {
        guard let element = target.foreground.element else { return nil }
        return try NativeElementControl.explicitAction(element, request: request)?.name
    }

    func pointerAlreadySatisfied(_ receipt: NativeExecutionReceipt) throws -> Bool {
        guard let clickAction else { return false }
        try target.geometry.validate()
        guard let element = target.foreground.element else {
            throw DriverError("an element gesture requires its original opener", code: .staleTarget)
        }
        let role = AXAccess.read(element, kAXRoleAttribute).value as? String
        let opened = try clickAction.alreadySatisfied(role: role, resolveName: declaredAction, menuPresented: {
            try menuPresented(element, pid: target.foreground.application.processIdentifier)
        })
        if opened {
            receipt.confirmation = "confirmed"
            receipt.satisfiedIntent = "openMenu"
            receipt.detail = "The original opener's menu is already open."
        } else if AXAccess.enabled(element) == false {
            throw DriverError("the addressed action is disabled", code: .inputUnavailable)
        }
        return opened
    }

    private func menuPresented(_ opener: AXUIElement, pid: pid_t) throws -> Bool {
        let role = AXAccess.read(opener, kAXRoleAttribute).value as? String
        let app = target.foreground.application
        if app.activationPolicy != .regular || app.isActive,
           let role, IsolatedClickAction.primaryClick(for: kAXShowMenuAction, role: role),
           AXAccess.read(opener, kAXExpandedAttribute).value as? Bool == true { return true }
        let children = AXAccess.elements(opener, kAXChildrenAttribute, limit: 64) ?? []
        for child in children {
            try RequestDiagnostics.checkCancellation()
            if AXAccess.read(child, kAXRoleAttribute).value as? String == kAXMenuRole,
               NativeMenuSurfaces.isPresentedPopup(child, pid: pid) { return true }
        }
        return false
    }

    private func confirmOpenMenu(_ gesture: NativeGlobalGesture, at point: CGPoint) async throws {
        guard let element = target.foreground.element else {
            throw DriverError("the original menu opener ended", code: .executionUnknown)
        }
        let pid = target.foreground.application.processIdentifier
        let deadline = min(gesture.operation.deadline, ProcessInfo.processInfo.systemUptime + 0.5)
        let confirmed = try await IsolatedClickAction.confirmMenu(until: deadline, check: gesture.check, presented: {
            try self.menuPresented(element, pid: pid)
        }, refresh: {
            let root = AXUIElementCreateApplication(pid)
            let remaining = max(0, deadline - ProcessInfo.processInfo.systemUptime)
            guard remaining > 0 else { return }
            AXMessaging.configure(root, timeout: Float(min(0.05, remaining)))
            _ = NativeInputWindowQuery.pointHit(at: point, in: root)
        })
        guard confirmed else {
            throw DriverError("the click was sent but the original opener's menu could not be confirmed", code: .executionUnknown)
        }
        gesture.receipt.confirmation = "confirmed"
        gesture.receipt.satisfiedIntent = "openMenu"
        gesture.receipt.detail = "The original opener's menu is open."
    }

    private func prepareKeyboard(_ gesture: NativeGlobalGesture) async throws {
        let check: @MainActor () throws -> Void = {
            try gesture.check()
            try self.target.geometry.validate()
        }
        try await target.prepareKeyboard(scope: scope, receipt: gesture.receipt, check: check)
        if scope == .application {
            guard let menu = target.foreground.element, let key = parameters["key"] as? String,
                  let advertised = try NativeApplicationKeyboardUnit(application: target.foreground.application, menu: menu).command(key)
            else { throw DriverError("the original menu does not advertise this application command", code: .inputUnavailable) }
            command = advertised
        }
    }

    func checkReceiver() throws {
        try target.geometry.validate()
        try target.requireKeyboardReceiver(scope: scope)
        if scope == .application {
            guard let menu = target.foreground.element, let command else {
                throw DriverError("the original application command is unavailable", code: .inputUnavailable)
            }
            try NativeApplicationKeyboardUnit(application: target.foreground.application, menu: menu).requireCurrent(command)
        }
    }

    func checkCloseControl() throws {
        if scope == .closeControl { try target.checkCloseControl() }
    }
}
