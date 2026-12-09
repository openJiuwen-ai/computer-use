---
topics: ["window-observation"]
relations:
  related: ["I_20261106_cua-0093-popup-last-window-ghost-card", "I_20261106_cua-0373-popup-activation-closes-target-before-input", "I_20261106_cua-0374-popup-press-returns-before-completion", "I_20261106_cua-0375-popup-same-script-closed-scope"]
sources: ["cua-docs:multi-window-popup-ga-implementation-20261106.zh-CN.md"]
---

# 多窗口与弹出菜单 GA 提案实施记录

设计或调查。日期 2026-11-06 采用来源标明的日期。

2026-11-06 按用户“逆向它的实际执行流程”的要求，使用 reverse-engineer-anything 技能，将当前 CUA 服务二进制静态分支与自有普通 AppKit 程序的原生入口追踪对应。完整反汇编、准确地址、条件和边界见静态与运行时报告，原始运行时记录见 trace.json。没有附加或修改腾讯会议，也没有修改、重签名或附加调试 Codex 服务进程。

服务版本 26.1102.1001824 / 1001824，SHA-256 469500545c940ecb20541d71a979461ea6bd22e92b513a87fa57eab90cd1061a。只读 sample 的 PID 3347 已加载映像 UUID 与磁盘 UUID 均为 6B24ECFC-AD72-3AAF-93F3-7CE459EE0D4D，避免把另一版本的文件解释套到当前运行服务。系统为 macOS 26.6.1 (25G76)。

## 机制与选择

2026-11-06。用户通过 Goal“实现提案”授权实施统一提案。本轮 macOS 专题的机制实现与真实操作链验收已完成，最终回执别名审计及实际 MCP 输出回归已收口。本结论不等于整个 SDK 已达到 GA，Windows／Linux 的新增原生能力仍是后续实现与独立验收。

起点 7a898f4a2b129283bb8e72ff7d66aeb193428bb8。工作树 [本机路径]，分支 codex/multi-window-popup-ga；原工作树保持不变。

## 验证及边界

final-acceptance 的 Tencent／TextEdit 链 · 613e0c09e3763e2036dd665ee9d19425bc583ad462d4d2e5beb64f9aa03e93cb · 3ff3c36928e88375f4eca6cdfb2fbd5d2cd818cc9068a6d093bd4a5a7e6c38fc

physical-completion-final-live 的最终标准菜单链 · b3dfd37a190ff2a3846d6f16e4740cb052b5de881005c741adad4d6c7e0ad87e · 93c41809c2b56dc0408114ebf68bbde0ceba16f8e6560cf4d4eb0f2ace71118c

原件 `cua-docs:multi-window-popup-ga-implementation-20261106.zh-CN.md`。 内容摘要 `dceab9f93b9e3915`。

[相关 · 关闭最后一个窗口时旧采集失败导致幽灵窗口卡](../../../issues/2026/11/I_20261106_cua-0093-popup-last-window-ghost-card.md) · [相关 · \[macOS\] 后台 AppKit 菜单被 SDK 激活准备提前关闭](../../../issues/2026/11/I_20261106_cua-0373-popup-activation-closes-target-before-input.md) · [相关 · \[macOS\] AXPress 和 AX 菜单消失早于 AppKit 真正完成选择](../../../issues/2026/11/I_20261106_cua-0374-popup-press-returns-before-completion.md) · [同月目录](INDEX.md)
