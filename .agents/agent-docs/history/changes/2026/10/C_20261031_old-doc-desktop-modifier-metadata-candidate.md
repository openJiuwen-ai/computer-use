---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/desktop-modifier-metadata-candidate.zh-CN.md", "document-revision:2db358336b7736faa47bef79785b67d1b902b5c1"]
---

# Computer 全局按键的 constructor metadata 候选（2026-10-31）

研发或验收记录。日期 2026-10-31 采用Git 提交日期。

这是针对事件构造差异的假设检验候选，尚未证明能修复 VMRUN-KEY-01 的 Force Quit 首次效果。原失败、后续菜单成功和当前候选分别保留；不据此关闭问题。

99b5ae94 的一次 Computer.pressKey('super+alt+Escape') 确实发送六个 global HID 事件并完整清理。0/3/10/25/50 秒冻结目录均未出现 Force Quit 命名项，只有最后一张截图被实际查看且未见框；前四张没有视觉阴性结论。原日志未记录实际 sourceStateID。

## 验证及边界

NativeDesktopModifierRecipeTests 经真实 DesktopUnit、生产 dispatch composer、Input factory、PairedInput 和实际 recorder；仅替换事实及 OS 叶端。覆盖无/单/多 modifier、顺序变化、Return、分配失败、取消、接收者变化及持有键释放，逐案比较诊断 off/on 的查询、事件、回执和清理，并核对默认 producer 的旧 flags。旧行为在普通 Escape 上先失败：constructor 的 0x20000000 被清零；候选通过。

Root 需另行审核和批准单次 B 实测：原 Preview/owned PDF 初态，一次原 Computer chord，五时点 PNG 字节先保存导出，实际查看图像并独立核对效果，仅关闭新出现且已确认身份的框。未改善则不强行合入；候选不获得 GUI、部署或合入授权。

原件涉及 已有证据与范围、所属阶段与候选合同、回归与验收限制。

原件 `cua-programmatic-toolkit:docs/research/control/desktop-modifier-metadata-candidate.zh-CN.md`。 版本 `2db358336b7736faa47bef79785b67d1b902b5c1`。 内容摘要 `78a517add7f1dec2`。

[同月目录](INDEX.md)
