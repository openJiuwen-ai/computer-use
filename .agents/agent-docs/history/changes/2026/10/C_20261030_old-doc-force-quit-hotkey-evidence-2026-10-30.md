---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/control/force-quit-hotkey-evidence-2026-10-30.zh-CN.md", "document-revision:7dc336a69acd6d8a8e0f3f8e7c399fb91897784d"]
---

# Force Quit 全局快捷键：封存证据与后续验证边界

研发或验收记录。日期 2026-10-30 采用来源文件或批次日期。

execution 15 的唯一写入是公开 pressKey，随后同调用只读桌面。原行 39136 的 begin #550 保留精确 key；原行 39237 的 execute #552 选择 key_sequence，operation 97F63B46-85D8-4632-A971-7141B7A3496D，trace 04a2392e-437b-4f31-b656-eb6e7517b7b2。

原行 39242 记录 expectedPID 18181（Preview）、ordinary window 864、focused window 859。这是桌面键盘接收者连续性证据，不是本次事件的 PID 投递目标。六个 willCall 都为 globalHID / CGEvent.post.cghidEventTap，target／recipient／presenter PID 均为 null，未走 process post-to-PID。

## 机制与选择

目前不能写一个“修复前必红”的 SDK 机制测试而不先假设原因。只断言源码表、缩短输出或让菜单代替快捷键都不能还原本问题。建议将验证分为下面两层，尚未实施：

在既有 NativeModifierEventsTests 追加精确 chord，调用生产 Input.keyEvents，断言完整六个 type／keycode／flags 及逆序 up；用真实 PairedInput 注入 passive post，覆盖完成、第一 modifier 后取消和 Escape down 后失败，断言每个持有键只释放一次、不重放。它是相邻合同回归；即使通过，也不证明 Force Quit 可用，不能把它列为故障 red。

## 验证及边界

VMRUN-KEY-01／DA-FQ-01 setup 的一次 Computer.pressKey("super+alt+Escape") 已实际提交六个全局事件，但 Force Quit 首效仍为 unknown。目前没有足够证据归因于键码、修饰键、桌面选路或观察管线，因此本轮不修改输入机制。后续 Apple 菜单操作后发现窗口，不能反向证明原快捷键完全未被处理，也不能把原调用改记为成功。

调查基线为 d85c7fc57c87d7ff227e08264285ab41d4db4c57。运行包声明源码 90d2995f92151ee0c7f5bca87ca55a64aa498e87、driver SHA-256 0b73c7e4f518268f93d8ff0e3a692f48a570252b1e8e69759fcc868a2b44e71c，worker-02、macOS 26.5.2、exclusive。

原件 `cua-programmatic-toolkit:docs/research/control/force-quit-hotkey-evidence-2026-10-30.zh-CN.md`。 版本 `7dc336a69acd6d8a8e0f3f8e7c399fb91897784d`。 内容摘要 `4574e2bcffd01b68`。

[同月目录](INDEX.md)
