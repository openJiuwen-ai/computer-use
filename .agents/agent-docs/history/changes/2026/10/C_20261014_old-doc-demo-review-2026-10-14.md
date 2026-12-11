---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/control/windows-demo-review-2026-10-14.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# Outlook 与腾讯会议 demo 执行复核

研发或验收记录。日期 2026-10-14 采用来源标明的日期。

复核运行目录为 tools/react_demo/runs/2026-10-14T09-36-31-627Z-ue8vvxwu/。用户输入到任务回复约 10 分 26 秒，共 71 次任务模型调用、70 次工具调用。配置的 windowTokens 为 1,000,000，没有触发上下文压缩；最后一次任务请求的服务用量为 449,831 prompt tokens。

记录显示会议预定完成，确认页中有会议主题、正确的日期与时间、会议号和链接；回复邮件也已发送。但运行结束或模型清单完成不证明全部视频设置已验收。尤其回复中的“滤镜和装饰效果已关闭”没有各自独立的设置证据，不能用关闭美颜代替。

## 机制与选择

日期：2026-10-14。基线：a790773。此次修改直接在 main，没有更改模型配置、桌面模式默认值或原生 C# 驱动。

## 验证及边界

Windows 临时 WinForms 场景通过公开 SDK 完成：观察输入框 → 整段替换中文 → 读取该控件 → 用原 App 编号点击兄弟提交按钮 → 检查实际控件及独立状态文件。正文和提交值一致，恰好提交一次，旁边输入框保持原值，shared 下采样前台未改变。测试窗口结束后退出，未向真实邮箱输入或发送内容，未再预定会议。

真实 Outlook 和腾讯会议主窗口只读采集后，将同一原生事实、同一引用映射分别交给基线和修改后的展示器回放，深比较和映射比较一致。这证明已采集事实及绑定保持，不证明系统提供了完整无障碍内容。

原件 `cua-programmatic-toolkit:docs/research/control/windows-demo-review-2026-10-14.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `44b5bedee98a1070`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/control/windows-demo-review-2026-10-14.zh-CN.md)

[同月目录](INDEX.md)
