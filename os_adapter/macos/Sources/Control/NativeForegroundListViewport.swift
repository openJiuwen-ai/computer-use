// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Both rectangles are live screen points. A retained AX row can have a valid
/// frame even when its center is over the opener, outside the list entirely.
struct NativeForegroundListViewport: Equatable {
    let row: CGRect
    let viewport: CGRect

    var anchor: CGPoint { CGPoint(x: viewport.midX, y: viewport.midY) }

    var visiblePoint: CGPoint? {
        let visible = row.intersection(viewport)
        guard !visible.isEmpty, !visible.isInfinite else { return nil }
        return CGPoint(x: visible.midX, y: visible.midY)
    }

    @MainActor static func reveal(
        check: () throws -> Void, sample: () throws -> Self,
        scroll: (Self, String, Double) async throws -> Void
    ) async throws -> CGPoint {
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 3)
        try check()
        var current = try sample()
        var steps = 0
        while true {
            try check()
            if let point = current.visiblePoint { return point }
            guard steps < 8, ProcessInfo.processInfo.systemUptime < deadline,
                let move = NativeElementViewport.movement(frame: current.row, viewport: current.viewport)
            else { throw DriverError("cannot expose the original list item within the click budget", code: .inputUnavailable) }
            let before = current
            try await scroll(before, move.direction, move.pages)
            steps += 1
            let until = min(deadline, ProcessInfo.processInfo.systemUptime + 0.4)
            repeat {
                try check()
                current = try sample()
                if NativeElementViewport.progressed(
                    frame: current.row, clipped: current.row.intersection(current.viewport), window: current.viewport,
                    from: before.row, originalWindow: before.viewport, viewport: before.viewport, direction: move.direction
                ) { break }
                guard ProcessInfo.processInfo.systemUptime < until else {
                    throw DriverError("list did not scroll toward the original item", code: .inputUnavailable)
                }
                try await Task.sleep(for: .milliseconds(20))
            } while true
        }
    }
}
