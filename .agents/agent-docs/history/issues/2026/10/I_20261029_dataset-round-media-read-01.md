---
topics: ["window-observation"]
relations:
  related: ["I_20261209_src-media-read-01-shotcut-root-continuation"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-89", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-7"]
---

# [macOS] 批次复盘 · MEDIA-READ-01: Shotcut root children continuation stalls

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决（子节点缺失导致的续读停滞）；原不可用子节点本身保持未知。

状态依据 · 8c23 root首次6/176且offset6无进展仍发cursor；e901/374b保留unavailablePositions=[6]，检查128原生位置后从128取余48，共175引用，恢复169后续对象且不伪造gap。

余项 · 只关闭缺失节点导致的续读停滞；原不可用对象身份/失效原因未解决。

## 正式轮修复复核

改动 · 原生related children采集区分inspected slots和registered targets；协议保留unavailable位置，禁止无进展cursor

验证等级 · 实机原操作已验证

实测范围 · 8c23卡6/176；e901检查128得127并声明gap6，下一批48结束，共175引用，恢复169后续引用

未验范围 · 原失效child本身仍unknown，不宣称恢复该对象

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-89`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-7`。

[相关 · MEDIA-READ-01: Shotcut root children continuation stal…](../12/I_20261209_src-media-read-01-shotcut-root-continuation.md) · [同月目录](INDEX.md)
