---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/cua0008-click-cold-focus-investigation-20261023.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# CUA-0008：豆包后台坐标点击的冷焦点状态取证

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

A 的 P124 不是坐标准备：正式日志 execution63 先解析公开元素1045，再选择 macos.axAction.AXPress / object_action / foreground=false 展开侧栏，没有鼠标准备。随后只读观察 P125/C111/P126；约22秒后 P127 对 (309,28) 单次坐标点击选择 macos.windowDirected.v1 / surface_pointer / foreground=false，返回 dispatched，P128/C112 仍展开。Codex C113 重新观察后对截图像素 (618,56) 的独立一次点击收起成功。这不是项目内部的换路重放。

本轮固定候选驱动 SHA-256 5db20de65496404d36499054ac47f7cc289270097461854c778d7d4f59d4bfd7，冻结文件 inode 36514761。测试进程通过既有 transport.driver 注入这个完整候选包，未改插件、全局配置或正式驱动。它是此前 CUA-0024 构建的冻结候选，来源应以 b-cua0024/candidate-build.json 的215个原生源文件清单为准，不能仅标作之后的完整 HEAD 构建。

## 机制与选择

源码差分 1b900880..505c4a16 已确认合同变化。CUA-0018修复后的 NativePointerReadiness.ready 只让后台scroll消费backgroundPrepared；标准文档的前台按钮还核对当时准确焦点窗口。505c重设计将它改成 foreground ／／ (!exclusive && backgroundPrepared)，删除后台button/drag的准备不可用分支；当前 NativeClickPreparationPipeline 调用 NativeFocusPipeline 后再次用这个布尔值准许请求。

旧合同的能力收窄有已发表实效依据；另一方面，2026-10-22边界验收也明确保留shared下拒绝firstMouse的失败。此轮不是新发现某个未知应用名称黑名单，而是要求把该已知机制纳入实际可靠性决策。早期SyntheticFocusProbe成功曾包含AXActivationPoint额外准备点击，不能移作当前无额外点击实现的通过证据。

## 验证及边界

A 的 v4 有效批以 worker85059／driver85487 完成三次独立失活→原 Element AXPress 展开→鲜图→唯一坐标收起；三次项目与 Codex 只读后验都确认收起，tap 各 down1／up1，没有 primer。另一全新冷文本夹具也确认 down 前原窗口已是真实 key，内容 down1、目标选区更新、双方全文与另一编辑器选区未变。

v4 WPS 业务链没有执行：测试准备产生多个独立 Open／警告模态，关联与当前顺序不足，SDK 在 execute 前拒绝；不定为已证误拒绝或 v4 激活失败。自有文件完全未变，v3保护链不移作v4通过。A 自有进程均退出，协调者另用正常取消清理本轮对话框，完整桌面目录确认仅剩 WPS Home。当前 main 原生整树构建通过且226份源文件构建期间无漂移；冻结实机版本与当前编译集成结果分别记录。完整判定见协调报告。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/cua0008-click-cold-focus-investigation-20261023.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `1ed1797cf78b5212`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/release/cua0008-click-cold-focus-investigation-20261023.zh-CN.md)

[同月目录](INDEX.md)
