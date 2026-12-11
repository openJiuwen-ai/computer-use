---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0102/issue.md"]
---

# [macOS] 截图最终提交接受原拥有进程已退出的残留像素

原问题号 `CUA-0102`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

进程退出后共享停止回调尚未到，旧代码仍可交付。


## 原记录的归因与证据

把仍有系统流当同一进程仍存活。


## 证据范围

更晚原窗关闭竞争需关联第 76 阶段。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0102/issue.md`。

[同月目录](INDEX.md)
