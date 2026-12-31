# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run with Chrome and the cdp and browser extras. No external site or user profile."""

import asyncio
import logging
from collections import Counter

from async_browser import serve

from computer_use_browser import BrowserAdapter
from computer_use_browser.backends.cdp.driver import DirectDriver

_LOG = logging.getLogger(__name__)


async def check(driver, url):
    await driver.start(headless=True)
    calls = Counter()
    deltas = []

    async def act(kind, **options):
        result = await driver.perform({"kind": kind, **options}, 5000)
        assert result["status"] == "ok", result
        return result.get("value")

    async def edit(expression):
        reply = await send("Runtime.evaluate", {"expression": expression})
        assert "exceptionDetails" not in reply, reply

    async def count(command, params=None):
        if command.startswith("Accessibility."):
            calls[command] += 1
        result = await send(command, params) if params is not None else await send(command)
        if command == "Runtime.evaluate":
            value = result.get("result", {}).get("value")
            if isinstance(value, dict) and "edits" in value:
                deltas.append(len(value["edits"]))
        return result

    try:
        await act("navigate", url=url)
        tab = driver._bound()
        send = tab.session.send
        tab.session.send = count
        await edit("""document.body.insertAdjacentHTML('beforeend',
            '<input type=checkbox aria-label=Accept><input type=password value=secret>' +
            '<textarea>secret</textarea><span hidden>secret</span>')""")
        await act("locate", target={"by": "role", "role": "button", "name": "Confirm"})
        first = await act("snapshot")
        assert "[e1] button Confirm" in first["text"] and "secret" not in first["text"]
        second = await act("snapshot", afterSnapshotId=first["snapshotId"])
        assert first["text"] == second["text"] and deltas == [0]
        snapshot = second["snapshotId"]
        await edit("document.body.dataset.noise='1'; document.querySelector('td').textContent='Pending'")
        assert not await driver.wait_scene(snapshot, False, final=True)
        await edit("document.querySelector('td').firstChild.data='Changed'")
        # An edit before subscription and one still debouncing at dispatch are both visible.
        assert await asyncio.wait_for(driver.wait_scene(snapshot, False), 2) == "pending"
        await edit("document.querySelector('td').firstChild.data='Pending'")
        assert not await driver.wait_scene(snapshot, False, final=True)
        await edit("document.querySelector('td').firstChild.data='Changed'")
        assert await driver.wait_scene(snapshot, False, final=True)
        current = await act("snapshot")
        assert "Changed" in current["text"] and deltas[-1] == 1
        assert (await act("snapshot", domWatch="read"))["domChanges"]["text"] >= 1
        await edit("document.querySelector('input').checked=true")
        current = await act("snapshot")
        assert "[checked]" in current["text"] and deltas[-1] == 1
        current = await act("snapshot", focusRefs=["e2"], afterSnapshotId=current["snapshotId"])
        assert current["scope"] == "controls" and "[checked]" in current["text"]
        await act("locate", target={"by": "role", "role": "button", "name": "Confirm"})
        current = await act("snapshot")
        target = {"by": "ref", "ref": "e1", "snapshotId": current["snapshotId"]}
        await edit("const b = document.querySelector('button'); b.replaceWith(b.cloneNode(true))")
        assert await asyncio.wait_for(driver.wait_scene(current["snapshotId"], False), 2) == "pending"
        assert await driver.wait_scene(current["snapshotId"], False, final=True, ref="e1")
        stale = await driver.perform({"kind": "click", "target": target}, 5000)
        assert stale["reason"] == "stale_ref" and stale["dispatch"] == "notDispatched", stale
        fresh = await act("snapshot")
        assert "Changed" in fresh["text"]
        await act("click", target={**target, "snapshotId": fresh["snapshotId"]})
        assert "Done" in (await act("snapshot"))["text"]
        await edit("""document.body.insertAdjacentHTML('beforeend',
            '<label for=choice>Original</label><input id=choice type=checkbox>')""")
        assert "checkbox Original" in (await act("snapshot"))["text"]
        await edit("document.querySelector('label').firstChild.data = 'Updated'")
        assert "checkbox Updated" in (await act("snapshot"))["text"]
        assert not calls, calls
        view = await act("snapshot")
        await edit("document.querySelector('td').textContent='Waiting'")
        assert await asyncio.wait_for(driver.wait_scene(view["snapshotId"], False), 2) == "pending"
        await edit("document.body.insertAdjacentHTML('beforeend','<dialog open>Stop</dialog>')")
        assert await asyncio.wait_for(driver.wait_scene(view["snapshotId"], False), 2) is True
        await edit("document.querySelector('dialog').remove()")
        view = await act("snapshot")
        await edit("document.querySelector('button').disabled=true")
        assert await asyncio.wait_for(driver.wait_scene(view["snapshotId"], False), 2) == "pending"
        assert await driver.wait_scene(view["snapshotId"], False, final=True, ref="e1")
        await edit("document.querySelector('button').disabled=false")
        await edit("""document.body.insertAdjacentHTML('beforeend',
            '<a href="#next"><img alt="Next"></a><span id="name">Save</span>' +
            '<button aria-labelledby="name"><b>ignored</b></button>' +
            '<label>Theme<select><option>Light</option><option>Dark</option></select></label>' +
            '<button><span>Pay <b>now</b></span></button><div role="switch" aria-checked="true">Power</div>')""")
        rich = await act("snapshot")
        for label in ("link Next", "image Next", "button Save", "combobox Theme",
                      "button Pay now", "switch Power [checked]"):
            assert label in rich["text"], rich
        await edit("document.querySelector('#name').firstChild.data='Submit';"
                   "document.querySelector('select').selectedIndex=1")
        changed = await act("snapshot")
        assert "button Submit" in changed["text"] and "option Dark [selected]" in changed["text"]
        await edit("""document.body.insertAdjacentHTML('beforeend',
             '<img usemap="#chart" width="20" height="20"><map name="chart"><area href="#bar" title="Bar"></map>' +
             '<a tabindex="0" style="cursor:pointer"><span style="display:inline-block">1</span><b>More</b></a>')""")
        links = await act("snapshot")
        assert "link Bar" in links["text"] and "link 1 More" in links["text"], links
        assert not calls, calls
        await edit("""document.body.insertAdjacentHTML('afterbegin',
            '<article><span id=price>10</span><button id=order>Buy</button></article>' +
            '<article><button id=other>Other</button></article>')""")
        scoped = await act("snapshot")
        assert "[e1] button Buy" in scoped["text"]
        sid = scoped["snapshotId"]
        await edit("document.querySelector('#other').disabled=true")
        assert await driver.wait_scene(sid, False, final=True)
        assert not await driver.wait_scene(sid, False, final=True, ref="e1")
        assert await driver.wait_scene(sid, False, final=True, ref="e2")
        await edit("document.documentElement.style.setProperty('--scroll', '12px')")
        assert not await driver.wait_scene(sid, False, final=True, ref="e1")
        await edit("document.documentElement.style.visibility='hidden'")
        assert await driver.wait_scene(sid, False, final=True, ref="e1")
        await edit("document.documentElement.style.visibility=''")
        await edit("document.querySelector('#price').textContent='20'")
        late = await driver.perform({"kind":"click","target":{"by":"ref","ref":"e1","snapshotId":sid}}, 5000)
        assert late["dispatch"] == "notDispatched" and late["reason"] == "stale_ref", late
        assert await driver.wait_scene(sid, False, final=True, ref="e1")
        sid = (await act("snapshot"))["snapshotId"]
        await edit("document.body.insertAdjacentHTML('beforeend','<dialog open>Stop</dialog>')")
        assert await driver.wait_scene(sid, False, final=True, ref="e1")
        await edit("document.querySelector('dialog').remove()")
        assert not calls, calls
        await edit("""document.body.insertAdjacentHTML('afterbegin',
            '<form><input aria-label="Search"><input type=checkbox aria-label="Exact"></form>')""")
        form = await act("snapshot")
        assert "[e1] textbox Search" in form["text"]
        sid = form["snapshotId"]
        await edit("document.querySelector('#price').textContent='30'")
        assert not await driver.wait_scene(sid, False, final=True, ref="e1")
        await edit("document.querySelector('form input[type=checkbox]').checked=true")
        assert await driver.wait_scene(sid, False, final=True, ref="e1")
        sid = (await act("snapshot"))["snapshotId"]
        await edit("document.querySelector('#price').textContent='40'")
        assert not await driver.wait_scene(sid, False, final=True, ref="e1")
        await act("type", target={"by":"ref", "ref":"e1", "snapshotId":sid}, text="test")
        await edit("if(document.querySelector('form input').value !== 'test') throw Error('wrong input')")
        assert not calls, calls
        await edit("""document.body.insertAdjacentHTML('beforeend',
            '<main>Answer<nav>Inside</nav></main><nav id=menu>Outside</nav>')""")
        sid = (await act("snapshot"))["snapshotId"]
        await edit("document.querySelector('#menu').textContent='Updated'")
        assert await driver.wait_scene(sid, False, final=True)
        assert not await driver.wait_scene(sid, False, final=True, ref="@main")
        await edit("document.querySelector('main nav').textContent='Changed'")
        assert await driver.wait_scene(sid, False, final=True, ref="@main")
        sid = (await act("snapshot"))["snapshotId"]
        await edit("document.querySelector('main').firstChild.data='New answer'")
        assert await driver.wait_scene(sid, False, final=True, ref="@main")
        assert not await driver.wait_scene(sid, False, final=True, ref="@title")
        await edit("document.title='Different document title'")
        assert await driver.wait_scene(sid, False, final=True, ref="@title")
        await edit("""document.querySelector('main').insertAdjacentHTML('beforeend',
            '<div class=carousel><span>Office</span><img alt=Photo></div>')""")
        sid = (await act("snapshot"))["snapshotId"]
        await edit("document.querySelector('.carousel span').textContent='Garden'")
        assert await driver.wait_scene(sid, False, final=True)
        assert not await driver.wait_scene(sid, False, final=True, ref="@main")
        await edit("document.querySelector('.carousel').insertAdjacentHTML('beforeend','<button>Buy</button>')")
        assert await driver.wait_scene(sid, False, final=True, ref="@main")
        await edit("document.querySelector('main').remove(); document.querySelector('#menu').remove()")
        await edit("document.body.insertAdjacentHTML('beforeend','<button aria-labelledby=x>Help</button>')")
        partial = await act("snapshot")
        assert "button Help" in partial["text"] and "combobox Theme" in partial["text"], partial
        assert calls == {"Accessibility.getPartialAXTree": 1}, calls
        await edit("document.body.insertAdjacentHTML('beforeend','<canvas></canvas>')")
        await act("snapshot")
        assert calls["Accessibility.getFullAXTree"] == 1, calls
        _LOG.info("%s native HTML: 0 AX, changed rows %s fallback %s", type(driver).__name__, deltas, calls)
    finally:
        await driver.close()


async def main():
    async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
        for driver in (DirectDriver(), BrowserAdapter()):
            await check(driver, url)


if __name__ == "__main__":
    logging.basicConfig()
    _LOG.setLevel(logging.INFO)
    asyncio.run(main())
