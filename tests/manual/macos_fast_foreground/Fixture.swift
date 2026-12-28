// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import WebKit

// A real scrollable document. Alternating pages have disjoint sets of button labels.
let cols = 6, rows = 10, width = 104, height = 40
let pageSize = rows * cols
let pages = Int(CommandLine.arguments[2])!
let viewport = NSRect(x: 0, y: 0, width: cols * width, height: rows * height)

final class Document: NSView {
    override var isFlipped: Bool { true }
}

final class Fixture: NSObject, WKScriptMessageHandler {
    let window = NSWindow(contentRect: viewport, styleMask: [.titled], backing: .buffered, defer: false)
    let scroll = NSScrollView(frame: viewport)
    var page = 0

    func send(_ id: Int) {
        let origin = window.convertToScreen(viewport)
        let pointer = NSEvent.mouseLocation
        let y0 = NSScreen.screens[0].frame.maxY
        let geometry = [origin.minX, y0 - origin.maxY, pointer.x, y0 - pointer.y]
        let coords = geometry.map { String(Int($0.rounded())) }.joined(separator: " ")
        FileHandle.standardOutput.write(Data("\(id) \(page) \(coords)\n".utf8))
    }

    func native() {
        let document = Document(frame: NSRect(x: 0, y: 0, width: cols * width, height: rows * height * pages))
        for id in 0..<(pageSize * pages) {
            let button = NSButton(title: "Probe-\(id)", target: self, action: #selector(pressed(_:)))
            button.bezelStyle = .regularSquare
            button.frame = NSRect(x: id % cols * width + 4, y: id / cols * height + 3,
                                  width: width - 8, height: height - 6)
            button.tag = id
            document.addSubview(button)
        }
        scroll.documentView = document
        window.contentView = scroll
        NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            guard event.characters == "n" else { return event }
            self.advance(-1)
            return nil
        }
    }

    @objc func pressed(_ button: NSButton) { advance(button.tag) }

    func advance(_ id: Int) {
        page = (page + 1) % pages
        scroll.contentView.scroll(to: NSPoint(x: 0, y: page * rows * height))
        scroll.reflectScrolledClipView(scroll.contentView)
        send(id)
    }

    // The read-only experiments turn pages internally. No pointer or key is sent.
    func nextPage() {
        if let web = window.contentView as? WKWebView {
            web.evaluateJavaScript("advance(-1)")
        } else {
            advance(-1)
        }
    }

    func web(layout: String) {
        let table = layout == "table"
        let small = layout == "small"
        let tiny = layout == "tiny"
        let columns = layout == "columns"
        let covered = layout == "covered"
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "receipt")
        let web = WKWebView(frame: viewport, configuration: config)
        window.contentView = web
        web.loadHTMLString("""
            <style>
            body { margin:0; display:grid; grid-template-columns:repeat(\(cols),\(width)px) }
            [role=table] { grid-column: 1/-1 }
            [role=row] { display:grid; grid-template-columns:repeat(\(cols),\(width)px) }
            [role=cell] { display:grid }
            button { margin:3px 4px; height:\(height-6)px }
            </style>
            <body><script>
            let page=0;
            function advance(id) {
              page=(page+1)%\(pages);
              scrollTo(0,page*\(rows*height));
              window.webkit.messageHandlers.receipt.postMessage([id,page]);
            }
            function group(parent, role) {
              const g=document.createElement('div');
              g.setAttribute('role',role);
              parent.appendChild(g);
              return g;
            }
            const table=\(table) ? group(document.body, 'table') : null;
            let row;
            const nrows=\(rows*pages);
            for (let i=0;i<\(pageSize*pages);i++) {
              const id=\(columns) ? (i%nrows)*\(cols)+Math.floor(i/nrows) : i;
              const b=document.createElement('button');
              b.textContent='Probe-'+id;
              b.onclick=()=>advance(id);
              if (\(tiny) || (\(small) && id%3===0)) {
                b.setAttribute('aria-label',b.textContent);
                b.textContent='';
                b.style.cssText='width:14px;height:14px;min-width:0;padding:0;margin:13px 45px;appearance:none;background:navy;border:0';
              }
              if (\(columns)) {
                b.style.gridRow=1+Math.floor(id/\(cols));
                b.style.gridColumn=1+id%\(cols);
              }
              if (table && id%\(cols)===0) row=group(table,'row');
              const parent=table ? group(row,'cell') : document.body;
              parent.appendChild(b);
            }
            if (\(covered)) {
              const cover=document.createElement('button');
              cover.textContent='Probe-\(pageSize*pages)';
              cover.style.cssText='position:fixed;top:0;left:0;width:\(width-8)px;z-index:2';
              document.body.appendChild(cover);
            }
            if (\(CommandLine.arguments.contains("--step"))) {
              window.webkit.messageHandlers.receipt.postMessage([-2,0]);
            }
            onkeydown=e=>{if(e.key==='n')advance(-1)};
            </script></body>
            """, baseURL: nil)
        window.makeFirstResponder(web)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [Int], body.count == 2 else { return }
        page = body[1]
        send(body[0])
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let fixture = Fixture()
if CommandLine.arguments[1] == "native" {
    fixture.native()
} else {
    fixture.web(layout: CommandLine.arguments[1])
}
fixture.window.title = "CUA foreground probe"
fixture.window.animationBehavior = .none
fixture.window.isMovable = false
fixture.window.center()
fixture.window.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps: true)
if CommandLine.arguments.contains("--step") {
    if CommandLine.arguments[1] == "native" { fixture.send(-2) }
    DispatchQueue.global().async {
        while let line = readLine() {
            if line == "next" { DispatchQueue.main.async { fixture.nextPage() } }
        }
    }
}
app.run()
