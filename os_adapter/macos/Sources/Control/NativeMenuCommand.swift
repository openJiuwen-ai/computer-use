// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A single application-menu click can outlive its AppKit submenu objects.
/// Keep the original menu bar and opener. A new path gets its own references;
/// the caller's Element and the selected operation are never rebound.
@MainActor final class NativeMenuCommand {
    typealias Register = @MainActor (ArraySlice<AXUIElement>, String) throws -> [String]
    private let register: Register
    private let retire: @MainActor (AXUIElement, String) -> Void
    private(set) var references: [String]
    private(set) var path: [AXUIElement]
    private var expectedLeaf: Key?
    private var originalItems = [AXUIElement: Key]()

    init(
        references: [String], path: [AXUIElement], register: @escaping Register,
        retire: @escaping @MainActor (AXUIElement, String) -> Void
    ) {
        self.references = references
        self.path = path
        self.register = register
        self.retire = retire
    }

    /// Only an actual process notification arms recovery. The retry validates
    /// the binding and cannot send an opener or a command.
    @MainActor enum Activation {
        typealias Resolve = @MainActor () throws -> Bool
        case none, prepared(onPost: @MainActor () -> Void = {}, Resolve), posted(Resolve)

        mutating func record(_ event: NativePreparationEffect) {
            if case .prepared(let onPost, let resolve) = self, event.kind == .focusNotification, event.window == nil,
                event.phase == .returned
            {
                onPost()
                self = .posted(resolve)
            }
        }

        mutating func check(_ validate: @MainActor () throws -> Void) throws {
            do { try validate() } catch let error as DriverError {
                guard case .posted(let resolve) = self,
                    [.staleTarget, .inputUnavailable, .observationIncomplete].contains(error.code)
                else { throw error }
                self = .none
                guard try resolve() else { throw error }
                try validate()
            }
        }
    }

    private struct Key: Equatable {
        let attributes: [String: String]
        var role: String? { attributes[kAXRoleAttribute] }
        var title: String? { attributes[kAXTitleAttribute] }

        @MainActor static func read(_ element: AXUIElement) throws -> Key? {
            let fields = [
                kAXRoleAttribute, kAXTitleAttribute, kAXIdentifierAttribute, kAXMenuItemCmdCharAttribute,
                kAXMenuItemCmdModifiersAttribute, kAXMenuItemCmdVirtualKeyAttribute, kAXMenuItemCmdGlyphAttribute
            ]
            let result = try AXAttributeReader.read(element, fields: fields) {
                try RequestDiagnostics.checkCancellation()
                return true
            }
            var attributes = [String: String]()
            for field in result.fields {
                if [.attributeUnsupported, .notImplemented, .noValue].contains(field.status) { continue }
                guard field.status == .success else { return nil }
                let fact = AXFactEncoding.scalar(field.value)
                if let text = fact.value as? String {
                    if !text.isEmpty { attributes[field.name] = text }
                } else if let number = fact.value as? NSNumber {
                    attributes[field.name] = number.stringValue
                } else if !["unsupported", "absent"].contains(fact.failure?["state"] as? String ?? "") {
                    return nil
                }
            }
            guard attributes[kAXRoleAttribute] != nil else { return nil }
            return Key(attributes: attributes)
        }
    }

    /// An ordinal can change when a menu is rebuilt. Prove uniqueness in the
    /// original branch too, so the surviving twin of a removed item cannot win.
    private func uniqueChild(_ key: Key, of parent: AXUIElement, pid: pid_t, observe: (AXUIElement, Key) -> Void) throws
        -> AXUIElement?
    {
        guard let children = try NativeMenuUnit.menuChildren(parent, limit: 512, reader: AXRelationReader()) else {
            return nil
        }
        var match: AXUIElement?
        var complete = true
        for child in children {
            guard let candidate = try Key.read(child) else {
                complete = false
                continue
            }
            if candidate.role == kAXMenuItemRole { observe(child, candidate) }
            if candidate == key {
                if match != nil || BackgroundEvents.accessibilityProcessID(child) != pid { complete = false }
                match = child
            }
        }
        return complete ? match : nil
    }

    func beforeActivation(pid: pid_t) throws -> Activation {
        guard path.count >= 4, let process = NativeProcessIdentity.read(pid),
            NativeMenuCommandPolicy.hasSubmenu(path.last!) == false
        else { return .none }
        var keys = [Key]()
        var items = [AXUIElement: Key]()
        var unique = true
        for index in 1..<path.count {
            let element = path[index]
            guard let key = try Key.read(element) else { return .none }
            if index == 1 {
                guard key.role == kAXMenuBarItemRole else { return .none }
            } else {
                let menu = index.isMultiple(of: 2)
                guard key.role == (menu ? kAXMenuRole : kAXMenuItemRole),
                    menu || key.title != nil || key.attributes[kAXIdentifierAttribute] != nil
                else { return .none }
                if unique {
                    let match = try uniqueChild(key, of: path[index - 1], pid: pid) { items[$0] = $1 }
                    unique = match.map { CFEqual($0, element) } == true
                }
            }
            keys.append(key)
        }
        guard let leaf = keys.last, leaf.role == kAXMenuItemRole else { return .none }
        return .prepared(onPost: {
            self.expectedLeaf = leaf
            self.originalItems = items
        }) {
            guard unique else { return false }
            return try self.recover(process: process, keys: keys)
        }
    }

    private func recover(process: NativeProcessIdentity, keys: [Key]) throws -> Bool {
        defer { originalItems.removeAll() }
        guard NativeProcessIdentity.read(process.pid) == process,
            let bar = AXAccess.element(AXUIElementCreateApplication(process.pid), kAXMenuBarAttribute),
            CFEqual(bar, path[0]), try Key.read(path[1]) == keys.first
        else { return false }
        var next = Array(path.prefix(2))
        var firstChange: Int?
        for index in 2..<path.count {
            let key = keys[index - 1]
            let match = try uniqueChild(key, of: next[index - 1], pid: process.pid) { item, current in
                // Reordering commands may also repurpose their siblings' AX handles.
                // Expire positively changed bindings only, retaining unchanged ones.
                if let original = originalItems[item], original != current { retire(item, references[0]) }
            }
            guard let child = match else { return false }
            if firstChange == nil && !CFEqual(child, path[index]) {
                // A changed identifier can trip the ordinary identity check
                // before the menu check sees the reused item.
                if key.role != kAXMenuRole {
                    guard let current = try Key.read(path[index]), current != key else { return false }
                }
                firstChange = index
            }
            next.append(child)
        }
        guard let firstChange, let leaf = next.last, !CFEqual(leaf, path.last!),
            NativeMenuCommandPolicy.hasSubmenu(leaf) == false,
            try NativeMenuUnit.membership(next, root: bar) == .confirmed
        else { return false }
        let newRefs = try register(next[firstChange...], references[firstChange - 1])
        references.replaceSubrange(firstChange..., with: newRefs)
        path = next
        diagnose(["kind": "menu_recovery", "result": "resolved", "depth": path.count])
        return true
    }

    func requireCurrent() throws {
        guard let expectedLeaf else { return }
        let leaf = path.last!
        guard NativeMenuCommandPolicy.hasSubmenu(leaf) == false else {
            throw DriverError("the prepared item is no longer a menu command", code: .staleTarget)
        }
        // The retained path already passed native identity and membership checks.
        // Ancestor metadata can change on activation. Only recovery needs the full path of keys.
        guard let key = try Key.read(leaf) else {
            throw DriverError("the prepared menu command could not be read", code: .observationIncomplete)
        }
        if key != expectedLeaf {
            // Refilling an NSMenu can give the same AX object a different command.
            retire(leaf, references[0])
            throw DriverError("the prepared menu command changed before dispatch", code: .staleTarget)
        }
        // The selected item may have stayed put while other slots changed.
        // Check its siblings once. A missing sibling sample cannot block it.
        for (item, original) in originalItems where !path.contains(item) {
            if let current = try Key.read(item), current != original { retire(item, references[0]) }
        }
        originalItems.removeAll()
    }
}
