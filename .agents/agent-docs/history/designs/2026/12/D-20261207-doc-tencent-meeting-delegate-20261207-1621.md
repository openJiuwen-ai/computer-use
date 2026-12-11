---
topics: ["agent-integration"]
sources: ["cua-docs:decisions/tencent-meeting-delegate-20261207-1621.zh-CN.md"]
---

# 腾讯会议预约的 Decisions 执行记录（2026-12-07 16:21）

设计或调查。日期 2026-12-07 采用来源文件或批次日期。

时间均为上海时间。用户要求预约 12 月 14 日至 18 日五个工作日的「cua研讨」，每天 09:00–10:00，开启入会静音和自动云录制。16:21 这一轮调用四次 app.delegate()，只验证了标题写入。最后一次仍停在开始日期，DSH 在 16:23:10 记录用户取消，SDK 于 16:23:15 记录执行重置。16:24 开始的独立会话使用普通 SDK 完成了预约，成功弹窗列出了所需的重复周期。主 Agent 会话 · 委托终止记录 · 普通 SDK 预约成功回执

16:21:11 · 8.59 秒 · 5 · 4.13 秒 · 标题写入得到回读确认。SDK 对「不重复」派发了 AXPress，刷新后未看到重复选项。模型再次选中同一控件，Harness 复读后返回 handoff/effect_unconfirmed。

## 机制与选择

SDK 在生成普通 Agent 所见的写后窗口提示时，同时发布这些提示所指向的窗口对象。独立窗口使用自己的编号，附着菜单或面板使用宿主窗口的编号。Decisions 直接从 observation.scope.window_notice 和 window_read_targets 读取两者。模型请求为提示保留单独字段，正文截断或分页时仍能得到提示。固定窗口委托可以继续查看 SDK 报告的窗口。后续读取使用普通 Agent 的 app.read(window=...)，并按 SDK 窗口身份检查目标是否仍存在。没有指定目标的键盘输入仍遵循原委托窗口。SDK 发布窗口反馈 · 公开观察字段 · Harness 的后续读取

## 验证及边界

SDK 在生成普通 Agent 所见的写后窗口提示时，同时发布这些提示所指向的窗口对象。独立窗口使用自己的编号，附着菜单或面板使用宿主窗口的编号。Decisions 直接从 observation.scope.window_notice 和 window_read_targets 读取两者。模型请求为提示保留单独字段，正文截断或分页时仍能得到提示。固定窗口委托可以继续查看 SDK 报告的窗口。后续读取使用普通 Agent 的 app.read(window=...)，并按 SDK 窗口身份检查目标是否仍存在。没有指定目标的键盘输入仍遵循原委托窗口。

使用 decisions 工作树（基线 8da5059e）和继承父进程权限的 macOS 驱动 d29fdc2a26ee，在腾讯会议空白预定草稿中重走原轨迹。脚本只向 delegate 传入表单窗口 3。受控复测中，点击表单内的日历图标后，SDK 返回 3,139 个字符，模型只收到 1,600 个字符的界面正文，同时收到了窗口 4 的完整提示和 w4 候选。按原轨迹选择 read_full 即得到日历中「14」的 OCR 目标，再选 image 仍读取窗口 4。构建与请求记录 · 模型实际收到的窗口编号 · 全文与截图的读取结果

原件 `cua-docs:decisions/tencent-meeting-delegate-20261207-1621.zh-CN.md`。 内容摘要 `ac2e6e1ce0a87dcc`。

[同月目录](INDEX.md)
