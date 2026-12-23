// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

extension AXAttributeReader {
    /// The current declaration list determines the exact identity, value
    /// and selection requests. Both the owner and a sibling worker use this
    /// same profile. A prior field list never instructs a provider.
    struct Profile: Sendable {
        let readable: [String]
        let advertised: [String]
        let textContent: Bool
        private let readableSet: Set<String>

        init(readable: [String], advertised: [String], textContent: Bool) {
            self.readable = readable
            readableSet = Set(readable)
            self.advertised = advertised
            self.textContent = textContent
        }

        func select(_ catalogue: AXFactEncoding.AttributeCatalogue?, identity: Bool) -> Selection {
            let unavailable = catalogue?.failures(advertised) ?? [:]
            let sampled =
                unavailable.isEmpty
                ? readable : readable.filter { unavailable[$0]?["state"] as? String != "unsupported" }
            var fields = sampled
            let deferRange = textContent && identity
            if deferRange, catalogue?.declared?.contains(kAXSelectedTextRangeAttribute) == false {
                fields.removeAll { $0 == kAXSelectedTextRangeAttribute }
            }
            let positions =
                identity
                ? catalogue.map { AXIdentity.positionRequest(ElementIdentity.keys, declared: $0.declared) } : nil
            if let positions { fields += positions.keys.filter { !fields.contains($0) } }
            return Selection(
                fields: fields, sampled: unavailable.isEmpty ? readableSet : Set(sampled), unavailable: unavailable,
                identity: positions, deferRange: deferRange)
        }
    }
    struct Selection {
        let fields: [String]
        let sampled: Set<String>
        let unavailable: [String: [String: Any]]
        let identity: AXIdentity.PositionRequest?
        let deferRange: Bool
    }
}
