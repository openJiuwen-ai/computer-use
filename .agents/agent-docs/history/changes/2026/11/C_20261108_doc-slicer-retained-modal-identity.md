---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-053/attempt-001/evidence/slicer-retained-modal-identity.zh-CN.md"]
---

# D16-053 Slicer 截图点击的旧模态阻断

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Slicer 5.6.2，Worker02，SDK 6a3bebe9d6198983e616dbf42e24595c82065f36，签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。原生归档 SHA-256 dea69b9df4efb66a502db0949c1a09170f0dbe3b6c16b69834b8f6e95179c816。下表 # 表示原生窗口 ref。 原生归档 · 模型与作用域见证

e9 · req228 行 13617 正向报告 #4 Add data into the scene，2vjj5qkksleus:scope3、AX t243、普通 dialog、modal=true、parentState=none；req231 行 13640–13647 对齐 PID 29649/CG 2413，onScreen=true · 旧普通模态的身份

## 验证及边界

截图目标在 begin 进入 captures.inputScope 和 NativeDirectory.inputWindowScope。新采样中既不在当前父链、也未能证明属于另一文档的 unresolved 提示会阻挡派发。普通模态 #4 的 CG 生命周期持续，提示从之前的正向观测保留。已存在的隐藏分离例外只允许 sheet。AppKit A2 配对已经证明活动隐藏与结束 modal loop 两态可有相同 CG、可见性、父 ID 0、旧 AX 代理失效、AXWindows 缺席、主窗焦点；原生回归也要求普通模态保持拒绝。

用独立 Slicer 会话重放打开 AddData、同一元素 OK、主窗可见安全点击及非模态 picker 点击。开启 COMPUTER_USE_DIAGNOSE_POINTER_TIMING=1，同一请求采 modalHintNativeEvidence、retainedModalAXRead、modalMembership，补完整全窗口/原始 on-screen 清单、精确 ID 的 native parent 和进程代际。当前驱动只为 sheet 补采 raw visibility/parent，普通模态日志的 nil 保持未知。保留正在阻挡和同一对象重新出现的对照。

原件涉及 判别和安全边界。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-053/attempt-001/evidence/slicer-retained-modal-identity.zh-CN.md`。 内容摘要 `6ac254db56db7c52`。

[同月目录](INDEX.md)
