# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compare cached projections against real Chromium on an isolated synthetic document."""

import asyncio
import logging
import os
from collections import Counter
from time import perf_counter

from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use_browser.backends.cdp.driver import DirectDriver

_LOG = logging.getLogger(__name__)


async def main():
    driver = DirectDriver()
    await driver.start(headless=True)
    try:
        tab = driver._bound()
        send = tab.session.send
        calls = Counter()

        async def count(command, params=None):
            if command.startswith("Accessibility."):
                calls[command] += 1
            return await send(command, params)

        tab.session.send = count

        async def edit(expression):
            result = await send("Runtime.evaluate", {"expression": expression})
            assert "exceptionDetails" not in result

        await edit("""
            document.body.innerHTML = '<input type=checkbox aria-label=Choice><button>Start</button>' +
                Array.from({length: 350}, (_, i) => '<p>Page row ' + i + '</p>').join('');
        """)
        first = await tab.snapshot()
        assert calls["Accessibility.getFullAXTree"] == 1
        calls.clear()
        await asyncio.sleep(2.1)  # A model turn can outlast the desktop cache.
        start = perf_counter()
        for _ in range(3):
            current = await tab.snapshot(after=first["snapshotId"])
            assert current["text"] == first["text"] and current["snapshotId"] != first["snapshotId"]
            first = current
        _LOG.info("3 static snapshots %s %s %s", round((perf_counter() - start) * 1000, 1), "ms", calls)
        assert not calls
        await edit("document.querySelector('input').checked = true")
        changed = await tab.snapshot()
        assert "[checked]" in changed["text"] and calls["Accessibility.getFullAXTree"] == 1
        calls.clear()
        await edit("document.querySelector('button').textContent = 'Finish'")
        changed = await tab.snapshot()
        assert "button Finish" in changed["text"]
        _LOG.info("text mutation %s", calls)
        with tree_cache.forced():
            actual = await tab.snapshot()
        assert actual["text"] == changed["text"]
        calls.clear()
        await tab.snapshot(watch="records")
        await tab.snapshot(watch="read")
        await tab.snapshot(watch="stop")
        assert not calls
    finally:
        await driver.close()


if __name__ == "__main__":
    os.environ.update(COMPUTER_USE_TREE_CACHE="1", COMPUTER_USE_TREE_INCREMENTAL="1")
    logging.basicConfig()
    _LOG.setLevel(logging.INFO)
    asyncio.run(main())
