"""Only advertise literal text selection on the supporting native driver."""

import sys

CONTROL = (
    '在本次观察的聚焦文本框中定位文字，优先用 select "原文"。切换焦点后先观察。'
    "参数是逐字照抄的 JSON 字符串。原文重复时可包含相邻文字和换行使匹配唯一。"
    "select 只选中，可在同批下一行 type 替换整个选区，空白也要准确。"
)


def supported(port):
    return getattr(port, "scope", "desktop") == "desktop" and sys.platform == "darwin"
