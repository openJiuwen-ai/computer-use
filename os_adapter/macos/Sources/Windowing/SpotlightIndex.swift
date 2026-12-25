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
        guard let query = MDQueryCreate(nil, predicate as CFString, nil, nil),
            MDQueryExecute(query, CFOptionFlags(kMDQuerySynchronous.rawValue))
        else { return [] }
        var paths = Set<String>()
        for index in 0..<MDQueryGetResultCount(query) {
            guard let raw = MDQueryGetResultAtIndex(query, index),
                let path = MDItemCopyAttribute(
                    Unmanaged<MDItem>.fromOpaque(raw).takeUnretainedValue(), kMDItemPath) as? String
            else { return [] }
            paths.insert(URL(fileURLWithPath: path).standardizedFileURL.resolvingSymlinksInPath().path)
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
