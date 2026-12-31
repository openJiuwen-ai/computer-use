# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded DOM evidence for dismiss controls omitted by the accessibility tree."""

import json
from uuid import uuid4

from . import changes
from .protocols import Rejected

# A pointer alone can be inherited from a card or link. Require dismissal
# semantics and, for inferred icon names, a small control at a panel corner.
DISMISS = r"""function dismiss(el, panel) {
    if (!el.matches('img,div,span,i,button,[role=button]') ||
        el.closest('a[href],label,[inert],[aria-disabled=true],:disabled,[contenteditable]') ||
        el.parentElement?.closest('button,[role=button]') ||
        !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
    const native = el.matches('button,[role=button]');
    if (!native && (el.childElementCount || getComputedStyle(el).cursor !== 'pointer')) return false;
    const box = el.getBoundingClientRect();
    if (!box.width || !box.height || box.width>160 || box.height>80) return false;
    const label = (el.ariaLabel || el.alt || el.title || el.innerText || '').trim();
    if (label && !/^(关闭(弹窗|窗口)?|close( dialog)?|dismiss|×|✕|✖|x)$/i.test(label)) return false;
    if (label && native) return true;
    if (!label) {
        const file = (el.currentSrc || el.src || '').split(/[?#]/)[0].split('/').pop();
        if (!/(^|[_.\s-])(close|dismiss)([_.\s-]|$)/i.test(file+' '+el.className+' '+el.id)) return false;
    }
    const r = panel.getBoundingClientRect();
    return Math.max(box.width,box.height)<=64 && Math.abs(box.top-r.top)<=64 &&
        Math.min(Math.abs(box.right-r.right),Math.abs(box.left-r.left))<=64;
}
function panelOf(el) {
    for (let p=el; p && p!==document.body; p=p.parentElement)
        if (p.matches('dialog,[role=dialog],[aria-modal=true]') ||
            getComputedStyle(p).position==='fixed') return p;
}
"""

_FIND = r"""((x,y,token) => {
    DISMISS
    const hit = document.elementFromPoint(x,y);
    const panel = panelOf(hit);
    if (!panel) return null;
    // A backdrop and its centered dialog may be siblings.
    const center = panelOf(document.elementFromPoint(innerWidth/2,innerHeight/2));
    const roots = [panel];
    if (center && center!==panel && panel.parentElement===center.parentElement &&
        panel.offsetWidth>=innerWidth*.8 && panel.offsetHeight>=innerHeight*.8) roots.push(center);
    let selected, owner;
    for (const root of roots) {
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
        for (let n=0; n<160; ++n) {
            const el=walker.nextNode();
            if (!el) break;
            if (!dismiss(el,root)) continue;
            const r=el.getBoundingClientRect();
            if (!el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))) continue;
            if (selected && selected!==el) return null;
            selected=el; owner=root;
        }
    }
    if (!selected) return null;
    // Keep at most one binding without retaining a removed dialog or its iframe.
    const icon=new WeakRef(selected), parent=new WeakRef(selected.parentElement), root=new WeakRef(owner);
    const src=selected.currentSrc || selected.src;
    globalThis.__cuDismiss = key => {
        const el=icon.deref();
        return key===token && el?.isConnected && el.parentElement===parent.deref() &&
            !!root.deref() && panelOf(el)===root.deref() && src===(el.currentSrc || el.src) && dismiss(el,root.deref());
    };
    return selected;
})(...ARGS)""".replace("DISMISS", DISMISS)


async def find(tab, frame, point):
    context = await changes.observation_context(tab, frame)
    token = uuid4().hex
    args = json.dumps([*point, token])
    obj = await changes.evaluate(tab, context, _FIND.replace("ARGS", args), value=False)
    if not obj.get("objectId"):
        return None
    handle = {"objectId": obj["objectId"]}
    try:
        node = (await tab.session.send("DOM.describeNode", handle))["node"]
        return node["backendNodeId"], (context, token)
    finally:
        await tab.session.send("Runtime.releaseObject", handle)


async def valid(tab, binding):
    context, token = binding
    try:
        result = await changes.evaluate(tab, context, f"globalThis.__cuDismiss?.({json.dumps(token)})")
        return result.get("value") is True
    except (*changes.PROBE_ERRORS, Rejected):
        return False
