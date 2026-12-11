---
topics: ["window-observation", "verification", "documentation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/macos-document-context-20261023.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# [macOS] macOS 精确窗口与 AXPress 文档上下文验收（2026-10-23）

研发或验收记录。日期 2026-10-23 采用来源文件或批次日期。

本轮先检查前台精确窗口准备，再处理普通 AXPress 的文档上下文。最小 AppKit 双文档场景复现：在文档 B 为 key window 时，对文档 A 的 nil-target 按钮执行 AXPress，旧实现实际调用 B 的响应者。修正后只调用 A。前台坐标点击在派发前选中 A，A 收到请求的一对 mouse-down/up，B 不变；没有附加内容鼠标手势。

TextEdit 进一步揭示了准备能力边界：后台设置 AXMain 可以使 AXFocusedWindow 回读指向 A，也可以让粗体按钮显示选中，但文字仍未加粗。因此不能把窗口属性回执或焦点回读单独当作文档命令接收链已就绪。最终实现对已知需要跨文档准备的后台 AXPress 先返回 preparation unavailable。严格 shared 模式明确拒绝，两个文档均不改变；只有宿主已授权前台辅助、原请求动作尚未发送时，现有 Gate 才选择同一候选的前台准备。该路线实测只将 A 的文字变为 Helvetica-Bold，B 保持 Helvetica。

## 机制与选择

对照 cua-driver 固定版本 cd134c2431ee9c88118080b5a40a0b120eaaecd1 的 make_exact_window_key：设置 front process、发送 raw type 1/2 记录、AXRaise 并等待。raw 记录使用鼠标事件类型，不能仅凭 helper 名称视为无输入的窗口准备。本项目此前已删除该机制并有禁止重引入的架构检查，见已有点击边界验收。本轮不将其恢复到生产代码。

本轮临时 raw 探针的调用状态为 0，但夹具未观察到对应 type 1/2，也未建立 key window。这次实验不构成 raw make-key 有效或额外点击发生的证据，保留为未确认实验。生产路线采用现有应用激活与精确窗口选择／raise，再对标准文档补充可写 AX 窗口选择和最终回读；真正的请求鼠标事件仍由原指针派发单元执行。

## 验证及边界

工作树基于 d001ca62068c1fe591561221188da47ec7d6f922，包含本轮开始前已有修改；不是干净 HEAD 构建。独立测试进程直接加载 editable SDK [本机路径]，显式指定冻结驱动，无需更新插件或重启 Codex。

基线驱动 SHA-256：33cd48649d2917ec83c332bea485ed92181af4b4c36d35a0b017da23fda3cb58。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/macos-document-context-20261023.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `4d6a411de168e02b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/control/macos-document-context-20261023.zh-CN.md)

[同月目录](INDEX.md)
