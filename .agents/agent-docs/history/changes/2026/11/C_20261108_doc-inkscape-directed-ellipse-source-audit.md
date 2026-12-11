---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-012/attempt-002/evidence/inkscape-directed-ellipse-source-audit.zh-CN.md"]
---

# D11-012 attempt 002 的定向拖拽与 GTK 左键状态

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

当前 App.drag 有已就绪直达与准备后定向两种进入路径，最终共享一个定向鼠标序列。准备可能通过 AX 选中已绑定窗口，画布也可已经是前台和键窗。两种路径都使用私有 CGEventSource，发送带本地坐标、窗口号和 subtype 3 的进程事件，不改变真实系统鼠标位置或按住状态。显式 Computer.drag 共享事件构造与配对逻辑，改走 cghidEventTap。当前源码和原生实录都显示，调整 focus/raise 或删除一次窗口检查无法改变实际输送路线。旧仓 2d08ba01 修复的是已经按下后因键窗变化截断剩余拖拽，此轮三个精确序列完整。 定向准备 · 事件构造 · 定向投递 · 显式全局投递 · 前台键盘标记

Inkscape 1.4.4 的椭圆工具只在拖动中的 GDK motion 带有 GDK_BUTTON1_MASK 时开始建立形状。按下和释放之间若未建立形状，释放时会按点击逻辑选择起点对象。上游 GTK 3.24 Quartz 将 AppKit dragged 和 moved 都翻译成 GDK motion，鼠标按键位来自 NSEvent.pressedMouseButtons。现有 AppKit 独立夹具已实测定向 down 和 drag 接收时 pressedMouseButtons=0、combined/HID 左键均 false，收到的是完整拖动事件及正确坐标。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-012/attempt-002/evidence/inkscape-directed-ellipse-source-audit.zh-CN.md`。 内容摘要 `bd3bcf44a8e08ad1`。

[同月目录](INDEX.md)
