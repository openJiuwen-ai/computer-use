---
topics: ["window-observation"]
relations:
  related: ["I_20261103_cua-0365-chromium-selectedtext-no-effect"]
sources: ["cua-docs:chromium-selectedtext-provider-investigation-20261103.zh-CN.md"]
---

# Chromium AXSelectedText 无效果的机制核对（2026-11-03）

研发或验收记录。日期 2026-11-03 采用来源文件或批次日期。

本次前台准备／菜单连续性验证的 VS Code QuickOpen 完整链暴露了另一处错误假设：打开 QuickOpen 后，外部点击没有关闭输入框；随后 field.type_text(path, replace=True) 返回 Native selected-text edit dispatched，但输入框仍为空，Return 也未打开请求文件。

实机目录：[本机路径]。diagnostics.jsonl 操作 E36E1C47-497F-45FF-8A3E-F20F04FBC9AF 的目标原生节点为 bst6eu5a2w1r:t402（观察公开引用 387）。执行的是 AXSelectedText setter，无 preparation、无 foreground restoration、无全局输入。transition-0-after-external.txt 与 transition-0-filled.txt 中该目标的 control_value.value 均为 ""。窗口页签出现文件名不能充当该输入框已写入的证据。

## 机制与选择

安装版本为 VS Code 1.144.0、Electron 43.8.3。Electron 官方 DEPS 将 Chromium 固定为 150.0.7871.250：

Electron v43.8.3 DEPS

## 验证及边界

实机目录：[本机路径]。diagnostics.jsonl 操作 E36E1C47-497F-45FF-8A3E-F20F04FBC9AF 的目标原生节点为 bst6eu5a2w1r:t402（观察公开引用 387）。执行的是 AXSelectedText setter，无 preparation、无 foreground restoration、无全局输入。transition-0-after-external.txt 与 transition-0-filled.txt 中该目标的 control_value.value 均为 ""。

原件 `cua-docs:chromium-selectedtext-provider-investigation-20261103.zh-CN.md`。 内容摘要 `f3bf4e5dce6c6bb5`。

[相关 · \[macOS\] Chromium 的 AXSelectedText 声明／派发不保证产生编辑效果](../../../issues/2026/11/I_20261103_cua-0365-chromium-selectedtext-no-effect.md) · [同月目录](INDEX.md)
