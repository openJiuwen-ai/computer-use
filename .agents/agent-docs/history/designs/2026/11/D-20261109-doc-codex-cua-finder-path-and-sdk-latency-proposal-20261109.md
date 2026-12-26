---
topics: ["performance"]
sources: ["cua-docs:codex-cua-finder-path-and-sdk-latency-proposal-20261109.zh-CN.md"]
---

# Codex CUA 的 Finder 执行路径与 SDK 时延优化方案

设计或调查。日期 2026-11-09 采用来源标明的日期。

2026-11-09，macOS 26.6.1（25G76）。本轮基线是 computer-use@cfeba57。当前 CUA 服务为 26.1102.1001824（build 1001824），Mach-O UUID 6B24ECFC-AD72-3AAF-93F3-7CE459EE0D4D，SHA256 469500545c940ecb20541d71a979461ea6bd22e92b513a87fa57eab90cd1061a。JS 包为 @oai/cua-repl@0.1.3、@oai/cua@0.2.6、@oai/sky@0.7.17。以前针对 26.1022 的点击及焦点逆向可作历史参照。

cua_repl 在持久的 Node REPL 中执行。macOS 的 App 绑定把 getAXState、getScreenshot、getAXStateAndScreenshot 都映射到 @oai/sky.get_app_state，把 pressKey 映射到 press_key。两者先经应用策略查询和宿主的审批状态，然后分别发出 ComputerUseIPCAppGetSkyshotRequest 和 ComputerUseIPCAppPerformActionRequest。后者携带应用和 pressKey 参数。

## 机制与选择

保留部分结果及写后范围 · Finder 新建、行内命名、跨目录复制和重命名，检查同一动作后的必要结果是否第一次就可见。复核超时还要交付已取得的树，分开报告派发与当前范围。腾讯会议草稿链和关闭确认覆盖真实弹层及附属窗口，检查弹窗出现、完整覆盖下未见弹窗、覆盖不足三种结果

## 验证及边界

基线 develop@cfeba57。候选使用同一工作区的实现。自动写后默认请求文字，分别保留派发回执和已采集观察。对于已知可选控件，先用当前 AX 证据确认选中项。文件名称字段的父单元格明确承载选区时，用该确切单元格的现场证据。Return 后已确认的新附属编辑器优先读其焦点、文本和选区。相关目录不完整时保留覆盖缺口，已知的新表面仍可采集。末次目录复核在同会话内报原生超时时，保留已有捕获的身份和时间。每次显式读独立采集，MCP 保留各结果的顺序。写后入口 · 局部采集

macOS 普通键盘路线从本地焦点和窗口归属取得资格。同一请求复用已解析窗口，准备阶段减少重复范围和接收者检查。完整窗口边界和深层 AX 模态保留在需要的路线中。鼠标复用同一次采样内的视口，滚动或准备后重新核对命中。归一化阶段共享单次捕获内的重复标量事实、字段路径和展示注释。Finder 两份旧录制响应的 11 组配对中，归一化中位分别从 460.2 降到 400.3 ms 和从 92.8 降到 69.4 ms，事实、展示与字段来源摘要一致。原生输入回归 · 归一化配对数据

原件 `cua-docs:codex-cua-finder-path-and-sdk-latency-proposal-20261109.zh-CN.md`。 内容摘要 `8892de112729731a`。

[同月目录](INDEX.md)
