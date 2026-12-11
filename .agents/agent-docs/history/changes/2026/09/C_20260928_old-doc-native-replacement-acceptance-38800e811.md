---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/native-replacement-acceptance.zh-CN.md", "document-revision:cfc8c6aba90991281a94a0f210723bdb868b5a5f"]
---

# 原生全文替换与自适应编辑器验收

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

> 后续更新（2026-09-28）：表单编辑生命周期验收发现未聚焦 AX 写值不能保证更新应用数据模型。当前实现先准备编辑器并走正常输入，原生替换只保留为已准备控件的受限后备；下文记录当时的方案和试验，不代表当前优先顺序。

本次修复来自 Finder 重命名任务，但实现没有应用名称分支。普通原生输入框声明支持全文写入时，后端先走原生替换，避免先点击／聚焦导致临时编辑器关闭。原生写入按控件、窗口和文档身份校验，不把同一窗口随内容调整尺寸当成目标改变。坐标操作的几何校验保持不变。

## 机制与选择

此前全文替换先准备键盘响应链，聚焦失败后才尝试原生写值。这个顺序把“替换控件内容”和“让窗口接收键盘”绑在一起。对临时编辑器，准备点击本身可能结束编辑、改变选区或重建界面。

第二个问题是将坐标操作所需的窗口尺寸不变量用于原生写值。Finder 的重命名编辑器随文件名变宽，文字已经写对，后置校验却报告编辑器改变。在独立 AppKit 窗口中也复现了相同错误。

## 验证及边界

真实桌面验收和涉及桌面锁的协议测试须串行执行。每次运行创建新的 .artifacts/nonstandard-window-* 或 .artifacts/element-input-*，保存动作诊断、截图、原生实际值和桌面采样。此次汇总证据位于 .artifacts/ga-input-20260927/。包含前期失败，不能仅看最后一次退出状态。

跨应用完整任务的结论见发布验收记录。这些机制测试不单独构成 GA 证明。

原件 `cua-programmatic-toolkit:docs/native-replacement-acceptance.zh-CN.md`。 版本 `cfc8c6aba90991281a94a0f210723bdb868b5a5f`。 内容摘要 `eae4b6a73455871a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/cfc8c6aba90991281a94a0f210723bdb868b5a5f/docs/native-replacement-acceptance.zh-CN.md)

[同月目录](INDEX.md)
