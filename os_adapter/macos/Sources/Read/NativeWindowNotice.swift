// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A short-lived supplement to one application's observer. No AX tree or input references are published.
@MainActor final class NativeWindowNotice {
    struct Services {
        var clock: @MainActor () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
        var schedule: @MainActor (@escaping @MainActor () -> Void) -> Void = { inspect in
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(20)) { inspect() }
        }
        var read: @MainActor (AXUIElement, pid_t) -> String? = { window, pid in
            AXMessaging.sample(for: 0.11) { NativeWindowNotice.staticText(window, pid: pid) }
        }
    }

    private struct Entry {
        let window: AXUIElement
        let epoch: UInt64
        let expires: TimeInterval
        var sampled = false
        var text: String?
    }

    private let pid: pid_t
    private let services: Services
    private var armedUntil: TimeInterval = -.infinity
    private var remaining = 0
    private var entries = [Entry]()

    init(pid: pid_t, services: Services) {
        self.pid = pid
        self.services = services
    }

    func markInput() {
        armedUntil = services.clock() + 2
        remaining = 4
    }

    /// Called on the AX callback stack. Retain at most two distinct sources; never inspect them here.
    func created(_ window: AXUIElement, epoch: UInt64) {
        let now = services.clock()
        guard now < armedUntil, remaining > 0 else { return }
        entries.removeAll { $0.expires <= now }
        guard entries.count < 2, !entries.contains(where: { CFEqual($0.window, window) }) else { return }
        remaining -= 1
        entries.append(Entry(window: window, epoch: epoch, expires: now + 2))
        services.schedule { [weak self] in self?.sample(epoch) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            self?.entries.removeAll { $0.epoch == epoch }
        }
    }

    private func sample(_ epoch: UInt64) {
        guard let index = entries.firstIndex(where: { $0.epoch == epoch }),
            !entries[index].sampled, entries[index].expires > services.clock() else { return }
        entries[index].sampled = true
        let text = services.read(entries[index].window, pid)
        guard let index = entries.firstIndex(where: { $0.epoch == epoch }) else { return }
        if let text { entries[index].text = text } else { entries.remove(at: index) }
    }

    func snapshot(through epoch: UInt64, incarnation: String) -> [[String: String]] {
        // A fast directory reply can race the deferred probe. Only sample sources covered by its stamped epoch.
        for item in entries where item.epoch <= epoch && !item.sampled { sample(item.epoch) }
        let now = services.clock()
        return entries.compactMap { item in
            guard item.epoch <= epoch, item.expires > now, let text = item.text else { return nil }
            return ["token": "\(incarnation):\(item.epoch)", "text": text]
        }
    }

    /// Batch only classification fields. A sensitive or interactive child must never have its value queried.
    private static func attributes(_ element: AXUIElement) -> [String: AXRead<CFTypeRef>] {
        let keys = [kAXRoleAttribute, kAXSubroleAttribute, "AXProtectedContent", "AXHidden"]
        var raw: CFArray?
        let status = AXMessaging.optionalObservation(element, unavailable: AXError.cannotComplete) {
            AXUIElementCopyMultipleAttributeValues(element, keys as CFArray, [], &raw)
        }
        if status == .attributeUnsupported || status == .notImplemented {
            return Dictionary(uniqueKeysWithValues: keys.map { ($0, AXAccess.read(element, $0)) })
        }
        guard status == .success, let values = raw as? [AnyObject], values.count == keys.count else { return [:] }
        var result = [String: AXRead<CFTypeRef>]()
        for (key, value) in zip(keys, values) {
            if CFGetTypeID(value) == AXValueGetTypeID() {
                var error = AXError.failure
                let ax = unsafeDowncast(value, to: AXValue.self)
                if AXValueGetType(ax) == .axError { _ = AXValueGetValue(ax, .axError, &error) }
                result[key] = .result(error, nil)
            } else {
                result[key] = value is NSNull ? .unsupported : .value(value)
            }
        }
        return result
    }

    /// Confirm the whole short list before reading any values. Do not walk menus, forms or nested content.
    static func staticText(
        _ window: AXUIElement, pid: pid_t,
        children: (AXUIElement) -> [AXUIElement]? = { AXAccess.elements($0, kAXChildrenAttribute, limit: 3) },
        fields: (AXUIElement) -> [String: AXRead<CFTypeRef>] = { attributes($0) },
        value: (AXUIElement) -> String? = { AXAccess.read($0, kAXValueAttribute).value as? String }
    ) -> String? {
        func safe(_ element: AXUIElement, role: String) -> Bool {
            var owner: pid_t = 0
            guard AXUIElementGetPid(element, &owner) == .success, owner == pid else { return false }
            let attributes = fields(element)
            guard attributes[kAXRoleAttribute]?.value as? String == role else { return false }
            for key in [kAXSubroleAttribute, "AXProtectedContent", "AXHidden"] {
                switch attributes[key] {
                case .unsupported, .unavailable(.noValue): continue
                case .value(let raw):
                    if key == kAXSubroleAttribute {
                        guard let subrole = raw as? String, subrole != kAXSecureTextFieldSubrole else { return false }
                    } else if AXAccess.enabledValue(raw) != false { return false }
                default: return false
                }
            }
            return true
        }
        guard safe(window, role: kAXWindowRole), let labels = children(window), (1...3).contains(labels.count),
            labels.allSatisfy({ safe($0, role: kAXStaticTextRole) }) else { return nil }
        var parts = [String]()
        for label in labels {
            guard let raw = value(label), raw.utf16.count <= 256 else { return nil }
            let value = raw.split(whereSeparator: \.isWhitespace).joined(separator: " ")
            if !value.isEmpty { parts.append(value) }
        }
        let text = parts.joined(separator: " ")
        return !text.isEmpty && text.utf16.count <= 256 ? text : nil
    }
}
