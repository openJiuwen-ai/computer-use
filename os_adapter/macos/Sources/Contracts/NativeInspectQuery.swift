// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Decode once, before native target access. This is wire shape validation;
/// platform field support and live scope checks stay in the selected collector.
enum NativeInspectQuery {
    /// Window facts for pixels are distinct from provider/content discovery.
    enum SurfaceProfile: Equatable { case accessibility, visual, foreground }
    enum Viewport { case explicit, feedback, lookup }
    struct ChildrenPage {
        let cursor: String?
        let limit: Int

        init(_ raw: Any?) throws {
            let p = try object(raw, keys: ["cursor", "limit"])
            cursor = p["cursor"] is NSNull ? nil : try string(p["cursor"], label: "childrenPage.cursor")
            limit = try NativeInspectQuery.integer(p["limit"], label: "childrenPage.limit", range: 1...1999)
        }
    }
    struct RelationPage {
        let property: String
        let page: ChildrenPage

        init(_ raw: Any?) throws {
            let p = try object(raw, keys: ["property", "cursor", "limit"])
            property = try string(p["property"], label: "relationPage.property")
            page = try ChildrenPage(["cursor": p["cursor"]!, "limit": p["limit"]!])
        }
    }
    struct Actuator: Equatable {
        let node: String
        let relation: String
        let region: String?
        let bar: String?
        let anchor: String?
        var references: [String] { [node] + [region, bar, anchor].compactMap { $0 } }
        var wire: [String: Any] {
            var value: [String: Any] = ["node": node, "relation": relation]
            if let region { value["region"] = region }
            if let bar { value["bar"] = bar }
            if let anchor { value["anchor"] = anchor }
            return value
        }

        init(_ raw: Any?) throws {
            relation = try string((raw as? [String: Any])?["relation"], label: "actuator.relation")
            guard ["containedEditor", "scrollPage", "scrollPointer", "controlPart"].contains(relation) else {
                throw DriverError("unsupported actuator relation", code: .invalidRequest)
            }
            var keys: Set<String> =
                relation == "scrollPage"
                ? ["node", "relation", "region", "bar"]
                : relation == "scrollPointer" ? ["node", "relation", "region"] : ["node", "relation"]
            if relation == "scrollPointer", (raw as? [String: Any])?["anchor"] != nil { keys.insert("anchor") }
            let p = try object(raw, keys: keys)
            node = try string(p["node"], label: "actuator.node")
            region =
                ["scrollPage", "scrollPointer"].contains(relation)
                ? try string(p["region"], label: "actuator.region") : nil
            bar = relation == "scrollPage" ? try string(p["bar"], label: "actuator.bar") : nil
            anchor = try p["anchor"].map { try string($0, label: "actuator.anchor") }
            if let anchor, anchor == region {
                throw DriverError("a wheel anchor must be separate from its native scroll area", code: .invalidRequest)
            }
            if relation == "scrollPage", node == region || node == bar {
                throw DriverError("a page button must be distinct from its scroll area and bar", code: .invalidRequest)
            }
        }
    }

    enum Receiver: Equatable {
        case virtualFocus(popup: String, via: String)
        case containedFocus(node: String)
        case ancestorFocus(node: String)
        var reference: String {
            switch self {
            case .virtualFocus(let popup, _): return popup
            case .containedFocus(let node), .ancestorFocus(let node): return node
            }
        }
        var wire: [String: Any] {
            switch self {
            case .virtualFocus(let popup, let via): return ["relation": "virtualFocus", "popup": popup, "via": via]
            case .containedFocus(let node): return ["relation": "containedFocus", "node": node]
            case .ancestorFocus(let node): return ["relation": "ancestorFocus", "node": node]
            }
        }
        init(_ raw: Any?) throws {
            switch (raw as? [String: Any])?["relation"] as? String {
            case "virtualFocus":
                let p = try object(raw, keys: ["relation", "popup", "via"])
                guard let via = p["via"] as? String, ["owns", "linked"].contains(via) else {
                    throw DriverError("unsupported virtual receiver relationship", code: .invalidRequest)
                }
                self = .virtualFocus(popup: try string(p["popup"], label: "receiver.popup"), via: via)
            case "containedFocus":
                let p = try object(raw, keys: ["relation", "node"])
                self = .containedFocus(node: try string(p["node"], label: "receiver.node"))
            case "ancestorFocus":
                let p = try object(raw, keys: ["relation", "node"])
                self = .ancestorFocus(node: try string(p["node"], label: "receiver.node"))
            default: throw DriverError("unsupported receiver relationship", code: .invalidRequest)
            }
        }
    }

    struct Dependency: Equatable {
        let observed: String
        let node: String
        let fields: [String]
        let actions: Bool
        let relations: [String]
        var wire: [String: Any] {
            ["observed": observed, "node": node, "fields": fields, "actions": actions, "relations": relations]
        }

        init(_ raw: Any?) throws {
            let p = try object(raw, keys: ["observed", "node", "fields", "actions", "relations"])
            observed = try string(p["observed"], label: "basis.observed")
            node = try string(p["node"], label: "basis.node")
            fields = try NativeInspectQuery.names(p["fields"], label: "basis.fields", min: 0, max: 32)
            actions = try boolean(p["actions"], label: "basis.actions")
            relations = try NativeInspectQuery.names(p["relations"], label: "basis.relations", min: 0, max: 16)
            guard !fields.isEmpty || actions || !relations.isEmpty else {
                throw DriverError("empty selection dependency", code: .invalidRequest)
            }
        }
    }

    enum ApplicationScope {
        case all(includeEnded: Bool, windowSummary: Bool = false)
        case path(String), installation(String), preferringRunning(String), runningOnly
    }
    case applications(ApplicationScope)
    case windowCatalogue(appName: String)
    case surfaceBatch(applications: [String], profile: SurfaceProfile)
    case launch
    case surfaces(application: String, profile: SurfaceProfile, responseWindow: String? = nil)
    case roots(application: String, applicationContent: Bool)
    case inputContext(
        within: [String], actuator: Actuator?, receiver: Receiver?, basis: [Dependency], currentReceiver: Bool)
    case nodes(
        fields: [String], maxNodes: Int, maxDepth: Int, childrenPage: ChildrenPage?, relationPage: RelationPage?,
        advertisedFields: [String], followRelations: [String], textContent: Bool, actionDetail: NativeActionDetail,
        focusedElement: Bool, shareAttributeCatalogues: Bool, preserveWindowReadRefresh: Bool,
        settleResultRowsMs: Int?, observationBase: Int?, viewport: Viewport? = nil)
    case relation(property: String, cursor: String?, limit: Int)
    case capturedText(ref: String, offset: Int, length: Int)

    var observesNodes: Bool {
        switch self {
        case .nodes, .relation: return true
        default: return false
        }
    }

    init(_ raw: Any?) throws {
        let kind = try string((raw as? [String: Any])?["kind"], label: "query.kind")
        switch kind {
        case "launch":
            _ = try object(raw, keys: ["kind"])
            self = .launch
        case "applications":
            let keys = Set((raw as? [String: Any])?.keys.map { $0 } ?? [])
            if keys.contains("path") {
                let p = try object(raw, keys: ["kind", "path"])
                let path = try string(p["path"], label: "path")
                guard path.hasPrefix("/") else {
                    throw DriverError("application path must be absolute", code: .invalidRequest)
                }
                self = .applications(.path(path))
            } else if keys.contains("runningOnly") {
                let p = try object(raw, keys: ["kind", "runningOnly"])
                guard try boolean(p["runningOnly"], label: "runningOnly") else {
                    throw DriverError("runningOnly must be true when requested", code: .invalidRequest)
                }
                self = .applications(.runningOnly)
            } else if keys.contains("runningHint") {
                let p = try object(raw, keys: ["kind", "runningHint"])
                let hint = try string(p["runningHint"], label: "runningHint")
                guard !hint.hasPrefix("/") else {
                    throw DriverError("absolute applications require path discovery", code: .invalidRequest)
                }
                self = .applications(.preferringRunning(hint))
            } else if keys.contains("installation") {
                let p = try object(raw, keys: ["kind", "installation"])
                self = .applications(.installation(try string(p["installation"], label: "installation")))
            } else {
                let includeEnded = keys.contains("includeEnded")
                let summary = keys.contains("windowSummary")
                let p = try object(raw, keys: keys.intersection(["kind", "includeEnded", "windowSummary"]))
                if summary, try !boolean(p["windowSummary"], label: "windowSummary") {
                    throw DriverError("windowSummary must be true when requested", code: .invalidRequest)
                }
                if includeEnded, try !boolean(p["includeEnded"], label: "includeEnded") {
                    throw DriverError("includeEnded must be true when requested", code: .invalidRequest)
                }
                self = .applications(.all(includeEnded: includeEnded, windowSummary: summary))
            }
        case "windowCatalogue":
            let p = try object(raw, keys: ["kind", "appName"])
            self = .windowCatalogue(appName: try string(p["appName"], label: "appName"))
        case "surfaceBatch":
            let hasProfile = (raw as? [String: Any])?.keys.contains("profile") == true
            let p = try object(raw, keys: hasProfile ? ["kind", "applications", "profile"] : ["kind", "applications"])
            if hasProfile, try string(p["profile"], label: "profile") != "visual" {
                throw DriverError("unsupported surface profile", code: .invalidRequest)
            }
            self = .surfaceBatch(
                applications: try Self.names(p["applications"], label: "applications", min: 1, max: 64),
                profile: hasProfile ? .visual : .accessibility)
        case "surfaces":
            let hasProfile = (raw as? [String: Any])?.keys.contains("profile") == true
            let response = (raw as? [String: Any])?["profile"] as? String == "response"
            var keys: Set<String> = ["kind", "application"]
            if hasProfile { keys.insert("profile") }
            if response { keys.insert("responseWindow") }
            let p = try object(raw, keys: keys)
            let profile = hasProfile ? try string(p["profile"], label: "profile") : nil
            if let profile, !["visual", "response", "foreground"].contains(profile) {
                throw DriverError("unsupported surface profile", code: .invalidRequest)
            }
            self = .surfaces(application: try string(p["application"], label: "application"),
                profile: profile == "visual" ? .visual : (profile == "foreground" ? .foreground : .accessibility),
                responseWindow: response ? try string(p["responseWindow"], label: "responseWindow") : nil)
        case "roots":
            let content = (raw as? [String: Any])?.keys.contains("applicationContent") == true
            let p = try object(raw, keys: content ? ["kind", "application", "applicationContent"] : ["kind", "application"])
            self = .roots(
                application: try string(p["application"], label: "application"),
                applicationContent: content ? try boolean(p["applicationContent"], label: "applicationContent") : false)
        case "inputContext":
            let hasActuator = (raw as? [String: Any])?.keys.contains("actuator") == true
            let hasReceiver = (raw as? [String: Any])?.keys.contains("receiver") == true
            let hasBasis = (raw as? [String: Any])?.keys.contains("basis") == true
            let hasCurrentReceiver = (raw as? [String: Any])?.keys.contains("currentReceiver") == true
            let p = try object(
                raw,
                keys: Set(
                    ["kind", "within"] + (hasActuator ? ["actuator"] : []) + (hasReceiver ? ["receiver"] : [])
                        + (hasBasis ? ["basis"] : []) + (hasCurrentReceiver ? ["currentReceiver"] : [])))
            if hasCurrentReceiver {
                guard try boolean(p["currentReceiver"], label: "currentReceiver"),
                    !hasActuator && !hasReceiver && !hasBasis
                else {
                    throw DriverError("current receiver discovery requires an unselected scope", code: .invalidRequest)
                }
            }
            var basis = [Dependency]()
            if hasBasis {
                guard hasActuator || hasReceiver, let entries = p["basis"] as? [Any], (1...512).contains(entries.count)
                else {
                    throw DriverError(
                        "selection basis requires an actuator or receiver and 1...512 entries", code: .invalidRequest)
                }
                basis = try entries.map(Dependency.init)
                guard Set(basis.map { [$0.observed, $0.node] }).count == basis.count else {
                    throw DriverError("duplicate selection dependency", code: .invalidRequest)
                }
            }
            guard !hasReceiver || hasBasis else {
                throw DriverError("a receiver relation requires selection dependencies", code: .invalidRequest)
            }
            let actuator = hasActuator ? try Actuator(p["actuator"]) : nil
            guard actuator?.relation != "scrollPointer" || !basis.isEmpty else {
                throw DriverError("element scrolling requires semantic selection dependencies", code: .invalidRequest)
            }
            guard !hasReceiver || actuator == nil || actuator?.relation == "containedEditor" else {
                throw DriverError("receiver relation requires an editor actuator", code: .invalidRequest)
            }
            self = .inputContext(
                within: try Self.names(p["within"], label: "within", min: 0, max: 16), actuator: actuator,
                receiver: hasReceiver ? try Receiver(p["receiver"]) : nil, basis: basis,
                currentReceiver: hasCurrentReceiver)
        case "nodes":
            let hasPage = (raw as? [String: Any])?.keys.contains("childrenPage") == true
            let hasRelationPage = (raw as? [String: Any])?.keys.contains("relationPage") == true
            let hasAdvertised = (raw as? [String: Any])?.keys.contains("advertisedFields") == true
            let hasFollow = (raw as? [String: Any])?.keys.contains("followRelations") == true
            let hasText = (raw as? [String: Any])?.keys.contains("textContent") == true
            let hasActions = (raw as? [String: Any])?.keys.contains("actionDetail") == true
            let hasFocus = (raw as? [String: Any])?.keys.contains("focusedElement") == true
            let sharesCatalogues = (raw as? [String: Any])?.keys.contains("shareAttributeCatalogues") == true
            let hasPreserveRefresh = (raw as? [String: Any])?.keys.contains("preserveWindowReadRefresh") == true
            let hasResultRowBudget = (raw as? [String: Any])?.keys.contains("settleResultRowsMs") == true
            var keys: Set<String> = ["kind", "fields", "maxNodes", "maxDepth"]
            if (raw as? [String: Any])?["visibleOnly"] != nil { keys.insert("visibleOnly") }
            if (raw as? [String: Any])?["viewportFeedback"] != nil { keys.insert("viewportFeedback") }
            if (raw as? [String: Any])?["viewportLookup"] != nil { keys.insert("viewportLookup") }
            if hasPage { keys.insert("childrenPage") }
            if hasAdvertised { keys.insert("advertisedFields") }
            if hasRelationPage { keys.insert("relationPage") }
            if hasFollow { keys.insert("followRelations") }
            if hasText { keys.insert("textContent") }
            if hasActions { keys.insert("actionDetail") }
            if hasFocus { keys.insert("focusedElement") }
            if sharesCatalogues { keys.insert("shareAttributeCatalogues") }
            if (raw as? [String: Any])?["observationBase"] != nil { keys.insert("observationBase") }
            if hasPreserveRefresh { keys.insert("preserveWindowReadRefresh") }
            if hasResultRowBudget { keys.insert("settleResultRowsMs") }
            let p = try object(raw, keys: keys)
            if sharesCatalogues, try !boolean(p["shareAttributeCatalogues"], label: "shareAttributeCatalogues") {
                throw DriverError("shareAttributeCatalogues must be true when requested", code: .invalidRequest)
            }
            let fields = try Self.names(p["fields"], label: "fields", min: 1, max: 128)
            let advertised =
                hasAdvertised ? try Self.names(p["advertisedFields"], label: "advertisedFields", min: 1, max: 128) : []
            guard Set(advertised).isSubset(of: Set(fields)) else {
                throw DriverError("advertised fields must be a subset of the requested fields", code: .invalidRequest)
            }
            let maxNodes = try Self.integer(p["maxNodes"], label: "maxNodes", range: 1...2000)
            let maxDepth = try Self.integer(p["maxDepth"], label: "maxDepth", range: 0...2000)
            let page = hasPage ? try ChildrenPage(p["childrenPage"]) : nil
            let relationPage = hasRelationPage ? try RelationPage(p["relationPage"]) : nil
            guard !(hasPage && hasRelationPage) else {
                throw DriverError("select one root relation page", code: .invalidRequest)
            }
            if let selected = relationPage?.page ?? page, maxDepth < 1 || selected.limit >= maxNodes {
                throw DriverError(
                    "a relation page needs depth and space for its root and targets", code: .invalidRequest)
            }
            let actionDetail: NativeActionDetail
            if hasActions {
                guard let selected = NativeActionDetail(rawValue: try string(p["actionDetail"], label: "actionDetail"))
                else { throw DriverError("unsupported action detail profile", code: .invalidRequest) }
                actionDetail = selected
            } else { actionDetail = .full }
            let feedback = try p["viewportFeedback"].map { try boolean($0, label: "viewportFeedback") } ?? false
            let lookup = try p["viewportLookup"].map { try boolean($0, label: "viewportLookup") } ?? false
            let visible = try p["visibleOnly"].map { try boolean($0, label: "visibleOnly") } ?? false
            let window = try p["focusedElement"].map { try boolean($0, label: "focusedElement") } ?? false
            if (feedback || lookup) && !visible || (feedback && lookup) {
                throw DriverError("select one visible window profile", code: .invalidRequest)
            }
            if visible && (!window || hasPage || hasRelationPage || hasFollow || hasText || hasAdvertised
                || actionDetail != .none) {
                throw DriverError("visibleOnly requires a window tree without detail queries", code: .invalidRequest)
            }
            self = .nodes(
                fields: fields, maxNodes: maxNodes, maxDepth: maxDepth, childrenPage: page, relationPage: relationPage,
                advertisedFields: advertised,
                followRelations: hasFollow
                    ? try Self.names(p["followRelations"], label: "followRelations", min: 1, max: 16) : [],
                textContent: hasText ? try boolean(p["textContent"], label: "textContent") : false,
                actionDetail: actionDetail,
                focusedElement: window,
                shareAttributeCatalogues: sharesCatalogues,
                preserveWindowReadRefresh: hasPreserveRefresh
                    ? try boolean(p["preserveWindowReadRefresh"], label: "preserveWindowReadRefresh") : false,
                settleResultRowsMs: try p["settleResultRowsMs"].map {
                    try Self.integer($0, label: "settleResultRowsMs", range: 1...1850)
                },
                observationBase: try p["observationBase"].map {
                    try Self.integer($0, label: "observationBase", range: 0...9_007_199_254_740_991)
                }, viewport: visible ? (lookup ? .lookup : feedback ? .feedback : .explicit) : nil)
        case "relation":
            let p = try object(raw, keys: ["kind", "property", "cursor", "limit"])
            self = .relation(
                property: try string(p["property"], label: "property"),
                cursor: p["cursor"] is NSNull ? nil : try string(p["cursor"], label: "cursor"),
                limit: try Self.integer(p["limit"], label: "limit", range: 1...2000))
        case "capturedText":
            let p = try object(raw, keys: ["kind", "textRef", "offset", "length"])
            self = .capturedText(
                ref: try string(p["textRef"], label: "textRef"),
                offset: try Self.integer(p["offset"], label: "offset", range: 0...9_007_199_254_740_991),
                length: try Self.integer(p["length"], label: "length", range: 2...16_384))
        default: throw DriverError("unknown native inspection query", code: .invalidRequest)
        }
    }

    private static func names(_ value: Any?, label: String, min: Int, max: Int) throws -> [String] {
        guard let names = value as? [String], (min...max).contains(names.count), Set(names).count == names.count else {
            throw DriverError("invalid native query \(label)", code: .invalidRequest)
        }
        return try names.map { try string($0, label: label) }
    }

    private static func integer(_ value: Any?, label: String, range: ClosedRange<Int>) throws -> Int {
        let value = try number(value, label: label)
        guard value.rounded() == value, (Double(range.lowerBound)...Double(range.upperBound)).contains(value) else {
            throw DriverError("invalid native query \(label)", code: .invalidRequest)
        }
        return Int(value)
    }
}
