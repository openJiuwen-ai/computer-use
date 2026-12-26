---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/wps-modal-stack-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# WPS 填空任务与独立模态窗口阻挡（2026-10-16）

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

首次完整 Agent 任务正确保存了 46 个空白单元格的填充，但重开文件时卡在最上层系统许可面板，600 秒超时，完整任务失败。元素点击、坐标点击和 Return 都被本项目错误判为 blocked_by_modal。保留同一失败界面后，Codex Computer Use 点击该许可按钮一次即重开测试副本。

根因已用不依赖 WPS 的 AppKit 夹具复现：两个独立模态循环同时存在，各自 AXParent 都是应用，内层模态拥有当前 AXFocusedWindow。旧判断没有保留“当前焦点模态”这一事实，导致两个模态互相阻挡。修改后，原生夹具的文字输入、对象按钮与坐标按钮路线均通过；真实 WPS 的新测试副本也成功经过同类许可面板。旧面板和底层文档继续被拒绝，未添加业务应用名规则。

## 机制与选择

Apple 将 isAccessibilityModal) 定义为窗口的模态状态，将 accessibilityFocusedWindow) 定义为当前焦点窗口。runModal(for:)) 处理当前模态的事件；modalWindow 则报告当前独立模态，不包含附属 sheet。独立 AppKit 实测确认，嵌套模态循环的两个窗口都可保留 AXModal=true，不能据此认为内层也被外层阻挡。

NativeWindowBoundary 保留目标根、父链、已知子模态和未知焦点的限制。只有当前原生 AXFocusedWindow 精确匹配目标自身／已知祖先中的模态窗口时，才不把其他无所属窗口的模态作为其阻挡者。此处不推导父子关系，不自动选择窗口，也不将窗口焦点当成控件已就绪；键盘接收者、身份和发送前检查保持原样。具体算法见 SDD 12.24.17。

## 验证及边界

夹具 tests/fixtures/ModalStackProbe.swift 不覆盖 AXModal／AXParent 实现，直接运行两个 AppKit 模态循环，以应用内部的 modalWindow 和按钮回调独立评分。执行器为 tools/archive/v5/acceptance/v5-modal-stack.py。

旧代码 · .artifacts/macos-ga-20261016/modal-stack-before-2/：两个 modal、无窗口父边、内层报告焦点；内层输入被错误拒绝，未收到文字。第一次夹具草稿把模态循环放在 GCD 回调内，造成原生动作超时；已改为 AppKit run-loop 延迟调度，不计作产品根因。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/wps-modal-stack-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `62269843bfb6c375`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/wps-modal-stack-20261016.zh-CN.md)

[同月目录](INDEX.md)
