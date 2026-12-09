---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261018_cua-0005"]
sources: ["cua_issues:issues/CUA-0005/diagnosis.md"]
---

# [macOS] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不一致 · 定位

CUA-0005 的定位。编目日期 2026-10-19 采用来源登记日期。

同一普通 Chromium TextField，插入回执dispatched。第一次项目read和独立Codex AX值空；随后一次不携带正文的click后读到先前ASCII。替换回执dispatched，读回旧词全选，未即时看到Unicode。

Codex 清理 click→Cmd+A→BackSpace 后，AX首次显示之前的Unicode，而截图显示placeholder。后续观察仍有差异。这些观测不足以区分先前正文延后消费与渲染／AX同步。

回执未伪称verified，未发Return、未打开视频／评论／提交，作用范围仅自有查询。未证实清理终态一致。

来源 `cua_issues:issues/CUA-0005/diagnosis.md`。

[原记录 · \[macOS\] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不…](I_20261018_cua-0005.md) · [同月目录](INDEX.md)
