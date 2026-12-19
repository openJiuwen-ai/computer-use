---
topics: ["window-observation"]
relations:
  follows: ["I_20261126_cua-0133-legacy-read-016"]
sources: ["cua_issues:shared/issues/CUA-0133/rsi-opentwitter-name-scope-2026-12-09.md"]
---

# 已展示的 Notes 新建按钮名称查询无法确认唯一性 · 后续记录

CUA-0133 的后续记录。编目日期 2026-12-09 采用来源文件或批次日期。

第 5 和第 8 次公开观察都把 Explore 报为窗口中的第 58 号按钮。用客体实际加载的同版 Rust 解码器复算，两次均绑定原生对象 t66。第 9 次模型要求按名点击 Explore。SDK 用约 7.05 秒发出 393 次节点查询和两次关系查询。首个查询已取得 t66 的 AXTitle=Explore，但在尝试取得 t5787 时耗尽 4,096 个不同节点的预算。公开回执给出 observation_incomplete，这次没有派发点击。原始 397 个请求的对齐与源码

第 13 步交付的桌面图中 Home 仍选中，Explore 可见。第 14 步在该图中的对应位置点击，第 15 步交付的画面已选中 Explore，并显示 Trends for you。这里能验证已公开对象和位置可用，也能验证查询为何停止。预算以外是否还有同名对象、按第 58 号定向点击会有什么效果，原题未测。现有 R2 的视觉查找和 R4 的静态文本展示均未改变这条名称查询路径。实收前后图与业务终态

此例随 CUA-0133 原卡 保留待验证。重开机制修复时需在稳定状态独立核对整个名称查询范围，复现唯一目标仍被预算拦截。同时在遍历边界以外放入另一个同名目标，验证相同查询能维持歧义判断。可分别验证失败回执是否交付了已经观察到的候选，以及原编号的定向操作是否到达对应按钮。

来源 `cua_issues:shared/issues/CUA-0133/rsi-opentwitter-name-scope-2026-12-09.md`。

[原记录 · 已展示的 Notes 新建按钮名称查询无法确认唯一性](../11/I_20261126_cua-0133-legacy-read-016.md) · [同月目录](INDEX.md)
