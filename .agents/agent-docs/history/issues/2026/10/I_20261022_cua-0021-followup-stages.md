---
topics: ["input-routing"]
relations:
  follows: ["I_20261022_cua-0021"]
sources: ["cua_issues:issues/CUA-0021/issue.md#L54"]
---

# [macOS] VS Code新独立窗口仍报告旧工作区输入，App快捷键和元素输入准备失败 · 调查与处置补记

原卡 `CUA-0021` 中的调查与处置，按各段落注明的日期依据编入 2026-10-22。

## 版本与执行边界

原段落标明的日期。

macOS 26.6.1（25G76）、arm64。本轮只测试记录，发现者为协调者（root），B 子 Agent 只读复核并建卡。正式已安装项目 MCP，Python worker78750／driver78751，shared、foreground assist=1、demo foreground=0；进程于本地20:38:13启动，hello协议5、SDK/backend自报0.0.1，Python3.14.7。实际模块为本仓库src/_init_.py。Codex对照组件plist为26.1015.1001540；这是安装元数据，不证明进程映射字节，完整采样见本轮application-versions.json。

原件 `cua_issues:issues/CUA-0021/issue.md#L54`。

[原记录 · \[macOS\] VS Code新独立窗口仍报告旧工作区输入，App快捷键和元素输入准备失败](I_20261022_cua-0021.md) · [同月目录](INDEX.md)
