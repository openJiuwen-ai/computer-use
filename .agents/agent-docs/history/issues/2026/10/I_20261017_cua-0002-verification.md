---
topics: ["input-routing"]
relations:
  verifies: ["I_20261017_cua-0002"]
sources: ["cua_issues:issues/CUA-0002/verification.md"]
---

# [macOS] 腾讯会议设置侧栏的原生点击只切换高亮，未触发页面导航 · 复验

CUA-0002 的复验。编目日期 2026-10-17 采用来源标明的日期。

2026-10-17，Asia/Shanghai。生产源码及安装构建未变化，驱动哈希 dcd01cdb90e49aa33869e5ca18455a3ec403b87250d6d767d3e836e68ad01a62。优化端未修改产品；本页验证接受限制所依赖的视觉路线，不宣称原生导航问题已修复。

1 · 原生动作后快捷键高亮、正文仍为常规设置；已独立确认 · 当前 720×640 截图上 settings.click(91,480)；快捷键表单出现，Codex 再次确认 · settings.click(90,77)；常规设置恢复

2 · 上次恢复后的常规设置，侧栏和正文一致 · 当前截图上 settings.click(90,480)；快捷键表单出现 · settings.click(90,77)；常规设置恢复

来源 `cua_issues:issues/CUA-0002/verification.md`。

[复验对象 · \[macOS\] 腾讯会议设置侧栏的原生点击只切换高亮，未触发页面导航](I_20261017_cua-0002.md) · [同月目录](INDEX.md)
