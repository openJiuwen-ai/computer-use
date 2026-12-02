// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: decode a fixed query and borrow the existing operation; reject a changed scope before collection.
@MainActor enum ResolveNativeReadRequestPass {
    static func run(_ raw: Any?, operation: (Any?) throws -> NativeOperation) throws -> NativeReadRequest {
        let optionalBudget = (raw as? [String: Any])?["observationBudgetMs"] != nil
        let p = try object(raw, keys: optionalBudget ? ["operation", "target", "query", "observationBudgetMs"]
                           : ["operation", "target", "query"])
        let query = try NativeInspectQuery(p["query"])
        let op = try operation(p["operation"])
        try op.check()
        var observationBudgetMs: Int?
        if optionalBudget {
            let eligible: Bool
            switch query { case .nodes, .surfaces: eligible = !op.writable; default: eligible = false }
            let milliseconds = try number(p["observationBudgetMs"], label: "observationBudgetMs")
            guard eligible, milliseconds.rounded() == milliseconds, (1...120_000).contains(milliseconds) else {
                throw DriverError("observationBudgetMs requires a read-only nodes/surfaces query and 1...120000 ms",
                                  code: .invalidRequest)
            }
            observationBudgetMs = Int(milliseconds)
        }
        guard let requested = p["target"] as? [String: Any],
            query.observesNodes ? op.permitsObservation(requested) : op.permits(requested)
        else { throw DriverError("operation target changed", code: .staleTarget) }
        return NativeReadRequest(params: p, query: query, operation: op, requested: requested,
                                 observationBudgetMs: observationBudgetMs)
    }
}
