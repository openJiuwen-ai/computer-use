# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only repeated content in the existing isolated DOM feed."""

import json
from uuid import uuid4

from . import changes
from .protocols import Rejected
from .record_query import QUERY

# Use visible text nodes only. Never export DOM attributes, form values or URLs.
_READ = r"""(({after, token, query}) => {
    const feed = globalThis.__cuDomFeed;
    if (!feed) return null;
    feed.flush();
    if (!feed.records) {
        __QUERY__
        const ids = new WeakMap();
        let tables = [], previousQuery = null, activeTable = null;
        const exclude = 'script,style,noscript,template,input,select,textarea,option,[contenteditable],'+
            '[role=textbox],[hidden],[aria-hidden=true]';
        let serial = 0, roots = [], rows = new Map(), baseline = new Map(), version = null;
        let rebuild = true, timer = null, overflow = false;
        const dirty = new Set();
        let cached = null;
        const memo = (signature, compute) => {
            const revision = feed.read().revision;
            if (cached && cached.signature === signature && cached.revision === revision &&
                performance.now() < cached.expires) return cached.data;
            const data = compute();
            cached = {signature, revision, data, expires:performance.now() + 500};
            return data;
        };
        const visible = el => el.isConnected && !el.closest(exclude) && el.getClientRects().length &&
            getComputedStyle(el).visibility === 'visible';
        const discover = () => {
            if (activeTable != null) {
                const container = tables[activeTable];
                const items = container ? [...container.querySelectorAll('tr,[role=row]')].filter(el =>
                    el.closest('table,[role=table],[role=grid]') === container && visible(el)) : [];
                overflow = !container || items.length > 300;
                return items.slice(0, 300);
            }
            const found = new Set();
            const selector = 'li,tr,article,[role=row],[role=listitem],[role=article]';
            for (const el of document.querySelectorAll(selector)) found.add(el);
            const seen = new Set();
            for (const el of document.querySelectorAll('a[href],img,h2,h3,[role=link]')) {
                for (let p = el.parentElement, i = 0; p && i < 4; p = p.parentElement, ++i) {
                    if (seen.has(p) || p.childElementCount < 3 || p.closest('a[href]')) continue;
                    seen.add(p);
                    const children = [...p.children].filter(c => c.matches('div,section,a') &&
                        (c.matches('a[href]') || c.querySelector('a[href],img,h2,h3,[role=link]')));
                    if (children.length >= 3 && children.length * 2 >= p.childElementCount)
                        for (const c of children) found.add(c);
                }
            }
            // Prefer leaf groups for nested page layouts, preserving semantic rows.
            const outer = new Set();
            for (const el of found) {
                for (let p = el.parentElement; p; p = p.parentElement)
                    if (found.has(p) && !p.matches(selector)) outer.add(p);
            }
            const items = [...found].filter(el => !outer.has(el) && !el.parentElement?.closest(selector)
                && visible(el)).sort((a,b) => a.compareDocumentPosition(b) & 4 ? -1 : 1);
            overflow = items.length > 300;
            return items.slice(0, 300);
        };
        const extract = el => {
            if (!ids.has(el)) ids.set(el, 'r' + (++serial));
            const cells = [...el.children].filter(c => c.matches('td,th,[role=cell],[role=gridcell],[role=columnheader]'));
            const values = cells.map(() => '');
            let group = null;
            const titles = new Map();
            const status = el.querySelector('[role=status],[itemprop=availability]');
            let state = '';
            const fields = [], walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
            let size = 0, clipped = false;
            for (let n; (n = walker.nextNode());) {
                const text = n.data.trim().replace(/\s+/g, ' ');
                if (!text || !visible(n.parentElement) || n.parentElement.isContentEditable) continue;
                if (fields.length >= 64 || size + text.length > 1200) { clipped = true; break; }
                const pos = cells.indexOf(n.parentElement.closest('td,th,[role=cell],[role=gridcell],[role=columnheader]'));
                if (pos >= 0) {
                    // Keep adjacent inline fragments intact but separate embedded lists/badges.
                    const block = n.parentElement.closest('li,p,div,ul,ol,[role=listitem]');
                    if (values[pos] && block !== group) values[pos] += ' ';
                    values[pos] += text;
                    group = block;
                }
                const heading = n.parentElement.closest('h1,h2,h3,h4,h5,h6,[role=heading],[itemprop=name]');
                if (heading && el.contains(heading)) titles.set(heading, (titles.get(heading) || '') + text);
                if (status?.contains(n)) state += text;
                fields.push(text);
                size += text.length;
            }
            const kind = el.matches('tr,[role=row]') ? 'row' : el.matches('article,[role=article]') ? 'article' : 'item';
            const title = [...titles.values()].find(t => t && !numeric(t)) ||
                fields.find(t => !numeric(t)) || '';
            const row = {id:ids.get(el), kind, fields, title, status:state, clipped};
            if (kind === 'row' && cells.length) {
                row.table = tables.indexOf(el.closest('table,[role=table],[role=grid]'));
                row.cells = values;
                row.header = cells.every(c => c.matches('th,[role=columnheader]'));
                if (cells.some(c => c.colSpan > 1 || c.rowSpan > 1)) row.clipped = true;
            }
            return row;
        };
        const catalogue = () => {
            const entries = [];
            const containers = document.querySelectorAll('table,[role=table],[role=grid]');
            for (let i = 0; i < containers.length && entries.length < 12; ++i) {
                const container = containers[i];
                if (!visible(container)) continue;
                const group = [...container.querySelectorAll('tr,[role=row]')].filter(el =>
                    el.closest('table,[role=table],[role=grid]') === container && visible(el));
                if (!group.length) continue;
                const sample = group.slice(0, 3).map(extract);
                const preview = row => (row?.cells || []).slice(0, 20).map(v => v.slice(0, 64));
                entries.push({table:i, rows:group.length, columns:preview(sample.find(r => r.header)),
                    sample:preview(sample.find(r => !r.header))});
            }
            return {tables:entries, totalTables:containers.length};
        };
        const refresh = () => {
            clearTimeout(timer);
            timer = null;
            if (rebuild || dirty.size) cached = null;
            if (rebuild) {
                tables = [...document.querySelectorAll('table,[role=table],[role=grid]')];
                roots = discover();
                rows = new Map(roots.map(el => [el, extract(el)]));
            } else {
                for (const root of dirty) rows.set(root, extract(root));
            }
            dirty.clear();
            rebuild = false;
        };
        feed.records = {
            mark(batch) {
                cached = null;
                for (const change of batch) {
                    const root = roots.find(el => el.contains(change.target));
                    if (root && (change.type === 'characterData' || (change.type === 'childList' &&
                        [...change.addedNodes, ...change.removedNodes].every(n => n.nodeType === Node.TEXT_NODE))))
                        dirty.add(root);
                    else if (change.type !== 'characterData') { rebuild = true; break; }
                }
                if ((rebuild || dirty.size) && !timer) timer = setTimeout(refresh, 150);
            },
            stop() { clearTimeout(timer); },
            read(after, token, query, probe=false) {
                if (query?.limit === 0 && Object.keys(query).length === 1) {
                    const stats = memo("catalogue", catalogue);
                    const published = JSON.stringify(stats);
                    feed.track(token, () => published !== JSON.stringify(catalogue()));
                    version = null;
                    baseline.clear();
                    return {records:[], order:[], removed:[], patch:false, stats,
                        truncated:stats.totalTables > stats.tables.length};
                }
                query = scopeQuery(query);
                if (activeTable !== (query?.table ?? null)) {
                    activeTable = query?.table ?? null;
                    rebuild = true;
                }
                refresh();
                const signature = JSON.stringify(query);
                const patch = !!after && after === version && previousQuery === signature;
                if (!probe) previousQuery = signature;
                const list = [...rows.values()];
                const {stats, selected} = query ? memo(signature, () => calculate(list, query)) : {
                    selected:list.map(({id, kind, fields, clipped}) => ({id, kind, fields, ...(clipped ? {clipped} : {})}))
                };
                const next = new Map(), records = [];
                let size = 0, truncated = overflow || list.some(row => row.clipped);
                for (const row of selected) {
                    if (!row.fields.length && !row.clipped) continue;
                    const value = JSON.stringify(row);
                    if ((size += value.length) > 48000) { truncated = true; break; }
                    next.set(row.id, value);
                    if (!patch || baseline.get(row.id) !== value) records.push(row);
                    if (row.clipped) truncated = true;
                }
                const removed = patch ? [...baseline.keys()].filter(id => !next.has(id)) : [];
                if (probe) return {records, removed, order:[...next.keys()], truncated, stats};
                baseline = next;
                version = token;
                const metadata = JSON.stringify([[...next.keys()], truncated, stats]);
                feed.track(token, () => {
                    const test = this.read(token, token, query, true);
                    return test.records.length || test.removed.length ||
                        metadata !== JSON.stringify([test.order, test.truncated, test.stats]);
                });
                return {records, removed, order:[...next.keys()], truncated, patch, stats};
            }
        };
    }
    return feed.records.read(after, token, query);
})(__PARAMS__)""".replace("__QUERY__", QUERY)


async def snapshot(tab, frame, after, query=None):
    token = uuid4().hex
    params = json.dumps({"after": after, "token": token, "query": query}, sort_keys=True, allow_nan=False)
    expression = _READ.replace("__PARAMS__", "JSON.parse(" + json.dumps(params) + ")")
    reply = await changes.evaluate(tab, tab.observation_context, expression)
    current = await tab.frame()
    if any(current.get(k) != frame.get(k) for k in ("id", "loaderId")):
        raise Rejected("document_changed")
    value = reply.get("value")
    if not isinstance(value, dict):
        raise Rejected("observer_unavailable")
    return {**value, "scope": "records", "documentId": frame["loaderId"], "snapshotId": token}
