---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/native-activation-acceptance.zh-CN.md", "document-revision:eba879ae71513214c0c90e061f8bffe5e6236702"]
---

# 原生动作自行激活应用后的恢复

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

2026-09-27，邮件草稿任务的内容与删除均通过，但桌面采样显示结束时前台从 Codex 变成邮件。原生“新建邮件”回调自行激活了应用；后端只在自己请求前台辅助时标记恢复责任，漏掉了这种应用侧激活。

在已经允许前台辅助的 shared 请求中，动作可能产生效果后，将其原始目标交给同一请求的清理范围。清理阶段使用动作已有的观察等待期限（通常约 1 秒）观察原生激活：仅当前台确实变成该有效目标进程、能确认其窗口且原前台仍可恢复时，沿既有恢复流程返回原前台。原前台已是目标应用时保留动作造成的正常窗口变化；发现无关第三方前台变化时不抢回。没有发送输入的拒绝、严格 shared 与 exclusive 行为不变。

## 验证及边界

独立 AppKit 夹具的按钮通过普通 NSWorkspace.openApplication 激活自己的应用并打开子窗口。这揭露了仅在 AX 调用返回瞬间检查前台仍然不够：激活可稍后到达。

不等待激活的版本：原生回调执行一次，但请求结束后前台变成夹具，恢复断言失败。证据 .artifacts/inactive-menu-1790493852546/。

原件涉及 验收证据、延迟激活复测、已准备前台的动作也可能延迟激活。

原件 `cua-programmatic-toolkit:docs/native-activation-acceptance.zh-CN.md`。 版本 `eba879ae71513214c0c90e061f8bffe5e6236702`。 内容摘要 `4022497c73856e8c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/eba879ae71513214c0c90e061f8bffe5e6236702/docs/native-activation-acceptance.zh-CN.md)

[同月目录](INDEX.md)
