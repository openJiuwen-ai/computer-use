---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d12-015-shortcut-probe/candidate-918a03b.zh-CN.md"]
---

# [macOS] D12-015 · macOS 字面快捷键候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选源码 918a03bbed742d70df87371726367490a625789c，从 243ec04ed55022f371c6d15ca62ab0cf8148b46e 构建。macOS 签名驱动 SHA256 4cb2a44104f7641aeda12102d3b323eacbe7ccaccfd014c9075294d2c4987067，codesign --verify --strict 通过。主机已封存 1,845 个文件的 runtime 路径。源码和签名运行包分开验证。

现有解析将 + 同时用作分隔符并限定终止键。模型由此不能将菜单显示的 + 交给 SDK，? 也被公共基础标点表拒绝。候选允许 macOS 的字面 +、? 作为最终键。super++ 表示 Command 加 +，内部使用无歧义标记维持既有修饰键路由，公开入口拒绝手写内部标记。原先的物理 shift+=、shift+/、命名键和 Windows/Linux 的按键语法保持原义。无窗口的应用级命令仍限此前独立验证的 Command 加字母。

## 验证及边界

Worker01 在同一 REAPER 进程 66208 和 CGWindow 4597 复验。相同初态均为 69.383 px/s，无 Shift 的 = 和 shift+= 各自将标尺放大到 83.199 px/s。因此两者在此 REAPER 上都能缩放，但物理事件不同。Shift 组原始顺序为 type12/56、type10/24、type11/24、type12/56，flags 为 131072、131072、131072、0。两组全局派发为零。

D12-012 原运行的 Computer.press_key('?') 报本地拒绝；同一入口的显式物理 shift+/ 打开 REAPER Action List。该对照使用了调用者显式全局输入，候选的定向 App.press_key('?') 需另行验证。D03-060 的 Preview super++ 与物理 Command+Equal 可作单独对照。见D12-012 运行原始记录及Preview 归档。

原件涉及 行为与原假设、真实基线与验证范围。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d12-015-shortcut-probe/candidate-918a03b.zh-CN.md`。 内容摘要 `bfb23eedf3b0bc07`。

[同月目录](INDEX.md)
