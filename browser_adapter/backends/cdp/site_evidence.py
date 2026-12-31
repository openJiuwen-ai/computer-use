# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Show directly evidenced destinations for visible links and form controls."""

import re
from urllib.parse import urlsplit

from ...protocols import Rejected
from ...site import site_path

_FORMS = r"""(() => {
    const visible = e => e.getClientRects().length && e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true});
    const result = [];
    for (const el of document.querySelectorAll('button, input[type=submit]')) {
        if (!el.form || el.type !== 'submit' || !visible(el)) continue;
        const action = el.hasAttribute('formaction') ? el.formAction : el.form.action;
        const text = el.innerText || el.getAttribute('aria-label') || el.title;
        if (text) result.push({name:text.trim().slice(0,120), action});
        if (result.length >= 12) break;
    }
    // Keep actual DOM order. AX neighbors alone cannot associate a label with a link.
    const links = [], headings = [];
    const heading = 'h1,h2,h3,h4,h5,h6,[role="heading"]';
    const rendered = el => !el.closest('[hidden],[inert],[aria-hidden="true" i]') && visible(el)
        && Array.from(el.getClientRects()).some(r => r.width > 0 && r.height > 0);
    const clean = text => (text || "").replace(/\s+/g, " ").trim().slice(0, 160);
    const label = el => clean(el.innerText) || clean(el.title) || clean(el.getAttribute("aria-label"))
        || clean(Array.from(el.querySelectorAll("img[alt]")).find(rendered)?.alt);
    for (const a of document.querySelectorAll("a[href]")) {
        if (a.protocol !== "https:" || a.username || a.password || a.port || a.hasAttribute("download") ||
            a.pathname === "/" || a.href.length > 4096 || a.closest('[hidden],[inert],[aria-hidden="true" i]') ||
            (a.origin === location.origin && a.pathname === location.pathname)) continue;
        let title = rendered(a) ? label(a) : "";
        if (!title) {
            // Empty overlay anchors need an explicit card boundary with exactly one destination.
            // Do not associate a nearby heading from a different card or a carousel.
            const card = a.closest('article,li,[role="listitem"],[itemscope]') || a.parentElement;
            if (!card || card.matches("body,main,header,nav,footer,section") || !rendered(card) ||
                card.querySelectorAll("a[href]").length !== 1 || !a.getClientRects().length ||
                getComputedStyle(a).visibility !== "visible") continue;
            const headings = Array.from(card.querySelectorAll(
                'h1,h2,h3,h4,h5,h6,[role="heading"],[itemprop="name"]'
            )).filter(rendered);
            const names = Array.from(card.querySelectorAll("[title]")).filter(el =>
                rendered(el) && clean(el.title) && clean(el.title) === clean(el.innerText));
            const candidates = headings.length ? headings : names.length ? names :
                Array.from(card.querySelectorAll("img[alt]")).filter(rendered);
            if (candidates.length !== 1) continue;
            title = clean(candidates[0].alt) || label(candidates[0]);
        }
        // A card title can share a path with its rating, map and thumbnail.
        // Only associate a heading when the anchor itself carries the heading.
        if (title && rendered(a) && (a.closest(heading) || a.querySelector(heading))) {
            headings.push({title, href:a.href});
        } else if (title && links.length < 140) {
            links.push({title, href:a.href});
        }
        if (headings.length >= 40) break;
    }
    const navigation = performance.getEntriesByType('navigation')[0];
    return {forms:result, headings, links, redirects:navigation?.redirectCount || 0};
})()"""


def _visible_links(domain, rows):
    """Paths are read evidence only. Drop ambiguity introduced by stripping queries."""
    by_path = {}
    ambiguous = set()
    for row in rows:
        title = row.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 160:
            continue
        try:
            path = site_path(domain, row.get("href"))
        except Rejected:
            continue
        if len(path) >= 512 or urlsplit(path).path == "/":
            continue
        if path in by_path and by_path[path] != title:
            ambiguous.add(path)
        by_path[path] = title
    return [{"title": title, "path": path} for path, title in by_path.items() if path not in ambiguous][:40]


async def enrich(tab, snapshot):
    frame = await tab.frame()
    if frame["loaderId"] != snapshot["documentId"]:
        raise Rejected("document_changed")
    ctx = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
    )
    result = await tab.session.send("Runtime.evaluate", {
        "contextId": ctx["executionContextId"], "expression": _FORMS, "returnByValue": True,
    })
    domain = tab.access.site_domain
    forms = []
    evidence = result["result"].get("value", {})
    headings = _visible_links(domain, evidence.get("headings", []))
    links = _visible_links(domain, evidence.get("links", []))
    text = snapshot.pop("text", None)
    requested = popup_path(tab)
    if requested:
        snapshot["requestedPopupPath"] = requested
    if headings:
        snapshot["headingLinks"] = headings
    if links:
        snapshot["visibleLinks"] = links
    for item in evidence.get("forms", []):
        try:
            path = site_path(domain, item["action"])
        except Rejected:
            continue
        forms.append({"button": item["name"], "destination": path})
    if forms:
        prior_document, prior_forms = getattr(tab, "prior_forms", (None, {}))
        current = {item["button"]: item["destination"] for item in forms}
        if prior_document == snapshot["documentId"]:
            for item in forms:
                previous = prior_forms.get(item["button"])
                if previous and previous != item["destination"]:
                    item["previousDestination"] = previous
        tab.prior_forms = (snapshot["documentId"], current)
        snapshot["forms"] = forms
    if _result_document(tab, snapshot):
        snapshot["redirectCount"] = evidence.get("redirects", 0)
        snapshot["afterSubmission"] = (
            "New document. Verify a results list and matching filters, not just a successful click. "
            "If filters disappeared use a different visible search entry, or report the blocker."
        )
    links = []
    for ref, url in tab.refs.links():
        try:
            dest = site_path(domain, url)
        except Rejected:
            continue
        if len(dest) < 512 and urlsplit(dest).path != "/":
            links.append({"ref": ref, "path": dest})
    if text is not None:
        # An unnamed control may perform a different action than the adjacent title.
        paths = {item["ref"]: item["path"] for item in links}

        def unnamed(match):
            destination = paths.get(match[2], "")
            return (match[1] + "unnamed " + match[3] + " (read-only) " + destination).rstrip()

        snapshot["text"] = re.sub(
            r"^( *)\[(e[0-9]+)\] (link|button|togglebutton)(?: \[[a-z=]+\])*$", unnamed, text, flags=re.MULTILINE
        )
    if links:
        snapshot["linkPaths"] = links[:100]


def popup_path(tab):
    """Only the request from the current task, never the contents of another tab."""
    requested = tab.session.connection.popup_urls.get(tab.session.session_id)
    if requested:
        try:
            path = site_path(tab.access.site_domain, requested)
            if len(path) < 512 and urlsplit(path).path != "/":
                return path
        except Rejected:
            return None


def _result_document(tab, snapshot):
    """Do not carry result guidance into unrelated later pages."""
    previous = getattr(tab, "last_submission", None)
    if not previous or not getattr(tab, "expect_result", False):
        return False
    current = snapshot["documentId"]
    if previous[1] == current or snapshot.get("readiness"):
        return False
    if tab.result_document is None:
        tab.result_document = current
    if tab.result_document != current:
        tab.expect_result = False
    return tab.expect_result
