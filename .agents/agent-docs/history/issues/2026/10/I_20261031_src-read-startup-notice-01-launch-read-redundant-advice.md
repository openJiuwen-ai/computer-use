---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/READ-STARTUP-NOTICE-01-launch-read-redundant-advice.md"]
---

# READ-STARTUP-NOTICE-01：已经观察到内容的首次读取仍要求再次读取

原始问题快照 `READ-STARTUP-NOTICE-01-launch-read-redundant-advice`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修复，公开读取与相邻回归验证通过。集成 668017fd。分类：项目结果展示／提示。

ExactPathLaunch02 已通过原路径一次App.read启动新实例，并返回真实Target20/GuardGUARD图树与窗口1550。输出仍附带“Launch: The selected application started; window and content readiness require an explicit read.” 当前调用本身已经完成读取，这个建议与实际结果不一致，可能引导模型重复观察；本次执行未照此追加读取。


## 定位或复核

两处成功window读取结果复用窄PURE展示helper，只有实际交付图树且launch verified/dispatched时改写展示notice；原native launch回执、Mapping、无窗口/菜单/读取失败与unknown分支保持。当前效果描述只说本次已包含观察，不声称应用可完成后续任务。

作者2条原测试红→69项绿；独立peer在专属树复验公开cold3+startup20及SDK架构，全部通过。Root核5文件及日志hash、peer报告，并确认合入树与被验证candidate整棵Git tree一致。未为纯文字投影另开GUI或原生构建；修复VM当前仍为011826运行包，新notice随下一组合包部署，不能说旧VM输出已改变。


来源 `cua_issues:historical/source-records/cua-dataset/READ-STARTUP-NOTICE-01-launch-read-redundant-advice.md`。

[同月目录](INDEX.md)
