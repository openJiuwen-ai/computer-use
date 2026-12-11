---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/wps-radio-action-20261016.zh-CN.md", "document-revision:f45d3cfb673d1b9dfa3e94d22fc9a253b842bd16"]
---

# WPS 单选项：原生动作与鼠标点击对照（2026-10-16）

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

范围：macOS 26.6.1／Apple Silicon；本项目 126d0a89，WPS 12.1.29181；WPS 自带 QtCoreKso 的 Info.plist 声明版本 5.12.12。对应 CONTROL-022。本项定位提供方行为差异，没有修改通用点击策略。

从 OSWorld 填空任务的原始文件创建独立 GA-WPS-Radio.xlsx，通过名称框选中 B1:E30，再打开“定位”。每组使用新打开的对话框，初始“数据”为 on、“空值”为 off；没有在效果不明时自动重放。应用在前台，shared，保留全部其他标签。

## 验证及边界

保留原生动作优先及现有 dispatched／effect unconfirmed 语义。不能因为这个提供方的实现，就把所有单选项改为鼠标、按应用名称跳过 AX、按本地化动作描述猜测内部回调，或在原生动作后自动再点一次。已有显式窗口坐标路线可在观察后使用；本次的可用性证据限于当前前台窗口，不证明严格后台同样有效。

后续验收同时检查状态值和可见业务后果，例如依赖选项的 enabled 状态、结果选区或独立回调；单选项 Value=on 不应升级为任务完成。此前完整 Agent 填空的最终文件评分仍成立，但它声称通过“定位空值”完成验证的理由被本项实验否定。

原件涉及 复现与独立效果、系统与开源依据、处置与边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/wps-radio-action-20261016.zh-CN.md`。 版本 `f45d3cfb673d1b9dfa3e94d22fc9a253b842bd16`。 内容摘要 `d71615419de87f88`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f45d3cfb673d1b9dfa3e94d22fc9a253b842bd16/docs/archive/acceptance/2026-10/control/wps-radio-action-20261016.zh-CN.md)

[同月目录](INDEX.md)
