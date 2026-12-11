---
topics: ["input-routing", "foreground", "preview"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#37"]
---

# Preview 瞬时窗口结束后的激活与输入事实

200 项回放的历史复盘。按来源文件或批次日期登记。

实际发生激活、目标瞬态窗口结束，未派发键盘或鼠标。

D03-055 第 5 次调用使用上一轮交付的 Preview 菜单窗口坐标。点击预检仍能确认原菜单窗口。SDK 激活 Preview 后，发送前发现原菜单窗口已经关闭，记录 notDispatched 和零输入，随后归还原前台。相关观察成功返回，原 MCP 回执省略了已有的窗口关闭结论。现有的 Effect: possible 同时涵盖前台准备，对调用方而言容易与点击输入本身是否发出混淆。候选 2f0fe9c 保留综合影响，仅在相同窗口确实关闭、全部尝试明确未派发且原生影响覆盖完整时，额外明确写出这两项事实

通过真实 AppKit 面板验证候选分别交付准备与派发事实，原场景仍留档。

来源 `cua_issues:historical/replay-200-mechanisms.md#37`。

[同月目录](INDEX.md)
