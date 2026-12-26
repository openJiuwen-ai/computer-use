---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-PICKER-01-evidence-write-reorders-rows.md"]
---

# MODEL-PICKER-01：写证据文件改变已截图文件列表，旧坐标未命中素材

原始问题快照 `MODEL-PICKER-01-evidence-write-reorders-rows`。日期 2026-11-03 采用来源标明的日期。

## 来源所载现象

状态：已确认本轮模型初态维护／坐标选择错误；未认定 SDK 缺陷。priority：null，由 Root 维护。仅 AUDIT-PROCESS-L12 本轮 owned QA 后续导入受影响，不改原任务评分。

2026-11-03，worker01／PrusaSlicer2.9.6／Root3debd126／drivera6a3fcaa。快捷键004、工具栏图标007均已各一次打开独立 Open。008 交付图中 owned qa-l12-cuboid.obj 在右列 y195；009 模型先把 normal-import-pre.json 写入同一正显示目录，再仍按旧图双击 (762,195)。动作已派发但未导入；010主窗仍空。011新图显示灰色 JSON 已占 y195，OBJ 下移到 y217。文件列表变化与点位错位是可观察事实；未取得应用内部点击 callback，具体消费不作额外推断。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-PICKER-01-evidence-write-reorders-rows.md`。

[同月目录](INDEX.md)
