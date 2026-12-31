# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A bounded native HTML projection inside the page's isolated observation world."""

import json
from contextlib import suppress
from dataclasses import dataclass
from uuid import uuid4

from . import changes, overlay
from .protocols import Rejected

# Keys only identify live nodes in this world. Never put handles, attributes or form values in model text.
_INSTALL = r"""(() => {
    const feed = globalThis.__cuDomFeed;
    if (!feed || !document.body) return null;
    if (feed.view) return feed.view.OPERATION;
    const ids = new WeakMap(), keys = new Map(), literals = new Map();
    // Only text-only edits can reuse the shape. Never assume a quiet observer implies stable CSS or properties.
    // Index changes once per delivery baseline. Never retain input values.
    const boundary = 'tr,li,article,section,nav,fieldset,[role=row],[role=listitem],[role=group],[role=region]';
    let touched, changedAncestors, guarded, slides = new Set();
    function touch(node) {
        if (!touched) return;
        for (; node && !touched.has(node); node=node.parentNode) touched.add(node);
    }
    function mark(records) {
        if (touched) for (const change of records) {
            touch(change.target);
            // Scroll handlers often update CSS variables on <html>. Verify
            // effective root styling below instead of vetoing every such write.
            if (change.type === 'attributes' &&
                !(change.target === document.documentElement && change.attributeName === 'style'))
                changedAncestors.add(change.target);
            for (const node of change.addedNodes) changedAncestors.add(node);
        }
        if (dirty) return;
        if (dependencies.size) {dirty=true;return;}
        for (const r of records) {
            const literal = literals.get(r.target);
            if (r.type !== 'characterData' || !literal || !text(r.target.data)) {
                dirty = true;
                return;
            }
            literal[2] = text(r.target.data);
        }
    }
    let serial = 0, baseline = null, previous = [], rows = [], guards = new Map(), dirty = true;
    const id = node => {
        if (!ids.has(node)) ids.set(node, TOKEN + ':' + ++serial);
        return ids.get(node);
    };
    const shadows = new WeakSet();
    const container = el => id(el.parentElement || el.getRootNode().host);
    const text = s => s.replace(/\s+/gu, ' ').trim();
    const style = el => {
        const s = getComputedStyle(el);
        const generated = pseudo => {
            const value = getComputedStyle(el,pseudo).content;
            return ['none','normal','""','" "'].includes(value) ? '' : value;
        };
        return [s.display, s.visibility, s.contentVisibility, s.textTransform, s.cursor,
                generated('::before'), generated('::after')].join('|');
    };
    function visible(el) {
        if (guards.size >= 4096) throw Error('DOM budget');
        let signature = guards.get(el);
        if (!signature) {
            signature = style(el);
            guards.set(el, signature);
        }
        const [display, visibility, content] = signature.split('|');
        return display !== 'none' && visibility === 'visible' && content !== 'hidden' &&
            !el.matches('[inert],[aria-hidden=true],script,style,template,noscript,input[type=hidden]');
    }
    const state = el => {
        const props = {};
        if (el.matches(':disabled') || el.closest('[aria-disabled=true]')) props.disabled = true;
        if (el.readOnly || el.ariaReadOnly === 'true') props.readonly = true;
        if (el.required || el.ariaRequired === 'true') props.required = true;
        for (const name of ['checked','pressed','selected','expanded']) {
            const v = el.getAttribute('aria-'+name);
            if (v === 'mixed') props[name] = v;
            if (v === 'true' || v === 'false') props[name] = v === 'true';
        }
        if (el.matches('input[type=checkbox],input[type=radio]'))
            props.checked = el.indeterminate ? 'mixed' : el.checked;
        if (el instanceof HTMLOptionElement) props.selected = el.selected;
        if (el instanceof HTMLSelectElement && !el.multiple && el.size<=1)
            props.expanded = CSS.supports('selector(:open)') && el.matches(':open');
        if (el.matches('a[href],area[href]')) props.url = el.href;
        if (el instanceof HTMLImageElement) props.url = el.currentSrc || el.src;
        return props;
    };
    const roles = {BUTTON:'button', TEXTAREA:'textbox', H1:'heading', H2:'heading', H3:'heading',
        H4:'heading', H5:'heading', H6:'heading', TABLE:'table', TR:'row', TD:'cell', TH:'columnheader',
        UL:'list', OL:'list', LI:'listitem', MAIN:'main', NAV:'navigation', ARTICLE:'article',
        IMG:'image', OPTION:'option', ASIDE:'complementary', BLOCKQUOTE:'blockquote'};
    const controls = new Set(('button link checkbox radio switch textbox searchbox combobox spinbutton slider '+
        'option listbox menuitem menuitemradio menuitemcheckbox tab treeitem image').split(' '));
    const containers = new Set(('navigation search main note banner complementary contentinfo list listitem '+
        'article group row rowgroup cell columnheader rowheader table heading region form status alert toolbar '+
        'menu menubar tablist tabpanel tree grid gridcell dialog separator progressbar').split(' '));
    const inputs = {checkbox:'checkbox', radio:'radio', search:'searchbox', number:'spinbutton',
        text:'textbox', email:'textbox', password:'textbox', tel:'textbox', url:'textbox',
        button:'button', submit:'button', reset:'button', range:'slider'};
    const ignored = 'script,style,template,noscript,input[type=hidden]';
    const barrier = 'iframe,frame,canvas,object,embed,video,audio,[aria-owns]';
    const fields = 'input,textarea,select,[contenteditable],[role=textbox],[role=searchbox]';
    const complex = '__localAX';
    const dependencies = new Set();
    const dynamic = new Map();
    DISMISS
    function pointerLabel(el) {
        if (el.childElementCount || !el.matches('img,div,span,i') ||
            guards.get(el)?.split('|')[4] !== 'pointer' ||
            el.hasAttribute('role') || el.hasAttribute('aria-labelledby') ||
            el.closest('a[href],button,label,[role=button],[role=link],[contenteditable]')) return '';
        const panel = panelOf(el.parentElement);
        if (panel && dismiss(el,panel)) return '关闭';
        if (!el.matches('[onclick],[tabindex]:not([tabindex="-1"])')) return '';
        return text(el.ariaLabel || el.alt || el.title || el.innerText || '');
    }
    function roleOf(el) {
        const aria = el.getAttribute('role')?.trim().split(/\s+/)[0];
        if (aria === 'img') return 'image';
        if (controls.has(aria) || containers.has(aria)) return aria;
        if (el.matches('a[href],area[href]')) return 'link';
        if (el.tagName === 'A' && el.tabIndex >= 0 && getComputedStyle(el).cursor === 'pointer') return 'link';
        if (el.tagName === 'INPUT') return inputs[el.type] || complex;
        if (el.tagName === 'SELECT') return el.multiple || el.size > 1 ? 'listbox' : 'combobox';
        if (el.matches('summary,[contenteditable]:not([contenteditable=false])')) return complex;
        if (el.matches('svg[aria-label]')) return 'image';
        if (aria && !['none','presentation','generic'].includes(aria)) return complex;
        if (roles[el.tagName]) return roles[el.tagName];
        if (el.matches('[onclick],[tabindex]:not([tabindex="-1"])')) return complex;
        return '';
    }
    // Only leaf-like markup may contribute to a control's name. Never concatenate an editor's contents.
    function inline(el, depth=0, exclude=null) {
        if (depth>20 || el.shadowRoot || el.isContentEditable) return null;
        const pieces = [];
        for (const n of el.childNodes) {
            if (n === exclude) continue;
            if (n.nodeType === 3) pieces.push(n.data);
            if (n.nodeType !== 1 || !visible(n)) continue;
            if (n.matches(fields + ',button,a[href],' + barrier)) return null;
            const separate = !guards.get(n).startsWith('inline|') || guards.get(el)?.startsWith('flex|');
            if (separate) pieces.push(' ');
            if (n.matches('svg,img')) {
                pieces.push(n.getAttribute('aria-label') || n.getAttribute('alt') ||
                    n.querySelector('title')?.textContent || '');
                if (separate) pieces.push(' ');
                continue;
            }
            const value = n.getAttribute('aria-label') || n.getAttribute('title') || inline(n,depth+1,exclude);
            if (value === null) return null;
            pieces.push(value);
            if (separate) pieces.push(' ');
        }
        return text(pieces.join(''));
    }
    function label(el,role) {
        const ids = el.getAttribute('aria-labelledby')?.trim();
        if (ids) {
            const labels = [];
            for (const key of ids.split(/\s+/)) {
                const source = el.getRootNode().getElementById(key);
                if (!source || source.matches(fields) || source.closest('[contenteditable]') ||
                    source.hasAttribute('aria-labelledby') || !visible(source) || !source.getClientRects().length)
                    return null;
                dependencies.add(source);
                const value = source.getAttribute('aria-label') || inline(source);
                if (!value) return null;
                labels.push(value);
            }
            return text(labels.join(' '));
        }
        if (el.getAttribute('aria-label')?.trim()) return text(el.getAttribute('aria-label'));
        if (role === 'image') return text(el.getAttribute('alt') ?? el.getAttribute('title') ?? '');
        if (el.matches('input[type=submit],input[type=button],input[type=reset]'))
            return el.getAttribute('value') ? text(el.getAttribute('value')) : null;
        if (el.labels?.length) {
            const labels = [];
            for (const source of el.labels) {
                if (!visible(source) || !source.getClientRects().length) return null;
                dependencies.add(source);
                const value = inline(source,0,el);
                if (!value) return null;
                labels.push(value);
            }
            return text(labels.join(' '));
        }
        if (el.matches(fields)) return text(el.getAttribute('title') || el.placeholder || '');
        if (el.matches('option')) return text(el.label);
        const value = inline(el);
        if (value === null) return null;
        return value || text(el.getAttribute('title') || el.querySelector('[title]')?.getAttribute('title') || '');
    }
    function walk(el, depth, scope) {
        if (depth>64 || rows.length>2000) return false;
        if (el.matches(ignored) || el.tagName === 'AREA' || !visible(el)) return true;
        if (el.shadowRoot) {
            // A document observer does not cross the shadow boundary. Subscribe
            // before walking simple roots. Let Chromium resolve slot distribution.
            const root = el.shadowRoot;
            if (!el.matches('div:not([role]):not([tabindex]):not([aria-label])') ||
                root.querySelector('slot') || [...root.childNodes].some(n=>n.nodeType===3 && text(n.data)))
                return false;
            feed.observe(root);
            shadows.add(root);
            for (const child of root.children) if (!walk(child,depth+1,scope)) return false;
            return true;
        }
        if (el.tagName === 'MAP' && el.name) {
            // An area has no CSS box. Its visible owner supplies the geometry and lifetime.
            const owner = [...document.images].find(img => img.useMap === '#' + el.name &&
                !img.closest('[hidden],[inert],[aria-hidden=true]') && visible(img) && img.getClientRects().length);
            if (owner) {
                dependencies.add(owner);
                for (const area of el.areas) {
                    if (!area.hasAttribute('href') || area.matches('[hidden],[inert],[aria-hidden=true]')) continue;
                    const key = id(area);
                    keys.set(key,area);
                    const row = [key,'link',text(area.ariaLabel || area.alt || area.title),state(area),scope,id(owner)];
                    rows.push(row);
                    dynamic.set(area,row);
                }
            }
        }
        if (el.tagName==='DETAILS' && !el.open) {
            const summary = el.querySelector(':scope > summary');
            return !!summary && walk(summary,depth+1,scope);
        }
        // Embedded documents are opaque to this main-document view. Preserve
        // their position without recursing across origins or losing sibling links.
        if (el.matches('iframe,frame,canvas') && !el.matches('[aria-owns]')) {
            if (el.matches('canvas') && el.querySelector('a,button,input,[tabindex],[role]')) return false;
            const role = el.matches('canvas') ? 'Canvas' : 'Iframe';
            const name = el.ariaLabel || el.title || '';
            if (el.hasAttribute('aria-labelledby') || name.length>2048) return false;
            const key = id(el);
            keys.set(key,el);
            rows.push([key,role,text(name),state(el),scope,container(el)]);
            return true;
        }
        if (el.matches(barrier) || el.localName.includes('-')) return false;
        if (el.isContentEditable && el.parentElement?.isContentEditable) return false;
        if (el.matches('svg') && !el.hasAttribute('role') && !el.hasAttribute('aria-label'))
            return !el.querySelector('a,[role],[tabindex],title');
        const pointer = pointerLabel(el);
        let role = pointer ? 'button' : roleOf(el);
        let name = '';
        if (controls.has(role) || role===complex) {
            const nested = el.childElementCount && el.querySelector(
                'button,a[href],input:not([type=hidden]),textarea,select,[contenteditable],'+barrier);
            const menuLink = role==='treeitem' && el.querySelector(':scope > a[href]');
            if (menuLink || (nested && role==='link' && el.querySelector('canvas,iframe,frame'))) {
                // Composite tree items and chart links have independent children.
                // Keep the parent state, and bind each child to its own node.
                const key = id(el);
                keys.set(key,el);
                const row = [key,role,text(el.ariaLabel || el.title || ''),state(el),scope,container(el)];
                rows.push(row); dynamic.set(el,row);
                for (const child of el.children) if (!walk(child,depth+1,key)) return false;
                return true;
            }
            if (nested) return false;
            name = pointer || (role===complex ? null : label(el,role));
            if (name===null) {role=complex;name='';}
            if (name.length>2048 || (el.href && el.href.length>4096)) return false;
            const key = id(el);
            const row = [key,role,name,state(el),scope,container(el)];
            keys.set(key,el); rows.push(row);
            if (el.matches('input,option,img,select,a[href]')) dynamic.set(el,row);
            if (el.tagName === 'SELECT') {
                for (const option of el.options) {
                    if (rows.length>=2000) return false;
                    if (option.hidden || option.closest('optgroup[hidden]')) continue;
                    const sub = [id(option),'option',text(option.label),state(option),key,id(option.parentElement)];
                    keys.set(sub[0],option); rows.push(sub);dynamic.set(option,sub);
                }
            } else if (role==='link' || role==='button') {
                for (const img of el.querySelectorAll('img')) {
                    if (img.closest('[aria-hidden=true],[hidden],[inert]') || !visible(img) ||
                        !img.getClientRects().length) continue;
                    const alt=label(img,'image');
                    if (!alt) continue;
                    const sub=[id(img),'image',alt,state(img),key,id(img.parentElement)];
                    keys.set(sub[0],img); rows.push(sub);dynamic.set(img,sub);
                }
            }
            return true;
        }
        if (el.matches(fields)) return false;
        if (role || el.hasAttribute('aria-label') || el.hasAttribute('aria-labelledby')) {
            if (el.hasAttribute('aria-label') || el.hasAttribute('aria-labelledby')) {
                name=label(el,role);
                if (name===null) return false;
            }
            scope = idRow(el,role || 'group',name,scope);
        }
        const start = rows.length;
        for (const n of el.childNodes) {
            if (n.nodeType === 1 && !walk(n,depth+1,scope)) return false;
            if (n.nodeType === 3 && text(n.data)) {
                const row=[id(n),'StaticText',text(n.data),{},scope,null];
                if (!el.closest('label')) literals.set(n,row);
                rows.push(row);
                if (rows.length>2000) return false;
            }
        }
        // A pure image slide has one image and at most one caption. Links,
        // prices in tables, headings, controls and live regions stay in scope.
        if (rows.length-start <= 2 && rows.length > start &&
            /(?:^|[ _-])(carousel|slide|slideshow)(?:[ _-]|$)/i.test(el.className) &&
            !el.closest('[aria-live],[role=alert],[role=status],table,[role=table]')) {
            const part = rows.slice(start);
            if (part.filter(r => r[1] === 'image').length === 1 &&
                part.every(r => r[1] === 'image' || r[1] === 'StaticText'))
                part.forEach(r => slides.add(r[0]));
        }
        return true;
    }
    function idRow(el,role,name,scope) {
        const key=id(el);
        rows.push([key,role,name,state(el),scope,null]);
        return key;
    }
    function clear() {
        rows=[]; slides = new Set(); guards.clear(); keys.clear(); literals.clear(); dynamic.clear(); dependencies.clear();
    }
    function scan() {
        feed.flush();
        if (document.designMode !== 'off' || document.documentElement.matches('[inert],[aria-hidden=true]'))
            return false;
        if (!dirty) {
            for (const [el,s] of guards) {
                if (!el.isConnected || (el.shadowRoot && !shadows.has(el.shadowRoot)) || style(el)!==s) {dirty=true;break;}
            }
        }
        if (dirty) {
            clear();
            if (!document.body || !walk(document.body,0,null)) {clear();return false;}
            dirty=false;
        }
        for (const [el,row] of dynamic) row[3]=state(el);
        return rows.length<=2000 && rows.reduce((n,r)=>n+r[2].length,0)<=96000;
    }
    // An action can be scoped only within a known semantic owner. Unknown
    // layouts and external labels use the ordinary page-wide comparison.
    function owner(el) {
        if (!el || !el.isConnected || el.getRootNode()!==document || el.matches('[form],[aria-describedby],[aria-controls],[aria-labelledby]'))
            return null;
        const root = el.closest('form,dialog,[role=dialog]') || el.closest(boundary);
        if (!root || el.labels && [...el.labels].some(label => !root.contains(label))) return null;
        return root;
    }
    function invalid(binding) {
        const {el, root, controls, parent, pageStyle} = binding;
        if (style(document.documentElement) !== pageStyle) return true;
        if (owner(el) !== root || el.parentElement !== parent || touched.has(root)) return true;
        for (let node=el; node; node=node.parentElement)
            if (changedAncestors.has(node) || node.shadowRoot || node.matches('[inert],[aria-hidden=true]')) return true;
        if (!el.getClientRects().length || getComputedStyle(el).visibility !== 'visible') return true;
        // Some properties (e.g. checked) can change silently without a DOM mutation.
        return controls.some(([node, props]) => !node.isConnected || JSON.stringify(state(node)) !== props);
    }
    // Keep the positions and roles of photo slides, ignoring only their content.
    function mainEvidence(data, photos) {
        const skipped = new Set(), inside = new Set(), content = [];
        let mains = 0;
        for (const encoded of data) {
            const [key, role,,, parent] = JSON.parse(encoded);
            if (role === 'main') {
                if (skipped.has(parent)) return null;
                mains++;
            }
            if (role === 'main' || inside.has(parent)) inside.add(key);
            if ((role === 'navigation' && !inside.has(key)) || skipped.has(parent)) skipped.add(key);
            else content.push(inside.has(key) && photos.has(key) ? role + ':' + parent : encoded);
        }
        return mains === 1 ? content : null;
    }
    feed.view = {
        mark, touch,
        node(key) { const el = keys.get(key); return el?.isConnected ? el : null; },
        lookup(key) {
            feed.flush();
            if (guarded?.has(key) && feed.verify(baseline, key)) return null;
            // With no structural edits, check the bound control and its ancestors only.
            if (dirty || dependencies.size || keys.get(key)?.getRootNode()!==document) return scan() ? rows.find(row => row[0] === key) : null;
            const el = keys.get(key);
            if (!el?.isConnected || document.designMode !== 'off') return null;
            if (el.labels?.[0] && !el.labels[0].getClientRects().length) return null;
            if (document.documentElement.matches('[inert],[aria-hidden=true]')) return null;
            for (const [node,s] of guards) {
                if (node.contains(el) || el.contains(node) || el.labels?.[0] === node) {
                    if (node.shadowRoot || style(node) !== s) return null;
                }
            }
            const row = rows.find(row => row[0] === key);
            if (row[1]==='button' && el.matches('img,div,span,i') && !el.hasAttribute('role') &&
                pointerLabel(el)!==row[2]) return null;
            row[3] = state(el);
            return row;
        },
        match(role, name) {
            if (!scan() || rows.some(r=>r[1]===complex)) return null;
            const matches = rows.filter(r => r[1] === role && (name === null || name === r[2]));
            if (!matches.length) return null;
            return matches.length === 1 ? matches[0][0] : false;
        },
        read(base, token) {
            if (!scan()) return null;
            const encoded = rows.map(r => JSON.stringify(r));
            const delta = base && base === baseline && encoded.length === previous.length;
            const result = delta ? {edits:[]} : {rows};
            if (delta) encoded.forEach((s,i) => { if (s !== previous[i]) result.edits.push([i,rows[i]]); });
            baseline = token; previous = encoded;
            result.revision = feed.read().revision;
            touched = new WeakSet();
            changedAncestors = new WeakSet();
            guarded = new Set();
            const bindings = new Map(), groups = new WeakMap(), pageStyle = style(document.documentElement);
            for (const [key,role,,props] of rows) {
                if (!controls.has(role)) continue;
                const el = keys.get(key), root = owner(el);
                if (!root) continue;
                if (!groups.has(root)) groups.set(root, []);
                const members = groups.get(root);
                members.push([el, JSON.stringify(props)]);
                bindings.set(key, {el, root, pageStyle, controls:members, parent:el.parentElement});
            }
            const originalSlides = slides;
            feed.track(token, key => {
                const binding = bindings.get(key);
                if (binding) {
                    guarded.add(key);
                    return invalid(binding);
                }
                if (!scan()) return 'critical';
                if (key === '@title') return false; // feed.track still checks title, URL and dialogs.
                if (key === '@main') {
                    const old = mainEvidence(previous, originalSlides);
                    const current = mainEvidence(rows.map(r => JSON.stringify(r)), slides);
                    if (old && current)
                        return old.length !== current.length || old.some((line,i) => line !== current[i]);
                }
                return rows.length !== previous.length || rows.some((row,i) => {
                    if (JSON.stringify(row) === previous[i]) return false;
                    // A framework can replace a text node with identical text. Only
                    // actionable nodes need to invalidate references on replacement.
                    if (row[1] !== 'StaticText') return true;
                    const old = JSON.parse(previous[i]);
                    return old[1] !== row[1] || old[2] !== row[2] || old[4] !== row[4];
                });
            });
            result.appearance = APPEARANCE;
            return result;
        }
    };
    return feed.view.OPERATION;
})()""".replace("DISMISS", overlay.DISMISS).replace(
    "APPEARANCE", changes.appearance_probe("getComputedStyle(document.documentElement).colorScheme")
)


@dataclass(frozen=True)
class Baseline:
    token: str
    rows: list
    context: int
    nodes: list
    partial: bool = False


def _node(row):
    key, role, name, props, parent, container = row
    return {
        "nodeId": key, "backendDOMNodeId": key, "role": {"value": role}, "name": {"value": name},
        "properties": [{"name": k, "value": {"value": v}} for k, v in props.items()],
        "parentId": parent, "childIds": [], "domContainer": container,
    }


def eligible(tab, frame):
    return frame.get("url", "").startswith(("https://", "http://")) and not getattr(tab, "grant", None)


async def _install(tab, frame, operation):
    summary = await changes.feed(tab, frame, "start")
    if not summary.get("active"):
        return None
    tab.observing = True
    expression = _INSTALL.replace("TOKEN", json.dumps(uuid4().hex)).replace("OPERATION", operation)
    return (await changes.evaluate(tab, tab.observation_context, expression)).get("value")


async def _read(tab, frame, previous, token):
    base = previous.token if previous and changes.tree_cache.enabled() else None
    operation = f"read({json.dumps(base)}, {json.dumps(token)})"
    if base and tab.observing and tab.observation_context == previous.context:
        expression = f"globalThis.__cuDomFeed?.view?.{operation}"
        with suppress(*changes.PROBE_ERRORS):
            reply = await changes.evaluate(tab, tab.observation_context, expression)
            if "value" in reply:
                return reply["value"]
    return await _install(tab, frame, operation)


async def _supplement(tab, row):
    """Resolve a single ambiguous leaf without enumerating its ancestors or siblings."""
    key, _, _, _, parent, container = row
    backend = await backend_id(tab, key)
    response = await tab.session.send(
        "Accessibility.getPartialAXTree", {"backendNodeId": backend, "fetchRelatives": False}
    )
    node = next((n for n in response["nodes"] if n.get("backendDOMNodeId") == backend), None)
    if not node or node.get("ignored"):
        return None
    role = node.get("role", {}).get("value")
    if role in (None, "none", "RootWebArea", "Iframe", "Canvas"):
        return None
    name = " ".join(node.get("name", {}).get("value", "").split())
    props = {}
    for prop in node.get("properties", ()):
        if prop["name"] in {"disabled", "required", "readonly", "pressed", "checked", "expanded",
                            "selected", "editable", "url"}:
            props[prop["name"]] = prop["value"].get("value")
    if role == "generic" and not props.get("editable"):
        return None
    return [key, role, name, props, parent, container]


async def _complete(tab, rows, revision):
    pending = [i for i, row in enumerate(rows) if row[1] == "__localAX"]
    if not pending:
        return rows
    if len(pending) > 8 or revision is None:
        return None
    resolved = rows.copy()
    for i in pending:
        resolved[i] = await _supplement(tab, rows[i])
        if not resolved[i]:
            return None
    reply = await changes.evaluate(tab, tab.observation_context, "globalThis.__cuDomFeed?.read().revision")
    return resolved if reply.get("value") == revision else None


async def snapshot(tab, frame, previous):
    if not eligible(tab, frame):
        return None
    if changes.tree_cache.forced_generation():
        return None
    try:
        token = uuid4().hex
        result = await _read(tab, frame, previous, token)
        if not result:
            return None
        appearance = changes.appearance_fields(result.get("appearance")) or {}
        if previous and not previous.partial and result.get("edits") == []:
            return previous.nodes, appearance, Baseline(token, previous.rows, previous.context, previous.nodes)
        if "edits" in result:
            rows = previous.rows.copy()
            for index, row in result["edits"]:
                rows[index] = row
        else:
            rows = result["rows"]
        resolved = await _complete(tab, rows, result.get("revision"))
        if resolved is None:
            return None
        nodes = {row[0]: _node(row) for row in resolved}
        for key, node in nodes.items():
            if node["parentId"]:
                nodes[node["parentId"]]["childIds"].append(key)
        ordered = list(nodes.values())
        return ordered, appearance, Baseline(token, rows, tab.observation_context, ordered, resolved is not rows)
    except (*changes.PROBE_ERRORS, Rejected):
        return None


async def lookup(tab, key):
    expression = f"globalThis.__cuDomFeed?.view?.lookup({json.dumps(key)})"
    with suppress(*changes.PROBE_ERRORS):
        row = (await changes.evaluate(tab, tab.observation_context, expression)).get("value")
        if row and row[1] == "__localAX":
            row = await _supplement(tab, row)
        if row:
            return _node(row)
    return None


async def backend_id(tab, key):
    if isinstance(key, int):
        return key
    expression = f"globalThis.__cuDomFeed?.view?.node({json.dumps(key)})"
    with suppress(*changes.PROBE_ERRORS):
        obj = await changes.evaluate(tab, tab.observation_context, expression, value=False)
        if obj.get("objectId"):
            handle = {"objectId": obj["objectId"]}
            try:
                return (await tab.session.send("DOM.describeNode", handle))["node"]["backendNodeId"]
            finally:
                await tab.session.send("Runtime.releaseObject", handle)
    raise Rejected("stale_ref")


async def match_role(tab, role, name):
    """Resolve simple native controls. Defer complex names or uncertain matches to Chromium."""
    if role not in ("button", "link", "checkbox", "radio") or name == "":
        return None
    if getattr(tab, "grant", None) or not getattr(tab, "observation_world", None):
        return None
    operation = f"match({json.dumps(role)}, {json.dumps(name)})"
    with suppress(*changes.PROBE_ERRORS):
        if tab.observing:
            expression = f"globalThis.__cuDomFeed?.view?.{operation}"
            key = (await changes.evaluate(tab, tab.observation_context, expression)).get("value")
        else:
            frame = await tab.frame()
            if not eligible(tab, frame):
                return None
            key = await _install(tab, frame, operation)
        if key is False:
            raise Rejected("target_not_unique")
        if isinstance(key, str):
            return await backend_id(tab, key)
    return None
