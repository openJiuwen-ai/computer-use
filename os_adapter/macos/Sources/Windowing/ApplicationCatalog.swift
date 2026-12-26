// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import os

/// Reads bundle metadata only. No launch, accessibility inspection, or persistent cache.
enum ApplicationCatalog {
    struct Running {
        let id: String
        let url: URL?
        let identifier: String?
        let name: String?
        let regularUI: Bool?

        init(id: String, url: URL?, identifier: String?, name: String?, regularUI: Bool? = nil) {
            self.id = id
            self.url = url
            self.identifier = identifier
            self.name = name
            self.regularUI = regularUI
        }
    }

    struct Entry {
        let id: String
        let displayName: String
        let isRunning: Bool
        let path: String?
        let identifier: String?
        let aliases: [String]

        init(id: String, displayName: String, isRunning: Bool, path: String? = nil, identifier: String? = nil) {
            self.id = id
            self.displayName = displayName
            self.isRunning = isRunning
            self.path = path
            self.identifier = identifier
            // Keep the localized display name, but retain the bundle's other
            // declared names for selection. A name is not process identity.
            var names = [String?]()
            if let path {
                let url = URL(fileURLWithPath: path)
                if url.pathExtension.lowercased() == "app" {
                    let bundle = Bundle(url: url)
                    for key in ["CFBundleDisplayName", "CFBundleName"] {
                        names.append(bundle?.object(forInfoDictionaryKey: key) as? String)
                        names.append(bundle?.infoDictionary?[key] as? String)
                    }
                    names.append(url.deletingPathExtension().lastPathComponent)
                }
            }
            var seen: Set<String> = [displayName]
            aliases = names.compactMap { $0 }.filter {
                !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && seen.insert($0).inserted
            }
        }

        var json: [String: Any] { ["id": id, "displayName": displayName, "isRunning": isRunning] }
        var nativeJSON: [String: Any] {
            var value = json.merging(["path": path as Any? ?? NSNull(), "identifier": identifier as Any? ?? NSNull()]) {
                _, new in new
            }
            if !aliases.isEmpty { value["aliases"] = aliases }
            return value
        }
    }

    private struct Candidate: Sendable {
        let url: URL
        let identifier: String?
        let name: String
        let regularUI: Bool?
    }

    /// A bundle's declared activation policy is useful before launch. Malformed
    /// or incomplete declarations remain unknown instead of excluding the app.
    private static func declaredRegularUI(_ bundle: Bundle?) -> Bool? {
        guard let bundle else { return nil }
        func flag(_ name: String) -> Bool? {
            guard let value = bundle.object(forInfoDictionaryKey: name) else { return false }
            if let number = value as? NSNumber {
                if number.doubleValue == 0 { return false }
                if number.doubleValue == 1 { return true }
            }
            if let text = value as? String {
                switch text.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
                case "true", "yes", "1": return true
                case "false", "no", "0": return false
                default: break
                }
            }
            return nil
        }
        let agent = flag("LSUIElement"), background = flag("LSBackgroundOnly")
        if agent == true || background == true { return false }
        guard agent == false, background == false,
            bundle.object(forInfoDictionaryKey: "CFBundlePackageType") as? String == "APPL"
        else { return nil }
        return true
    }

    /// Finder-hidden application entry points (including symlinks) remain
    /// launchable. Skip private dot paths and hidden non-application containers,
    /// rather than FileManager's blanket skipsHiddenFiles filter.
    private static func bundlePaths(roots: [URL], continuing: () -> Bool) -> [URL] {
        var result = Set<URL>()
        for root in roots {
            guard continuing() else { break }
            guard
                let iterator = FileManager.default.enumerator(
                    at: root,
                    includingPropertiesForKeys: [.isHiddenKey, .isDirectoryKey, .isSymbolicLinkKey, .isPackageKey],
                    options: [.skipsPackageDescendants])
            else { continue }
            for case let url as URL in iterator {
                guard continuing() else { break }
                let dot = url.lastPathComponent.hasPrefix(".")
                if !dot && url.pathExtension.lowercased() == "app" {
                    result.insert(url.standardizedFileURL)
                    continue
                }
                let attributes = try? url.resourceValues(forKeys: [
                    .isHiddenKey, .isDirectoryKey, .isSymbolicLinkKey, .isPackageKey
                ])
                if dot || attributes?.isHidden == true, attributes?.isDirectory == true,
                    attributes?.isSymbolicLink != true, attributes?.isPackage != true
                {
                    iterator.skipDescendants()
                }
            }
        }
        return Array(result)
    }

    private static func installedBundle(_ url: URL) -> (URL, Bundle)? {
        // Foundation can keep resolving a cached Bundle for a dangling .app
        // symlink after its target was removed. Check the live directory.
        let target = url.resolvingSymlinksInPath()
        var directory: ObjCBool = false
        guard target.pathExtension.lowercased() == "app",
            FileManager.default.fileExists(atPath: target.path, isDirectory: &directory), directory.boolValue,
            let bundle = Bundle(url: target), bundle.executableURL != nil else { return nil }
        return (target, bundle)
    }

    static func installedURLs(roots: [URL], continuing: () -> Bool = { true }) -> [URL] {
        bundlePaths(roots: roots, continuing: continuing)
            .filter { installedBundle($0) != nil }.sorted { $0.path < $1.path }
    }

    private static func nonempty(_ values: String?...) -> String? {
        values.compactMap { $0 }.first { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    }

    private static func candidate(_ url: URL) -> Candidate? {
        guard let (canonical, bundle) = installedBundle(url) else { return nil }
        let name = nonempty(
            bundle.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String,
            bundle.object(forInfoDictionaryKey: "CFBundleName") as? String,
            canonical.deletingPathExtension().lastPathComponent)!
        return Candidate(url: canonical, identifier: nonempty(bundle.bundleIdentifier), name: name,
                         regularUI: declaredRegularUI(bundle))
    }

    // Bound work between budget checks. Only independent file metadata is
    // read by workers. Running instances and launch tickets stay on the owner.
    private static func installations(_ urls: [URL], continuing: () -> Bool) -> [String: Candidate] {
        let result = OSAllocatedUnfairLock(initialState: [String: Candidate]())
        for start in stride(from: 0, to: urls.count, by: 64) {
            guard continuing() else { break }
            let end = min(start + 64, urls.count)
            let width = min(6, end - start)
            DispatchQueue.concurrentPerform(iterations: width) { index in
                var found = [Candidate]()
                for offset in stride(from: start + index, to: end, by: width) {
                    if let app = candidate(urls[offset]) { found.append(app) }
                }
                result.withLock { [found] items in
                    for app in found { items[app.url.path] = app }
                }
            }
        }
        return result.withLock { $0 }
    }

    static func list(
        roots: [URL], running: [Running], path: URL? = nil, runningHint: String? = nil,
        continuing: () -> Bool = { true }
    ) -> [Entry] {
        let exact = path?.standardizedFileURL.resolvingSymlinksInPath()
        // Exact running instance/bundle IDs outrank installed entries in the SDK.
        // Compare verbatim, retain every matching lifetime, and leave ambiguity to the caller.
        // A localized name can still collide with a different installed bundle's identifier.
        let candidatesByID: [Running]
        if exact == nil, let hint = runningHint {
            candidatesByID = running.filter {
                $0.id.utf8.elementsEqual(hint.utf8) || $0.identifier?.utf8.elementsEqual(hint.utf8) == true
            }
        } else {
            candidatesByID = []
        }
        let running = candidatesByID.isEmpty ? running.filter { app in
            guard let exact else { return true }
            return app.url?.standardizedFileURL.resolvingSymlinksInPath().path == exact.path
        } : candidatesByID
        // Explicit paths may lie outside the standard enumeration roots.
        let candidates: [String: Candidate]
        if candidatesByID.isEmpty {
            let urls = exact.map { [$0] } ?? bundlePaths(roots: roots, continuing: continuing)
            candidates = installations(urls, continuing: continuing)
        } else {
            candidates = [:]
        }
        // Deduplicate observations of one native lifetime, not installations.
        // NSWorkspace supplies application instances, not arbitrary helper PIDs.
        var activeByID = [String: Running]()
        for app in running { if activeByID[app.id] == nil { activeByID[app.id] = app } }
        let paths = activeByID.compactMapValues { $0.url?.standardizedFileURL.resolvingSymlinksInPath().path }
        let activePaths = Set(paths.values)
        // An instance can have a bundle identifier without a public bundle URL.
        // Its identifier must not double as an exclusive installation selector.
        let activeIdentifiers = Set(running.compactMap(\.identifier))
        var pathsByIdentifier = [String: Set<String>]()
        for app in candidates.values {
            if let id = app.identifier { pathsByIdentifier[id, default: []].insert(app.url.path) }
        }
        let installed = candidates.values.filter { !activePaths.contains($0.url.path) }.map { app in
            // Duplicate bundle IDs must remain selectable without ambiguous resolution.
            let id = app.identifier.flatMap {
                !activeIdentifiers.contains($0) && pathsByIdentifier[$0]?.count == 1 ? $0 : nil
            } ?? app.url.path
            return (
                entry: Entry(
                    id: id, displayName: app.name, isRunning: false, path: app.url.path, identifier: app.identifier),
                regularUI: app.regularUI == true
            )
        }
        let active = activeByID.values.map { app in
            let bundle = app.url.flatMap { Bundle(url: $0) }
            let name = nonempty(
                app.name, bundle?.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String,
                bundle?.object(forInfoDictionaryKey: "CFBundleName") as? String,
                app.url?.deletingPathExtension().lastPathComponent, app.identifier, "Unnamed application")!
            return (
                entry: Entry(
                    id: app.id, displayName: name, isRunning: true,
                    path: paths[app.id], identifier: app.identifier),
                regularUI: app.regularUI == true
            )
        }
        return (installed + active).sorted {
            if $0.entry.isRunning != $1.entry.isRunning { return $0.entry.isRunning }
            if $0.regularUI != $1.regularUI { return $0.regularUI }
            let order = $0.entry.displayName.localizedStandardCompare($1.entry.displayName)
            return order == .orderedSame ? $0.entry.id < $1.entry.id : order == .orderedAscending
        }.map { $0.entry }
    }
}
