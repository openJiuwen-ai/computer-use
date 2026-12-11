---
topics: ["project-evolution"]
relations:
  related: ["I_20261121_cua-0263-write-first-tree-layout-baseline"]
sources: ["cua_issues:issues/CUA-0174/issue.md"]
---

# [macOS] 持续逻辑隐藏 Chromium 首次纯树缺实际已打开字段

原问题号 `CUA-0174`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

DOM 真正挂接并聚焦输入框，普通首树与未变化页面相同

可信原命令键及真实焦点早已完成，公开首树仍是旧画板

DOM 已聚焦命令字段，首棵纯树还交付旧画板结构。


## 原记录的归因与证据

原生 AX 搜索、文本标记及根焦点仍应答旧缓存；Chromium 尚未向进程外发布该字段。持图或按键不能独立区分真实变化

注册了首读提示仍不代表渲染器已通过原 AX 提供者发布新子树；客户端投影仍需现场区分


## 证据范围

原版持续隐藏无信号时同次普通读取的原始 AX 输入与实际交付待取证


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0174/issue.md`。

[相关 · \[macOS\] 写后首树补读丢失采集后的布局事件](I_20261121_cua-0263-write-first-tree-layout-baseline.md) · [同月目录](INDEX.md)
