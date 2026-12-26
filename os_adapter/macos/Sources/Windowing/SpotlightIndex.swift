// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreServices
import Foundation

/// Spotlight can display a different localized name from the driver's Bundle.
/// A name is useful for keyboard input only if it resolves to the selected path.
enum SpotlightIndex {
    static func applicationPaths(named name: String) -> Set<String> {
        guard !name.isEmpty, name.utf16.count <= 255,
            name.rangeOfCharacter(from: .controlCharacters.union(CharacterSet(charactersIn: "\"\\*?"))) == nil
        else { return [] }
        let predicate = "(kMDItemDisplayName == \"\(name)\"c) && (kMDItemContentType == 'com.apple.application-bundle')"
        guard let query = MDQueryCreate(nil, predicate as CFString, nil, nil) else { return [] }
        let mode = CFOptionFlags(kMDQuerySynchronous.rawValue)
        guard MDQueryExecute(query, mode) else { return [] }

        let indices = 0..<MDQueryGetResultCount(query)
        return installationPaths(indices.lazy.map { index -> String? in
            guard let result = MDQueryGetResultAtIndex(query, index) else { return nil }
            let item = Unmanaged<MDItem>.fromOpaque(result).takeUnretainedValue()
            return MDItemCopyAttribute(item, kMDItemPath) as? String
        })
    }

    /// Dropping a single unreadable hit could make an ambiguous name look unique.
    static func installationPaths(_ hits: some Sequence<String?>) -> Set<String> {
        var paths = Set<String>()
        for hit in hits {
            guard let path = hit, path.hasPrefix("/") else { return [] }
            let bundle = URL(fileURLWithPath: path, isDirectory: true)
            paths.insert(bundle.standardizedFileURL.resolvingSymlinksInPath().path)
        }
        return paths
    }

    static func searchName(for installation: NativeInstallation) -> String? {
        guard let item = MDItemCreateWithURL(nil, installation.url as CFURL),
            let name = MDItemCopyAttribute(item, kMDItemDisplayName) as? String,
            applicationPaths(named: name) == [installation.url.path]
        else { return nil }
        return name
    }
}
