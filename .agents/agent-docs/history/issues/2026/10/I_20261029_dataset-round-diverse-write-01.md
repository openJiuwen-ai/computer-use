---
topics: ["input-routing"]
relations:
  related: ["I_20261028_src-diverse-write-01"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-37", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-15", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-2"]
---

# [macOS] 批次复盘 · Numbers 单次元素点击空单元格进入编辑

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决（当前macOS普通单元格点击语义，A同表及B跨表实机场景）；显式AXPress保留。Codex元素寻址也表现为进入编辑，坐标寻址只选择，其内部路线未知。

状态依据 · 普通 click 不隐式 AXPress，既有 pointer 路线 A/B 各一次 element.click 唯一选中E1且无editor；显式 Press 和原失败保留。

余项 · 不覆盖 AXTable/原 Cell 输入/双击 continuation；Codex 元素同症状，坐标成功不能推其内部路线。

## 归因审核

类别 · 项目确定问题

现象 · 默认AXCell click采用AXPress进入空editor而非鼠标选择

证据结论 · 明确AXPress与pointer语义差别；普通click排除Press后同表/跨表实测选择且无editor

当时状态 · 已验证解决，显式AXPress保留

仍待验证 · Codex元素同样进入editor，不能宣称同寻址胜于Codex

## 正式轮修复复核

改动 · Python click语义选择排除AXCell隐式Press，走原合法pointer；显式performAction不变

验证等级 · 实机原操作已验证

实测范围 · A同表/B跨表各一次element.click正确唯一选中，无editor；global pointer各1

未验范围 · 不关闭AXTable级click、原Cell直接输入或双击continuation问题

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-37`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-15`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-2`。

[相关 · DIVERSE-WRITE-01：Numbers 单次元素点击空单元格进入编辑](I_20261028_src-diverse-write-01.md) · [同月目录](INDEX.md)
