---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-11-cross-boundary-negative-coverage.md"]
---

# CAMPAIGN-MODEL-11：候选回归遗漏负分支的跨层解码

原始问题快照 `CAMPAIGN-MODEL-11-cross-boundary-negative-coverage`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：跨层回归已补充并通过，原公开读取与一次元素输入实机复验通过，已合入2eade6ca。归属：修复／审核过程；对应 SDK 编码缺陷另记在 CHROME-OBSERVE-BOOKMARK-EDITOR-01，不重复计算项目修复项。

Chrome 焦点补充采集候选 a5445373 的原生 collector 测试覆盖了14种模式，公共端测试也通过，但未让无补充元素的真实原生输出穿过正式 Python 解码入口。freeze04 静审通过同样没有覆盖这条连接，不能支持所有负分支均可交付的结论。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-11-cross-boundary-negative-coverage.md`。

[同月目录](INDEX.md)
