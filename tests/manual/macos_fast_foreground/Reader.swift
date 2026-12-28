// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

// One persistent process. Positions and sizes are global display points, including negative origins.
struct Item: Encodable {
    let parent: Int?
    let role: String
    let label: String
    let value: String?
    let enabled: Bool?
    let rect: [Double]
}

struct Frame: Encodable {
    let pid: pid_t
    var items: [Item] = []
    var visited = 0
    var failures = 0
    var clipped = 0
    var limited = false
}

func element(_ owner: AXUIElement, _ name: String) -> AXUIElement? {
    var raw: CFTypeRef?
    guard AXUIElementCopyAttributeValue(owner, name as CFString, &raw) == .success, let raw,
        CFGetTypeID(raw) == AXUIElementGetTypeID() else { return nil }
    return unsafeDowncast(raw, to: AXUIElement.self)
}

let desktop = AXUIElementCreateSystemWide()
func front() -> (pid_t, AXUIElement)? {
    _ = RunLoop.current.run(mode: .default, before: Date())
    guard let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier else { return nil }
    let app = AXUIElementCreateApplication(pid)
    var active: CFTypeRef?
    guard AXUIElementCopyAttributeValue(app, kAXFrontmostAttribute as CFString, &active) == .success,
        (active as? Bool) == true,
        let window = element(app, kAXFocusedWindowAttribute) else { return nil }
    return (pid, window)
}

let fields = ["AXRole", "AXTitle", "AXDescription", "AXValue", "AXEnabled", "AXPosition", "AXSize",
              "AXVisibleChildren", "AXChildren", "AXSubrole"] as CFArray

func bounds(_ position: AnyObject, _ size: AnyObject) -> CGRect? {
    guard CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID() else { return nil }
    var point = CGPoint.zero
    var extent = CGSize.zero
    guard AXValueGetValue(unsafeDowncast(position, to: AXValue.self), .cgPoint, &point),
        AXValueGetValue(unsafeDowncast(size, to: AXValue.self), .cgSize, &extent),
        point.x.isFinite, point.y.isFinite, extent.width.isFinite, extent.height.isFinite else { return nil }
    return CGRect(origin: point, size: extent)
}

func text(_ value: AnyObject) -> String {
    if let string = value as? String { return String(string.prefix(240)) }
    if let number = value as? NSNumber { return number.stringValue }
    return ""
}

let geometryFields = ["AXFrame", "AXVisibleChildren", "AXChildren"] as CFArray
let readVisibleRows = !CommandLine.arguments.contains("--all-rows")
let workers = min(16, max(1, Int(CommandLine.arguments.dropFirst().first ?? "4") ?? 4))

// A worker owns one slot for the duration of each AX call. Only the caller
// mutates the traversal, after the whole group of requests has returned.
final class Query {
    let node: AXUIElement
    let parent: Int?
    let viewport: CGRect
    var values: [AnyObject]?
    var outside = false
    let geometryFirst: Bool

    init(_ node: AXUIElement, _ parent: Int?, _ viewport: CGRect, geometryFirst: Bool = false) {
        self.geometryFirst = geometryFirst
        self.node = node
        self.parent = parent
        self.viewport = viewport
    }

    func fetch(displays: [CGRect]) {
        var raw: CFArray?
        // Wide lists often expose every offscreen button. Skip only leaves
        // with known offscreen geometry. Missing AXFrame falls through.
        if geometryFirst, AXUIElementCopyMultipleAttributeValues(node, geometryFields, [], &raw) == .success,
            let list = raw as? [AnyObject], list.count == 3,
            CFGetTypeID(list[0]) == AXValueGetTypeID(),
            (list[1] as? [AXUIElement] ?? list[2] as? [AXUIElement] ?? []).isEmpty {
            var rect = CGRect.zero
            if AXValueGetValue(unsafeDowncast(list[0], to: AXValue.self), .cgRect, &rect),
                !rect.isEmpty, !displays.contains(where: { $0.intersects(rect.intersection(viewport)) }) {
                outside = true
                return
            }
        }
        raw = nil
        if AXUIElementCopyMultipleAttributeValues(node, fields, [], &raw) == .success,
            let raw, CFArrayGetCount(raw) == CFArrayGetCount(fields) {
            values = raw as [AnyObject]
        }
    }
}

// A table can expose the same cells through both its rows and its columns.
// Following the column index would re-expand every row clipped by the provider.
func tableChildren(_ table: AXUIElement, fallback: [AXUIElement]) -> [AXUIElement] {
    let attributes = ["AXVisibleRows", "AXRows", "AXColumns", "AXHeader"] as CFArray
    var raw: CFArray?
    guard AXUIElementCopyMultipleAttributeValues(table, attributes, [], &raw) == .success,
        let values = raw as? [AnyObject], values.count == 4,
        let visible = values[0] as? [AXUIElement], !visible.isEmpty,
        let rows = values[1] as? [AXUIElement], visible.count < rows.count,
        let columns = values[2] as? [AXUIElement] else { return fallback }
    let allRows = Set(rows)
    guard visible.allSatisfy(allRows.contains) else { return fallback }
    let indexed = allRows.union(columns)
    var children = fallback.filter { !indexed.contains($0) }
    if CFGetTypeID(values[3]) == AXUIElementGetTypeID() {
        children.append(unsafeDowncast(values[3], to: AXUIElement.self))
    }
    return children + visible
}

func read(_ pid: pid_t, _ root: AXUIElement) -> Frame {
    let displays = NSScreen.screens.compactMap { screen -> CGRect? in
        guard let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { return nil }
        return CGDisplayBounds(id.uint32Value)
    }
    var frame = Frame(pid: pid)
    var queue = [Query(root, nil, .infinite)]
    var seen: Set<AXUIElement> = [root]
    while !queue.isEmpty {
        let batch = queue
        queue.removeAll(keepingCapacity: true)
        let width = min(workers, batch.count)
        DispatchQueue.concurrentPerform(iterations: width) { worker in
            for i in stride(from: worker, to: batch.count, by: width) {
                batch[i].fetch(displays: displays)
            }
        }
        frame.visited += batch.count
        for query in batch {
            if query.outside {
                frame.clipped += 1
                continue
            }
            let parent = query.parent
            let viewport = query.viewport
            guard let values = query.values else {
                frame.failures += 1
                continue
            }
            let role = values[0] as? String ?? ""
            var nextParent = parent
            var nextViewport = viewport
            if let rect = bounds(values[5], values[6]), !rect.isEmpty {
                let shown = rect.intersection(viewport)
                let screenPart = displays.map { $0.intersection(shown) }.filter { !$0.isEmpty }
                    .max { $0.width * $0.height < $1.width * $1.height }
                if let part = screenPart {
                    let label = text(values[1])
                    let value = values[9] as? String == "AXSecureTextField" ? "" : text(values[3])
                    nextParent = frame.items.count
                    frame.items.append(Item(
                        parent: parent, role: role, label: label.isEmpty ? text(values[2]) : label,
                        value: value.isEmpty ? nil : value, enabled: (values[4] as? NSNumber)?.boolValue,
                        rect: [part.minX, part.minY, part.width, part.height]))
                } else {
                    frame.clipped += 1
                    if role == "AXWindow" || role == "AXScrollArea" || role == "AXRow" || role == "AXWebArea" {
                        continue
                    }
                }
                if role == "AXWindow" || role == "AXScrollArea" {
                    nextViewport = shown
                }
            }
            // A geometry-less wrapper can still own visible children.
            let ordinary = values[7] as? [AXUIElement] ?? values[8] as? [AXUIElement] ?? []
            let children = readVisibleRows && role == "AXTable"
                ? tableChildren(query.node, fallback: ordinary) : ordinary
            for child in children {
                guard seen.count < 10000 else {
                    frame.limited = true
                    break
                }
                if seen.insert(child).inserted {
                    queue.append(Query(child, nextParent, nextViewport, geometryFirst: children.count >= 100))
                }
            }
        }
    }
    return frame
}

func reply(_ request: String) throws -> Data {
    guard let (pid, window) = front() else { return Data("null".utf8) }
    let args = request.split(separator: " ")
    if args.first == "guard", args.count == 4, Int32(args[1]) == pid,
        let x = Float(args[2]), let y = Float(args[3]) {
        var hit: AXUIElement?
        guard AXUIElementCopyElementAtPosition(desktop, x, y, &hit) == .success, let hit else { return Data("null".utf8) }
        var owner: pid_t = 0
        guard AXUIElementGetPid(hit, &owner) == .success, owner == pid else { return Data("null".utf8) }
        var titles = [String]()
        var current: AXUIElement? = hit
        for _ in 0..<4 {
            guard let node = current else { break }
            for key in ["AXTitle", "AXDescription", "AXValue"] {
                var value: CFTypeRef?
                if AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success,
                    let label = value as? String, label.hasPrefix("Probe-") { titles.append(label) }
            }
            if !titles.isEmpty { break }
            current = element(node, kAXParentAttribute)
        }
        guard let (endPID, endWindow) = front(), endPID == pid, CFEqual(window, endWindow) else {
            return Data("null".utf8)
        }
        return try JSONSerialization.data(withJSONObject: ["owner": owner, "labels": titles])
    }
    if let command = args.first, ["point", "grid", "nearby", "refine", "adaptive"].contains(command), args.count == 4,
        Int32(args[1]) == pid, let x = Double(args[2]), let y = Double(args[3]) {
        let hits = sampleWindow(window, command: command, point: CGPoint(x: x, y: y))
        guard let (endPID, endWindow) = front(), endPID == pid, CFEqual(window, endWindow) else {
            return Data("null".utf8)
        }
        return try JSONEncoder().encode(hits)
    }
    guard request == "read" || request == "read \(pid)" else { return Data("null".utf8) }
    let snapshot = read(pid, window)
    guard let (endPID, endWindow) = front(), endPID == pid, CFEqual(window, endWindow) else { return Data("null".utf8) }
    return try JSONEncoder().encode(snapshot)
}

@main struct Reader {
    static func main() {
        while let request = readLine() {
            autoreleasepool {
                var data = (try? reply(request)) ?? Data("null".utf8)
                data.append(10)
                FileHandle.standardOutput.write(data)
            }
        }
    }
}
