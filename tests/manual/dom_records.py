# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Real Chromium smoke test on an ephemeral local document, with no network traffic."""

import asyncio

from computer_use_browser.backends.cdp.driver import DirectDriver


async def main():
    driver = DirectDriver()
    await driver.start(headless=True)
    try:
        tab = driver._bound()

        async def edit(expression):
            result = await tab.session.send("Runtime.evaluate", {"expression": expression})
            assert "exceptionDetails" not in result

        await edit(
            "document.body.innerHTML='<ul><li>alpha<textarea>secret</textarea></li><li>beta</li></ul>"
            "<table><tr><td>42</td></tr></table>'"
        )
        first = await tab.snapshot(watch="records")
        assert [row["fields"] for row in first["records"]] == [["alpha"], ["beta"], ["42"]]
        await edit("document.querySelector('li').textContent='new'")
        await asyncio.sleep(0.2)
        second = await tab.snapshot(watch="records", after=first["snapshotId"])
        assert second["patch"] and len(second["records"]) == 1
        assert second["records"][0]["fields"] == ["new"]
        await edit(
            "document.querySelector('li').remove();"
            "document.querySelector('ul').insertAdjacentHTML('beforeend','<li>third</li>')"
        )
        third = await tab.snapshot(watch="records", after=second["snapshotId"])
        assert third["removed"] == [first["order"][0]] and third["records"][0]["fields"] == ["third"]
        stale = await tab.snapshot(watch="records", after=first["snapshotId"])
        assert not stale["patch"] and len(stale["records"]) == 3
        await tab.snapshot(watch="stop")
        restarted = await tab.snapshot(watch="records", after=stale["snapshotId"])
        assert not restarted["patch"]
        await edit(
            "document.body.innerHTML='<table><tr><th>Name</th><th>Unused</th><th>Delta</th><th>Units</th></tr>"
            "<tr><td>Alpha</td><td></td><td>−0.5%<sup>[1]</sup></td><td>1,300</td></tr>"
            "<tr><td>Beta</td><td></td><td>-2%</td><td>17</td></tr>"
            "<tr><td>Gamma</td><td></td><td>–</td><td>5000</td></tr></table>'"
        )
        query = {
            "table": 0, "where": [{"field": 2, "op": "lt", "value": 0}],
            "sort": {"field": 3, "direction": "desc"}, "select": [0, 3],
            "aggregate": {"op": "sum", "field": 3}, "limit": 1,
        }
        catalogue = await tab.snapshot(watch="records", query={"limit": 0})
        repeated = await tab.snapshot(watch="records", query={"limit": 0})
        assert repeated["stats"] == catalogue["stats"] and repeated["snapshotId"] != catalogue["snapshotId"]
        assert not catalogue["records"]
        table = catalogue["stats"]["tables"][0]
        assert table["columns"] == ["Name", "Unused", "Delta", "Units"]
        assert table["sample"][1] == ""
        named = {"filter": {"Delta": {"<": 0}}, "max": "Units", "return": ["name", "Units"], "count": True}
        result = await tab.snapshot(watch="records", query=named)
        assert result["stats"]["count"] == 2 and result["records"][0]["fields"] == ["Alpha", "1,300"]
        unknown = await tab.snapshot(watch="records", query={"table": 0, "min": "Missing"})
        assert unknown["stats"]["error"] == "unknown_or_ambiguous_field" and not unknown["records"]
        top = await tab.snapshot(watch="records", query=query)
        assert not top["truncated"] and top["stats"]["count"] == 2
        assert top["stats"]["aggregate"]["result"] == 1317
        assert top["records"][0]["fields"] == ["Alpha", "1,300"]
        repeated = await tab.snapshot(watch="records", query=query, after=top["snapshotId"])
        assert repeated["patch"] and not repeated["records"] and repeated["stats"] == top["stats"]
        await edit("document.querySelector('table').rows[2].cells[3].textContent='3,000'")
        delta = await tab.snapshot(watch="records", query=query, after=repeated["snapshotId"])
        assert delta["patch"] and delta["removed"] == top["order"]
        assert delta["records"][0]["fields"] == ["Beta", "3,000"]
        assert delta["stats"]["aggregate"]["result"] == 4300
        other = await tab.snapshot(watch="records", query={"table": 0, "limit": 0}, after=delta["snapshotId"])
        assert not other["patch"] and not other["records"] and other["stats"]["columns"][1] == "Unused"
        await edit(
            "document.body.innerHTML='<article><h2>Bundle</h2><span>€</span><b>8</b><i>.75</i>"
            "<span role=status>Available</span><input value=hidden></article>'"
        )
        cards = await tab.snapshot(watch="records", query={"select": ["title", "price", "status"]})
        assert cards["records"][0]["fields"] == ["Bundle", "€8.75", "Available"]
        await edit("document.body.innerHTML='<article><h4>$12.99</h4><h4>Shirt</h4></article><article>Unknown</article>'")
        cheapest = await tab.snapshot(watch="records", query={"min": "price", "return": ["title", "price"]})
        assert cheapest["stats"]["count"] == 1 and cheapest["records"][0]["fields"] == ["Shirt", "$12.99"]
        await edit("document.body.innerHTML='<table><tr><th>Value</th><th>VALUE</th></tr></table>'")
        ambiguous = await tab.snapshot(watch="records", query={"max": "value"})
        assert ambiguous["stats"]["error"] == "unknown_or_ambiguous_field"
    finally:
        await driver.close()


if __name__ == "__main__":
    asyncio.run(main())
