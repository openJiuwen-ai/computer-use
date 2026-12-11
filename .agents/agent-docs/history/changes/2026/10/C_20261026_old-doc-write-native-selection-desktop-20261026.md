---
topics: ["input-routing", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-write-native-selection-desktop-20261026.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 原生选区输入与桌面准入验收（2026-10-26）

研发或验收记录。日期 2026-10-26 采用来源文件或批次日期。

本轮仅优化写入及必要输入准备。观察用于定位目标和核对实际效果，不展开新的读取功能工作。当前 HEAD 505c4a16 加未提交工作树；直接启动 editable SDK／独立驱动进程，不更新插件、不重启 Codex。桌面为 exclusive，foreground assistance 关闭。未发送消息、提交会议或改变用户已有会议。

根因归属 Windows 原生 object/insert Strategy 与字符派发。原同步字符分支每个 scalar 采样必要对象和接收者，560 scalar／640 UTF-16 的正式 Element 输入在默认30秒内只接收492／562，不能将该前缀记成全文通过。保留逐 scalar 机制及其保护；新策略在原 Inspect→object pipeline 中只为精确原 Element、已就绪且精确聚焦的单行 Unicode 原生 Edit 提供一次 EM_REPLACESEL(TRUE) 选区编辑，不新建公开 API 或 RPC。

## 机制与选择

已确认的 CUA-0028 根因是 Native.Interactive 将真实输入桌面与前台非零合并，FG0被提前解释为需要解锁。微软允许在失去激活时 GetForegroundWindow 返回NULL；OpenInputDesktop 在断连会话也可能返回未来活动桌面，因此不能简单去掉foreground判据而无补充会话证据。

新实现仅在旧桌面名称检查通过且FG0时采新事实：同HDESK对象、本进程Session、WTSActive、InfoEx level1/相同SessionId/Active/UNLOCK。未知、锁定、断连拒绝。桌面键盘额外采样真实foreground并在FG0时拒绝；具体输入的接收者、身份、模态和权限检查保持。没有新的激活、输入、桌面切换或提权。

## 验证及边界

原件位于仓库 .artifacts/windows-write-ga-20261026/：selection-current-long-Element-r1/r2/r3、selection-current-semantic-r2、selection-current-tencent-*、tencent-click-foreground-comparison-r1、null-foreground-desktop-candidate-r2、null-foreground-permanent-tests-r1及null-foreground-current-integration-…

仍需完成FG0的fresh读取/截图边界及对应三方比较、被遮挡窗口的前台准备、更广真实应用的输入性能、Qt/Web兼容性及更完整的Outlook操作链。已记录的FG0原子Close、一次Computer键盘负例、Element全文／选区与隔离App三轮正例只支持各自范围，不能替代整个Windows输入GA审计。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-write-native-selection-desktop-20261026.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `63d4764175d74e1c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/control/windows-write-native-selection-desktop-20261026.zh-CN.md)

[同月目录](INDEX.md)
