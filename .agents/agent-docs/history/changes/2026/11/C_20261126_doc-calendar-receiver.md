---
topics: ["target-binding", "input-routing"]
sources: ["cua-docs:evidence/intent-execution-8ca5-20261126/tencent-directed-click-20261127/calendar-receiver.md"]
---

# 腾讯会议日历如何判定弹层外点击和日期

研发或验收记录。日期 2026-11-26 采用来源文件或批次日期。

腾讯会议 3.48.1 的 Qt 制品里有两层坐标判断。日历弹层可以在按下时依据系统当前指针位置自动隐藏。日期网格在释放时依据这次鼠标事件携带的屏幕位置选择日期。一次窗口定向点击可以为这两层提供不同的位置。

实机 AX 树出现了 atg_pre_month_name、atg_next_month_name 和星期文字。arm64 的 CalanderWidget::SetupUi 在 0x1e91c4、0x1e9350 引用这两个完整标识，并分别调用 WMQtUiUtil::SetAccessibleName。同一个函数在 0x1e9608 创建 CalanderGridWidget。其构造函数在 0x1e5864 初始化基类 QFGridWidget。该网格实现 OnGridPaint 绘制日期格，与 AX 树能看见月份按钮、未列出逐日子件的结构一致。

## 验证及边界

这两条 AX 标识能对应到同一个产品控件实现。静态关系可以解释“弹层关闭而日期没有选中”，但尚无本次失败手势的逐事件记录来区分弹层提前隐藏、网格未收到按下或释放、释放坐标落在格外等情况。同一日历控件也可能被不同宿主复用。上述判断限于这个 Qt 日历实现；主窗“全部会议”入口需要独立的接收者证据。

核对的应用标识为 com.tencent.meeting，构建号为 138507753。制品模块版本为 [网络地址]，arm64 UUID 为 1F74D494-D724-3653-926A-98FE9FA4C8BE，整个通用二进制的 SHA-256 为 d2a7b1cb3fc7c31bb05b52965191825fc20b914695e929a8f454234d3cf87e66。文中地址为该 arm64 切片的静态虚拟地址。本机制品

原件涉及 如何对应到日历控件、哪个位置决定结果、证据范围。

原件 `cua-docs:evidence/intent-execution-8ca5-20261126/tencent-directed-click-20261127/calendar-receiver.md`。 内容摘要 `c109cf4c7dc9660b`。

[同月目录](INDEX.md)
