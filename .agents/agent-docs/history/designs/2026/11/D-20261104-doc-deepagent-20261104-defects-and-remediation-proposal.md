---
topics: ["agent-integration"]
relations:
  related: ["I_20261104_cua-0030-new-window-ax-not-delivered", "I_20261104_cua-0031-window-image-mapping-history", "I_20261104_cua-0032-fresh-popup-window-stale", "I_20261104_cua-0033-receiver-lost-after-restore", "I_20261104_cua-0034-prep-effect-blocks-continuation", "I_20261104_cua-0035-pointer-coordinate-route-parity", "I_20261104_cua-0036-cmd-key-alias", "I_20261104_cua-0037-agent-coordinate-misattribution", "I_20261104_cua-0340-held-input-ax-menu-false-refusal", "I_20261104_cua-0341-time-entry-value-unstable"]
sources: ["cua-docs:deepagent-20261104-defects-and-remediation-proposal.zh-CN.md"]
---

# DeepAgent 2026-11-04 运行缺陷与整改提案

设计或调查。日期 2026-11-04 采用来源标明的日期。

这轮并非简单的“模型不会操作”，也没有证据表明只是运行了旧版本。会议最终预订成功，但 SDK 的观察、图像绑定、窗口生命周期、准备与继续执行存在具体缺陷，逼迫模型改用截图、补读、重试和桌面点击；额外轮次再被长上下文和模型延迟放大。

此前确实修复了若干机制，并在既定场景中通过了验证。但“macOS 四项完成”的表述过宽：上一轮腾讯会议验收从已有预约表单和明确目标开始，未覆盖本轮的“从主界面新建表单→自动观察→通过公开窗口引用取得截图目标→较长模型间隔→离屏元素准备”整条路径。新发现还表明，前台归还成功不等于随后后台输入仍可用。应将此前结论限定为已记录场景通过；下面的 P0 项完成前，不能宣称这些问题已全面解决。

## 机制与选择

这不能主要归因为“Qt 等一秒才生成树”。SDK 已拿到更强事实，却没有用它完成观察。

interaction/read/views/collection.py 的 CollectionPlan.next() 在执行前即把 tree/image 放进 attempted；captured() 继续做集合并集。目录从 visual 无根升级到 AX 有根时，requested - attempted 不再包含 tree，旧的无根尝试压住新的可读能力。views/pipeline.py 现有 settle 又要求没有新窗口、原窗口内容未变，因此也不覆盖此缺口。

## 验证及边界

1 · CollectionPlan与同次目录升级：补齐已具备的AX组件 · 从主界面新建表单，第一次写后交付完整可用树；真正无AX仍可截图、坐标继续。

2 · 每Window交付图像权威，修正组合图、输出顺序和新建句柄 · 已交付图可立即经公开ref使用；不会回退旧capture；真正未交付的新图仍不冒充可见证据。

原件 `cua-docs:deepagent-20261104-defects-and-remediation-proposal.zh-CN.md`。 内容摘要 `46190b2acb2f2799`。

[相关 · 新窗口的 AX 能力已发现但未交付模型](../../../issues/2026/11/I_20261104_cua-0030-new-window-ax-not-delivered.md) · [相关 · 已交付 Window 图像取不到映射或取回旧映射](../../../issues/2026/11/I_20261104_cua-0031-window-image-mapping-history.md) · [相关 · 重发的 popup Window 51 随即被拒绝](../../../issues/2026/11/I_20261104_cua-0032-fresh-popup-window-stale.md) · [同月目录](INDEX.md)
