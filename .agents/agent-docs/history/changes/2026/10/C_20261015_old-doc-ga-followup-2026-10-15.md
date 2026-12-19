---
topics: ["foreground", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/control/windows-ga-followup-2026-10-15.zh-CN.md", "document-revision:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] Windows 面试场景：测试、分段日期与前台复核

研发或验收记录。日期 2026-10-15 采用来源标明的日期。

2026-10-15，直接修改 main 工作区，基线 a790773。这是上一轮独占桌面验收的后续记录；历史失败保留，不将后来的成功覆盖成首次通过。当前不能据此宣称 Windows 已达到 GA。

最终全量回归为 1,610 项：1,534 项实际执行通过，76 项按平台或环境前提跳过，0 失败、0 错误，耗时 424.33 秒。原始清单在本地 .artifacts/ga-20261015/ga-final-complete-regression.json 和同名 .log，包含最后的新 App 目录选择、摘要思考预算／中文估算容差，以及此前全部窗口、OCR、真实 MCP 与原生回归。第 11、12 轮和最终回归前后，63 个记录文件散列一致。

## 机制与选择

真实预约中日期旋转控件声明 Value 可写，但值替换调用可以返回而不改变日期；一次跨多个分段的全选输入也不能等同普通文本框替换。Qt 的 Windows Value provider 会调用无障碍 setText(Value, ...) 后返回成功；返回值本身没有承诺业务控件已应用该字符串。Qt 6.8.0 Value provider

目前仅在 exclusive、Spinner、请求为日期／时间字面量且存在可选择文本合同的情况下，提前选择键盘编辑路线。普通文本框和整数／小数旋转控件继续优先使用原生值替换。早期扩大到所有可选择文本控件的路线曾损坏真实中文会议主题，已经撤销；该失败不能算通过。

## 验证及边界

第 9、10 轮固定同一生产代码与业务任务；第 11 轮起加入下述新 App 包装对象目录与摘要预算修复，分别记录版本，不跨版本宣称连续稳定。每轮从收件箱开始，再最小化 Outlook；将入会摄像头／麦克风开启、背景设为“不使用”、启用美颜，避免已经正确的设置掩盖失败。测试中不邀请、不发送、不入会。每轮另行关闭草稿编辑器，再从草稿列表打开并回读正文；独立核对会议详情和重新打开的设置，最后只清理该轮独立主题／会议号与草稿。

第 9 轮 2026-10-15T12-32-32-ga-9-r0l826wr：40 次工具调用，约 6 分 26 秒，0 次未捕获工具错误，1 次已捕获的关闭窗口读取（第 25 步）；无上下文压缩、人工或监督接管。日期／外层时间替换、时长、新预约和新窗口选择均一次完成。确认冲突后弹窗关闭，模型捕获旧弹窗读取错误并转读主窗口，没有重发确认。

原件 `cua-programmatic-toolkit:docs/research/control/windows-ga-followup-2026-10-15.zh-CN.md`。 版本 `9133f9270670e86e7d4e5df0f69547b68e7c81c8`。 内容摘要 `22101573bbef6d1b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9133f9270670e86e7d4e5df0f69547b68e7c81c8/docs/research/control/windows-ga-followup-2026-10-15.zh-CN.md)

[同月目录](INDEX.md)
