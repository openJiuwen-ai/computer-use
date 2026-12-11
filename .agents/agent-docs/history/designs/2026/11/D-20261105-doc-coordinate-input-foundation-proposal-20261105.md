---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:coordinate-input-foundation-proposal-20261105.zh-CN.md"]
---

# 截图坐标输入基础能力补齐提案

设计或调查。日期 2026-11-05 采用来源标明的日期。

延续已达成一致的 GA 目标：调用方模型理解图片、选择目标和意图，SDK 将明确意图忠实落实。截图与坐标输入必须是一条完整、可靠的基础路线；无障碍能力用于提高定位、语义操作和低干扰执行效率，不能反过来阻断本来可以由人手完成的鼠标键盘操作。

前一份 远端接收端根因分析 的局部修复方向仍然成立，但不足以单独实现这个目标。新增一次 system-wide AX hit 能修复已证实的系统文件面板场景，却不能把“终于找到了精确 AX 元素”变成坐标操作的新前置条件。

## 机制与选择

复用现有 NativePointerUnit、候选／准备 Pass 与 NativePointerRecipient，补齐一次操作内的事实传递，而非另建一条公共执行主干。

准备后的事实至少能分别表达：

## 验证及边界

分别验证两种使用方式，不能相互替代：

原始全局链：无 read 直接按 Escape、输入、全局点击；再验证显式图片坐标转换→全局点击→全局输入。接收者由系统当前状态决定。不得先截图或绑定某 App 来让测试具备产品不应要求的资格。

原件 `cua-docs:coordinate-input-foundation-proposal-20261105.zh-CN.md`。 内容摘要 `03bbf494920b4c2b`。

[同月目录](INDEX.md)
