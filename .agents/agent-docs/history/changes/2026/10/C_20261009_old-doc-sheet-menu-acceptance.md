---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/sheet-menu-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 附着弹窗的菜单响应链验收（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

菜单动作需要区分主文档、当前 key window 和实际菜单响应者。标准 AppKit sheet 出现时，主窗口仍可以是所属文档，焦点窗口和焦点控件则在 sheet。三者必须是同一个 AX 对象的旧条件会误拒绝合法操作。

## 机制与选择

用独立 AppKit 夹具创建 Alpha、Beta 两个文档，在 Alpha 打开普通 beginSheet 弹窗。不覆盖无障碍属性，不使用业务应用名称。菜单命令使用 AppKit 的 nil-target responder chain，实际回调记录接收窗口、主窗口和 key window。

旧版本 3680f07 的纯产品后端在点击菜单命令前返回 application menu target window is unavailable；回调次数为零。原因有两层：

## 验证及边界

这项修复没有复测个人账号相关的 Game Center 引导页，不能声称该弹窗或跨进程未知归属已解决。此前棋局验收失败仍保留。大规模／不规范窗口目录超出本次有界关系查询时也仍可能拒绝。

私有轨迹在 .artifacts/ga-menu-20260927/；原始拒绝在 .artifacts/sheet-menu-1790522385641/，中间无效果实验在 .artifacts/sheet-menu-1790522637631/，最终回归在 .artifacts/sheet-menu-1790522942836/。不发布个人界面截图、完整应用目录或模型配置密钥。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/sheet-menu-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `1cb26a5f61f2322c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/sheet-menu-acceptance.zh-CN.md)

[同月目录](INDEX.md)
