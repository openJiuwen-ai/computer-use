---
topics: ["agent-integration", "build-runtime"]
relations:
  related: ["I_20261104_cua-0024-startup-observation-stale-instructions", "I_20261104_cua-0336-libreoffice-element-doubleclick", "I_20261104_cua-0337-foreground-restore-receipt", "I_20261104_cua-0338-display-selector-mismatch", "I_20261104_cua-0339-libreoffice-agent-api-misuse"]
sources: ["cua-docs:deepagent-20261104-1427-libreoffice-review.zh-CN.md"]
---

# DeepAgent 最新运行复盘：LibreOffice 启动与打开 sort

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

最新运行是 20261104T062739Z-8d2311f2，不是上午的腾讯会议记录。用户先要求“打开libreoffice”，随后要求“打开sort”。14:29:43 给出最终答复，14:29:54 reset，正常结束。

最终不能打开文档的直接原因是 LibreOffice 报告 [本机路径] does not exist.，随后文件系统检查也确认该目录不存在。这不能掩盖在此之前发生的 SDK 操作失败：一个已观察、已绑定的 sort 元素双击没有派发；SDK 为它改变了前台，却未归还。 Agent 最后用方向键加回车绕过了双击问题。

## 机制与选择

本轮也提供了有效证据：Right 后的自动观察可以直接用于下一步；Return 后的新错误窗口、完整文本、元素和截图一次返回；关闭弹窗后父窗口树可用；失败双击内部已有一次有界重采样。不能把这些已有效的能力全部推倒。

查清并修复实际缩略图双击的阻塞机制。 保留意图、身份和最新几何，避免 AX 命中不足被无条件扩成所有鼠标路线不可用；以原任务链和相邻真实控件验证，不以“API 未报错”验收。

原件 `cua-docs:deepagent-20261104-1427-libreoffice-review.zh-CN.md`。 内容摘要 `8054e4be37e5ab40`。

[相关 · 启动与观察回执仍包含过时操作说明](../../../issues/2026/11/I_20261104_cua-0024-startup-observation-stale-instructions.md) · [相关 · \[macOS\] LibreOffice 的 sort 文件已识别但元素双击未发出](../../../issues/2026/11/I_20261104_cua-0336-libreoffice-element-doubleclick.md) · [相关 · \[macOS\] LibreOffice 前台恢复失败且回执不完整](../../../issues/2026/11/I_20261104_cua-0337-foreground-restore-receipt.md) · [同月目录](INDEX.md)
