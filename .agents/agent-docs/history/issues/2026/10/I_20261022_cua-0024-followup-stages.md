---
topics: ["window-observation", "preview"]
relations:
  follows: ["I_20261022_cua-0024"]
sources: ["cua_issues:issues/CUA-0024/issue.md#L73"]
---

# [macOS] Preview父面板子树交付的路径字段被模态阻挡，显式模态Window字段可用 · 调查与处置补记

原卡 `CUA-0024` 中的调查与处置，按各段落注明的日期依据编入 2026-10-22。

## 版本与执行边界

原段落标明的日期。

macOS 26.6.1（25G76）、arm64。本轮只测试记录，发现者为协调者（root），B 子 Agent 只读复核并建卡。正式已安装项目 MCP，Python worker78750／driver78751，shared、foreground assist=1、demo foreground=0；进程于本地20:38:13启动，hello协议5、SDK/backend自报0.0.1，Python3.14.7。实际模块为本仓库src/_init_.py。Codex对照组件plist为26.1015.1001540；这是安装元数据，不证明进程映射字节，完整采样见本轮application-versions.json。

原件 `cua_issues:issues/CUA-0024/issue.md#L73`。

[原记录 · \[macOS\] Preview父面板子树交付的路径字段被模态阻挡，显式模态Window字段可用](I_20261022_cua-0024.md) · [同月目录](INDEX.md)
