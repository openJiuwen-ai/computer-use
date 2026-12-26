---
topics: ["input-routing"]
sources: ["cua-docs:decisions/gimp-replace-quartz-routing-20261202.zh-CN.md"]
---

# GIMP 的 Replace 点击为何没有触发

设计或调查。日期 2026-12-02 采用来源文件或批次日期。

2026 年 12 月 2 日，在 macOS 26.6.1 上使用普通 SDK 复测。GIMP 3.2.6 随附 GTK 3.24.52，项目为 decisions 分支工作树，基线 4c7490a5。每轮使用独立 GIMP 实例、配置和一张已知像素的 80×50 PNG。覆盖确认窗出现后，重新读取窗口，使用其中唯一识别为 Replace 的视觉元素，调用一次 app.element(VisualRef(...), window=...).click()。同时记录系统前台进程、窗口几何、应用收到的原生鼠标事件、GDK 选择的窗口、GTK 控件信号和最终文件。实验夹具 · 观察方法及限制

在完整复现的前台失败样本中，系统前台 PID 与 GIMP PID 同为 59682。GTK 报告 Replace 已映射、可用，且为确认窗的焦点和默认按钮。SDK 瞄准按钮文字中心，本次窗口引用对应原生确认窗 38150；GIMP 进程实际收到的按下和释放也都携带 38150 和同一个窗内坐标。按下时 NSApp.isActive=true。窗口与指针取样 · 按钮状态 · 按下时收到的原生事件

## 机制与选择

以下是定位到 GDK 改投之后的初步建议。后续可逆实验还发现了按下后丢失按钮位置的第二个原因，已在共享 SDK 修复并增加回归。实现和验收以误拒绝与首次点击复盘为准。

完成当前覆盖操作。 在首次派发前，若同一确认窗的实际观察能确认文件、目标按钮及 Return 会触发该目标，可以选择已有的窗口定向按键；普通 SDK 使用 app.press_key("Return", window=confirm.window_ref)，Decisions 已有 region_window_key。普通 SDK 对照通过截图核对按钮轮廓，完成全部步骤后 4,000/4,000 像素匹配。仅有 OCR 文本时，Replace 和 Cancel 的文字无法告诉调用方 Return 会激活谁。另有接收窗口未就绪且键未派发的样本，键盘路线也有适用条件。

原件 `cua-docs:decisions/gimp-replace-quartz-routing-20261202.zh-CN.md`。 内容摘要 `10921c64160a1a78`。

[同月目录](INDEX.md)
