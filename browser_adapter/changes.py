# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded change evidence in a per-document isolated world. Never export field values."""

import asyncio
import json
from contextlib import suppress
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from computer_use.interaction.read.acquisition.facts import tree_cache

from .protocols import Rejected

PROBE_ERRORS = (RuntimeError, KeyError, TimeoutError)
try:
    from playwright.async_api import Error as PlaywrightError
except ImportError:
    pass
else:
    PROBE_ERRORS += (PlaywrightError,)

# The stream lives in the isolated document, not in the model's request loop.
# Only counts cross the bridge. Retain no event history or DOM node references here.
_FEED = r"""(() => {
    const key = '__cuDomFeed';
    const mode = '%s';
    const last = globalThis[key];
    if (mode === 'stop') {
        last?.stop();
        return {active:false};
    }
    if (last) return last.read();
    if (mode !== 'start') return {active:false};
    globalThis.__cuStateProbe?.stop();
    let seq = 0, attrs = 0, text = 0, lists = 0, input = 0, tick = null;
    let waiting = null, timer = null;
    const finish = value => {
        clearTimeout(timer);
        waiting?.(value);
        waiting = null;
    };
    // Independent from focus prefetch. Observe only the last published projection.
    let scene = null, subscriber = null;
    // The isolated world owns a single pending projection. Intermediate versions
    // neither mint references nor advance the published patch baseline.
    const dialogs = () => [...document.querySelectorAll('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]')]
        .filter(el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden');
    const track = (token, compare) => {
        const url = location.href, title = document.title, modals = dialogs();
        const inspect = key => {
            if (url !== location.href) return 'critical';
            const active = dialogs();
            if (active.length !== modals.length || active.some((el,i) => el !== modals[i])) return 'critical';
            const level = compare(key);
            return level === 'critical' ? level : (level || title !== document.title) ? 'pending' : false;
        };
        scene = {token, revision:seq, latest:false, inspect, notified:false};
    };
    const cancel = id => { if (subscriber?.id === id) subscriber.finish(false); };
    const update = () => {
        if (scene.revision !== seq) {
            scene.latest = scene.inspect();
            scene.revision = seq;
        }
        return scene.latest;
    };
    const verify = (token, key) => {
        flush();
        if (!scene || scene.token !== token) return true;
        subscriber?.finish(false);
        // Recheck URL, CSS and control properties even if no mutation was emitted.
        return !!scene.inspect(key);
    };
    const watch = (token, id) => new Promise(resolve => {
        subscriber?.finish(false);
        if (!scene || scene.token !== token) return resolve(false);
        let timeout, began, count = 0;
        const finish = changed => {
            clearTimeout(timeout);
            subscriber = null;
            resolve(changed);
        };
        const check = () => {
            began = null;
            count = 0;
            if (scene?.token !== token) return finish(false);
            try {
                const level = update();
                if (level === 'critical') return finish(true);
                if (level && !scene.notified) {
                    scene.notified = true;
                    finish('pending');
                }
            } catch { finish(true); }
        };
        const schedule = () => {
            const now = performance.now();
            began ??= now;
            clearTimeout(timeout);
            const quiet = Math.min(120, 35 * ++count);
            timeout = setTimeout(check, Math.min(quiet, Math.max(0, began + 200 - now)));
        };
        subscriber = {id, schedule, finish};
        flush();
        if (scene.revision !== seq) schedule();
    });
    let focusRevision = 0, focusTick = null, scope = [];
    const bind = nodes => {
        finish(null);
        scope = nodes.map(n => new WeakRef(n));
        return ++focusRevision;
    };
    const relevant = node => scope.some(ref => {
        const el = ref.deref();
        if (!el || !el.isConnected) return true;
        if (el.contains(node)) return true;
        return el.labels && [...el.labels].some(label => label.contains(node));
    });
    const wake = related => {
        tick = performance.now();
        ++seq;
        subscriber?.schedule();
        if (!related) return;
        ++focusRevision;
        focusTick = tick;
        if (waiting) {
            clearTimeout(timer);
            timer = setTimeout(() => finish(focusRevision), 45);
        }
    };
    const next = revision => new Promise(resolve => {
        finish(null);
        waiting = resolve;
        if (revision !== focusRevision) timer = setTimeout(() => finish(focusRevision), Math.max(0, 45 - (performance.now() - focusTick)));
    });
    const accept = records => {
        if (!records.length) return;
        wake(scope.length && records.some(r => relevant(r.target)));
        for (const r of records) {
            if (r.type === 'attributes') ++attrs;
            else if (r.type === 'characterData') ++text;
            else ++lists;
        }
        globalThis[key]?.listener?.(records);
        globalThis[key]?.records?.mark(records);
        globalThis[key]?.view?.mark(records);
    };
    const observer = new MutationObserver(accept);
    const changed = e => {
        ++input;
        globalThis[key]?.view?.touch(e.target);
        wake(relevant(e.target));
    };
    const flush = () => accept(observer.takeRecords());
    const stop = () => {
        globalThis.__cuStateProbe?.stop();
        globalThis[key]?.records?.stop();
        finish(null);
        subscriber?.finish(true);
        removeEventListener('pagehide', stop);
        observer.disconnect();
        document.removeEventListener('input', changed, true);
        document.removeEventListener('change', changed, true);
        delete globalThis[key];
    };
    const read = () => {
        flush();
        return {active:true, revision:seq, focusRevision, attributes:attrs, text, childList:lists, input,
                quietMs:tick === null ? null : Math.floor(performance.now() - tick)};
    };
    const observe = root => observer.observe(root, {
        attributes:true, characterData:true, childList:true, subtree:true
    });
    observe(document);
    document.addEventListener('input', changed, true);
    document.addEventListener('change', changed, true);
    addEventListener('pagehide', stop, {once:true});
    globalThis[key] = {read, stop, flush, next, bind, track, watch, cancel, verify, observe};
    return read();
})()"""


async def wait_dom(tab, context, expression):
    params = {"contextId": context, "expression": expression, "awaitPromise": True, "returnByValue": True}
    waiter = getattr(tab.session, "wait_for_dom", None)
    result = await waiter(params) if waiter else await tab.session.send("Runtime.evaluate", params)
    return result.get("result", {}).get("value")


async def wait_scene(tab, token, final, node=None):
    """Only signal invalidation. The foreground owns snapshot IDs and all reads for delivery."""
    context = tab.observation_context
    key = uuid4().hex
    try:
        if final:
            async with asyncio.timeout(0.5):
                args = json.dumps([token, node])
                reply = await evaluate(tab, context, f"globalThis.__cuDomFeed?.verify(...{args})")
                return reply.get("value") is not False
        result = await wait_dom(tab, context, f"globalThis.__cuDomFeed?.watch({json.dumps(token)},'{key}')")
        return "pending" if result == "pending" else result is True
    except (*PROBE_ERRORS, Rejected):
        # Navigation destroys the isolated world. Revalidate through the normal snapshot path.
        return True
    except asyncio.CancelledError:
        with suppress(*PROBE_ERRORS, Rejected):
            async with asyncio.timeout(0.2):
                await evaluate(tab, context, f"globalThis.__cuDomFeed?.cancel('{key}')")
        raise


async def observation_context(tab, frame):
    """Recheck the grant after allocating a world, before installing any listeners."""
    world = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": tab.observation_world}
    )
    if getattr(tab, "grant", None):
        current = await tab.frame()
        if any(current.get(k) != frame.get(k) for k in ("id", "loaderId")):
            raise Rejected("document_changed")
    return world["executionContextId"]


async def feed(tab, frame, mode):
    if mode not in ("start", "read", "stop"):
        raise ValueError("invalid DOM observation mode")
    tab.observation_context = await observation_context(tab, frame)
    result = await evaluate(tab, tab.observation_context, _FEED % mode)
    return result.get("value", {"active": False})


# Never treat silence as proof of freshness. A batch is usable only if all its
# sources can be rechecked against the same document and cache generation.
_WATCH = r"""(() => {
    const key = '__cuStateProbe';
    globalThis[key]?.stop();
    const lease = %d;
    const hard = performance.now() + lease * 5;
    let until = performance.now() + lease;
    const targets = new Set();
    let dirty = false, stopped = false;
    const root = document.documentElement;
    if (!root || document.readyState !== 'complete') return false;
    const fields = document.querySelectorAll('input[type=checkbox],input[type=radio],option');
    if (fields.length > 512 || document.querySelector('iframe,frame,canvas')) return false;
    const state = el => el instanceof HTMLOptionElement ? el.selected : +el.checked + 2 * el.indeterminate;
    const baseline = new Map(Array.from(fields, el => [el, state(el)]));
    const focus = document.activeElement, width = innerWidth, height = innerHeight;
    const visibility = document.visibilityState;
    const stable = () => {
        for (const [el, value] of baseline) if (state(el) !== value) return false;
        return true;
    };
    // A missing observer or an expired lease is never an unchanged result.
    // Check browser-managed state that may change without a mutation record.
    const unchanged = () => {
        if (focus !== document.activeElement || width !== innerWidth || height !== innerHeight ||
            visibility !== document.visibilityState || root !== document.documentElement ||
            !stable() || document.getAnimations().length || document.adoptedStyleSheets.length ||
            document.querySelector('iframe,frame,canvas,object,embed,dialog:modal,[aria-modal=true]')) return false;
        for (const el of document.getElementsByTagName('*')) {
            if (el.shadowRoot || el.localName.includes('-')) return false;
        }
        return true;
    };
    const note = el => {
        if (dirty) return;
        const now = performance.now();
        if (now >= until) { dirty = true; return; }
        until = Math.min(hard, now + lease);
        if (!el || el === document.body || el === root || targets.size >= 128) dirty = true;
        else targets.add(el);
    };
    const observe = records => {
        if (dirty) return;
        for (const r of records) {
            if (r.type === 'attributes' &&
                !['aria-checked','aria-pressed','aria-hidden','hidden','open','style','checked','aria-expanded','aria-label','disabled'].includes(r.attributeName)) {
                dirty = true;
                return;
            }
            const el = r.type === 'characterData' ? r.target.parentElement : r.target;
            if (!el || el === document.body || el === root || el.closest(
                'head,script,style,label,textarea,[contenteditable],dialog:modal,[aria-modal=true]')) {
                dirty = true;
                return;
            }
            for (const removed of r.removedNodes) {
                if (removed.nodeType === 1 && (removed.id || removed.querySelector('[id]'))) dirty = true;
            }
            note(el);
        }
    };
    const groups = () => {
        const roots = new Set();
        for (let el of targets) {
            if (!el.isConnected || el.getRootNode() !== document) return [];
            const parent = el.parentElement;
            if (parent && parent !== document.body && parent !== root &&
                parent.childElementCount <= 12 && parent.querySelectorAll('*').length <= 32 &&
                [...targets].some(other => other !== el && other.parentElement === parent)) el = parent;
            if ([...roots].some(other => other.contains(el))) continue;
            for (const other of roots) if (el.contains(other)) roots.delete(other);
            roots.add(el);
        }
        return [...roots];
    };
    const feed = globalThis.__cuDomFeed;
    feed?.flush();
    const observer = feed ? {
        observe() { feed.listener = observe; },
        disconnect() { feed.listener = null; },
        takeRecords() { feed.flush(); return []; }
    } : new MutationObserver(observe);
    const event = e => {
        if (e.target instanceof HTMLInputElement && ['checkbox','radio'].includes(e.target.type)) note(e.target);
        else dirty = true;
    };
    const stop = () => {
        observer.disconnect();
        document.removeEventListener('input', event, true);
        document.removeEventListener('change', event, true);
        clearTimeout(timer);
        stopped = true;
        targets.clear();
        delete globalThis[key];
    };
    const timer = setTimeout(stop, lease * 5);
    observer.observe(document, {attributes:true, characterData:true, childList:true, subtree:true});
    document.addEventListener('input', event, true);
    document.addEventListener('change', event, true);
    globalThis[key] = {
        stop,
        take() {
            observe(observer.takeRecords());
            if (performance.now() >= until || dirty || stopped) return null;
            if (!targets.size) return unchanged() ? 'stable' : null;
            for (const [el, value] of baseline) {
                if (state(el) === value) continue;
                if (!el.isConnected || !(el instanceof HTMLInputElement)) return null;
                note(el);
                baseline.set(el, state(el));
            }
            const batch = groups();
            targets.clear();
            if (dirty || !batch.length || batch.length > 8) return null;
            for (const el of batch) {
                if (el.querySelector('iframe,frame,canvas,script,style,link,dialog:modal,[aria-modal=true]'))
                    return null;
                const ids = new Set([el.id, ...Array.from(el.querySelectorAll('[id]'), n => n.id)]);
                ids.delete('');
                if (ids.size) {
                    for (const node of document.querySelectorAll('[aria-labelledby],[aria-describedby],[aria-owns]')) {
                        if (el.contains(node)) continue;
                        for (const attr of ['aria-labelledby','aria-describedby','aria-owns']) {
                            if (node.getAttribute(attr)?.split(/\s+/).some(id => ids.has(id))) return null;
                        }
                    }
                }
            }
            return batch.length === 1 ? batch[0] : batch;
        },
        clean() {
            observe(observer.takeRecords());
            if (performance.now() >= until || !stable() || dirty || targets.size || stopped || root !== document.documentElement) return false;
            return getComputedStyle(root).colorScheme;
        }
    };
    return true;
})()"""


@dataclass(frozen=True)
class Watch:
    context: int
    expires: float
    epoch: object

    def valid(self):
        return self.epoch is tree_cache.window_epoch() and monotonic() < self.expires


async def evaluate(tab, context, expression, *, value=True):
    reply = await tab.session.send(
        "Runtime.evaluate", {"contextId": context, "expression": expression, "returnByValue": value}
    )
    return {} if "exceptionDetails" in reply else reply["result"]


async def arm(tab, frame):
    if not frame.get("id") or not frame.get("loaderId"):
        return None
    context = await observation_context(tab, frame)
    # A browser turn can include several seconds of inference. The isolated observer
    # must still confirm the document, focus and live state on every reuse.
    lifetime = 30.0
    watch = Watch(context, monotonic() + 5 * lifetime, tree_cache.window_epoch())
    if (await evaluate(tab, context, _WATCH % int(lifetime * 1000))).get("value") is True:
        return watch
    return None


# Piggyback on the existing freshness/appearance probe, without a second page read.
def appearance_probe(scheme):
    return """(() => {
        const scheme = (SCHEME);
        if (!scheme) return false;
        const tables = document.querySelectorAll('table,[role=table],[role=grid]');
        if (tables.length !== 1 || !tables[0].matches('table')) return scheme;
        const header = tables[0].rows[0];
        if (!header || !header.cells.length || header.cells.length > 64 ||
            ![...header.cells].every(c => c.matches('th') && c.colSpan === 1 && c.rowSpan === 1))
            return scheme;
        return {scheme, width:header.cells.length};
    })()""".replace("SCHEME", scheme)


def appearance_fields(value):
    scheme = value.get("scheme") if isinstance(value, dict) else value
    if scheme not in ("normal", "light", "dark", "only light", "only dark", "light dark", "dark light"):
        return None
    fields = {"rootColorScheme": scheme}
    if isinstance(value, dict) and type(value.get("width")) is int and 0 < value["width"] <= 64:
        fields["singleTableWidth"] = value["width"]
    return fields


async def clean(tab, watch):
    expression = appearance_probe("globalThis.__cuStateProbe?.clean()")
    reply = await evaluate(tab, watch.context, expression)
    return appearance_fields(reply.get("value")) if watch.valid() else None


STABLE = object()


async def partial(tab, watch):
    obj = await evaluate(tab, watch.context, "globalThis.__cuStateProbe?.take()", value=False)
    if obj.get("value") == "stable":
        return STABLE
    handle = obj.get("objectId")
    if not handle:
        return None
    handles = []
    try:
        if obj.get("subtype") != "array":
            result = await tab.session.send("Accessibility.getPartialAXTree", {"objectId": handle})
            return [result["nodes"]]
        reply = await tab.session.send("Runtime.getProperties", {"objectId": handle, "ownProperties": True})
        fields = {item["name"]: item.get("value", {}) for item in reply["result"]}
        handles = [item["objectId"] for item in fields.values() if "objectId" in item]
        count = fields.get("length", {}).get("value", 0)
        if not 2 <= count <= 8 or len(handles) != count:
            return None
        batches = []
        for index in range(count):
            handle_id = fields[str(index)]["objectId"]
            result = await tab.session.send("Accessibility.getPartialAXTree", {"objectId": handle_id})
            batches.append(result["nodes"])
        return batches
    finally:
        for item in [*handles, handle]:
            with suppress(*PROBE_ERRORS):
                await tab.session.send("Runtime.releaseObject", {"objectId": item})


def enabled():
    return tree_cache.incremental() and not tree_cache.forced_generation()


async def confirm(tab, watch):
    try:
        return await clean(tab, watch)
    except PROBE_ERRORS:
        return None
