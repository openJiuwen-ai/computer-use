---
topics: ["window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#28"]
---

# 深层 Chromium Console 的虚假 AXSelectedText 路线

200 项回放的历史复盘。按来源文件或批次日期登记。

AXSelectedText 已派发却无可见内容，普通定向 Unicode 如实拒绝。

Worker02 真实重放使用源码 1353d91b86257c9edbc67c163325edce12c9b0a7 和驱动 98b39ca7a0ca187accbfa7ffc7e4f5fb51acc52dfa5d75ba0b9727939be1e87a。RStudio 2026.10.1+239、R 4.6.1。启动前 Worker02 无其他 RStudio 实例。私有项目 PID 24070／CG 1940 在首次操作前已经位于前台，独立截图显示空 Console 和环境。

第一次尝试在模型服务连接阶段报 APIConnectionError。SDK/驱动身份与预检 reset 已通过，但模型没有发出桌面工具调用，空脚本、两项产物缺席及受保护窗口均独立核验。保留该次执行和归还，计入基础设施事件。第二次使用新项目和私有配置，按原提示重新执行，源码 277319811595847e680300891ffad1b4bef08b5e，驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516

2773198 真实 A/B 排除虚假路线，限域 paste 成功并恢复剪贴板。原题模型超范围独立计责。

来源 `cua_issues:historical/replay-200-mechanisms.md#28`。

[同月目录](INDEX.md)
