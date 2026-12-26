---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-01.md"]
---

# DIVERSE-WRITE-01：Numbers 单次元素点击空单元格进入编辑

原始问题快照 `DIVERSE-WRITE-01`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已验证解决（当前macOS普通单元格点击语义，A同表及B跨表实机场景）；显式AXPress保留。Codex元素寻址也表现为进入编辑，坐标寻址只选择，其内部路线未知。

Apple accessibilityPerformPress)说明Press模拟点击、适用于按钮式元素，返回值只表示触发；Pick)另表达选择。官方通用语义不能直接证明本Numbers AXCell的Press等价普通单次鼠标选中；当前catalog没有Pick，不应虚构候选。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-WRITE-01.md`。

[同月目录](INDEX.md)
