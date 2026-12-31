# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Page-local takeover signals and read-only, origin-bounded result links."""

import json
from urllib.parse import urlsplit
from uuid import uuid4

from ...cards import card_links
from ...protocols import Rejected


async def watch_input(tab):
    """Only the event category and timestamp leave this isolated world. No values or keys."""
    name = "taskInput" + uuid4().hex
    world = "computer-use-task-input"
    source = """
    (() => {
        const notify = globalThis[BINDING];
        // Retain only the last ordinary mouse pair locally. No DOM values,
        // coordinates or key names are returned to the host.
        let down, up;
        const stamp = event => Math.round(Date.now() - (performance.now() - event.timeStamp));
        const ordinary = event => event.pointerType === "mouse" && event.button === 0 && event.isPrimary &&
            !event.shiftKey && !event.metaKey && !event.ctrlKey && !event.altKey;
        globalThis[BINDING + "Match"] = ([id, press, release, x, y]) => {
            const near = (packet, t) => packet && Math.abs(packet[0] - t) <= 16 &&
                Math.abs(packet[1] - x) <= 1 && Math.abs(packet[2] - y) <= 1;
            const matched = down && down[0] === id && near(down, press) && near(up, release);
            down = up = undefined;
            return !!matched;
        };
        addEventListener("pointerup", event => {
            if (event.isTrusted && down && ordinary(event) && event.pointerId === down[3]) {
                up = [stamp(event), event.screenX, event.screenY];
            }
        }, {capture:true, passive:true});
        const input = event => {
            if (!event.isTrusted) return;
            // DOM high-resolution time and the wall clock can drift during long tasks.
            // Measure the event's age on the monotonic clock and map it to current epoch time.
            const time = stamp(event);
            down = up = undefined;
            if (event.type === "pointerdown" && ordinary(event) && window === window.top) {
                const current = down = [time, event.screenX, event.screenY, event.pointerId];
                setTimeout(() => { if (down === current) down = up = undefined; }, 10000);
            }
            notify(event.type + ":" + time);
        };
        for (const kind of ["pointerdown", "keydown", "wheel", "touchstart", "paste", "drop", "cut",
                            "compositionstart"]) {
            addEventListener(kind, input, {capture:true, passive:true});
        }
    })()
    """.replace("BINDING", json.dumps(name))
    tab.session.connection.input_watchers[tab.session.session_id] = name
    await tab.session.send("Page.enable")
    await tab.session.send("Runtime.enable")
    await tab.session.send("Runtime.addBinding", {"name": name, "executionContextName": world})
    await tab.session.send("Page.addScriptToEvaluateOnNewDocument", {
        "source": source, "worldName": world, "runImmediately": True,
    })


_CARDS = r"""(() => {
    const rows = [];
    for (const el of document.querySelectorAll('[data-sku]')) {
        const sku = el.getAttribute('data-sku');
        if (!/^[0-9]{1,20}$/.test(sku) || !el.getClientRects().length ||
            el.closest('[hidden],[aria-hidden=true]') ||
            !el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})) continue;
        const line = el.innerText.split('\n').map(x => x.trim()).filter(Boolean);
        const label = Array.from(el.querySelectorAll('[title]')).find(x =>
            x.getClientRects().length && x.title.trim().length > 2 && line.includes(x.title.trim()));
        if (!label || !label.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})) continue;
        rows.push({sku, title: label.title.replace(/\s+/g,' ').trim().slice(0,180)});
        if (rows.length >= 15) break;
    }
    return rows;
})()"""


_LINKS = r"""(() => {
    const [origins, paths] = RULES;
    const results = new Map();
    for (const a of document.querySelectorAll("a[href]")) {
        let url;
        try { url = new URL(a.href); } catch { continue; }
        if (!origins.includes(url.origin) || url.username || url.password) continue;
        if (paths.length && !paths.some(path => url.pathname.startsWith(path))) continue;
        if (!a.getClientRects().length || a.closest("[hidden],[aria-hidden=true]")) continue;
        const style = getComputedStyle(a);
        if (style.visibility !== "visible" || style.opacity === "0") continue;
        const link = url.origin + url.pathname;
        if (link.length > 512) continue;
        const title = (a.innerText || a.getAttribute("aria-label") || a.title ||
                       a.querySelector("img[alt]")?.alt || "").replace(/\s+/g, " ").trim().slice(0,180);
        if (!title || (results.get(link)?.length || 0) >= title.length) continue;
        if (results.size < 15 || results.has(link)) results.set(link, title);
    }
    return [...results].map(([url, title]) => ({url, title}));
})()"""


async def result_links(tab, access, document):
    """Collect candidates in DOM order. Returning a URL never authorizes navigating to it."""
    frame = await tab.frame()
    if frame["loaderId"] != document:
        raise Rejected("document_changed")
    world = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-results"}
    )
    expression = _LINKS.replace("RULES", json.dumps([access.link_origins, access.link_paths]))
    if access.card_template:
        expression = _CARDS
    result = await tab.session.send("Runtime.evaluate", {
        "contextId": world["executionContextId"], "expression": expression, "returnByValue": True,
    })
    rows = result["result"].get("value")
    if not isinstance(rows, list):
        raise Rejected("result_links_unavailable")
    if access.card_template:
        return card_links(access, rows)
    for row in rows:
        parsed = urlsplit(row["url"])
        if f"{parsed.scheme}://{parsed.netloc}" not in access.link_origins or parsed.query or parsed.fragment:
            raise Rejected("unexpected_link")
        if access.link_paths and not parsed.path.startswith(access.link_paths):
            raise Rejected("unexpected_link")
    return rows
