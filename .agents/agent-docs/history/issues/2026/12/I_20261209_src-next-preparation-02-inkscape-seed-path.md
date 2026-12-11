---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-02-inkscape-seed-path.md"]
---

# NEXT-PREPARATION-02：Inkscape底图路径未解析到现有种子

原始问题快照 `NEXT-PREPARATION-02-inkscape-seed-path`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修正路径适配，GUI准备仍受独立Cua绑定超时限制。

D11-009 task解析到不存在的inputs/photo.jpg，而实际专用800×600白底橙圆种子为inputs/logo.png。加入精确fixtures/photo.jpg→现有logo.png映射，同一图像内容不变，原source task不动。resolved task/prompt/setup与manifest摘要已同步，变更见case/control/input-path-adaptation.json。


来源 `cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-02-inkscape-seed-path.md`。

[同月目录](INDEX.md)
