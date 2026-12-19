# 已派发，界面看起来没有变化

先隔离一次调用，在再次输入前核对原效果。记录原窗口和控件、派发进度、控件变化以及 SDK 回读的起止时刻。优先用接收端计数、测试夹具或独立画面观察。额外调用同一套无障碍读取可能再次触发故障。

| 独立观察 | 下一项对照 |
| --- | --- |
| 接收端没有事件 | 核对系统实际送达的窗口、首次按下前的活动状态、按下和松开的接收者。[错投定位](wrong-target.md) · [首次按下回归](../../../../os_adapter/macos/Tests/NativeFirstPressActivityTests.swift) |
| 原控件收到事件，业务状态没有改变 | 分开观察高亮、选中、弹层关闭和提交。可在相同初态下单独改变真实指针位置或焦点，核对应用消费条件。[排序选项](../../history/issues/2026/11/I_20261121_cua-0233-calc-sort-popup.md) · [预约入口的证据边界](../../history/issues/2026/10/I_20261022_cua-0026.md) |
| 控件先响应，回读期间恢复原样 | 对照仅派发与附带观察，再逐项隔离读取的属性。[写后观察](../../../../computer_use_engine/interaction/write/request/observation.py) · [AX 属性读取](../../../../os_adapter/macos/Sources/Read/AXAttributeReader.swift) |
| 实际效果保留，调用方仍看到旧值 | 对齐采集窗口、观察代次、差量和宿主交付内容。[观察缺失](missing-observation.md) |

## 原例与验收

[CUA-0415 首次观察](../../history/issues/2026/12/I_20261208_0125_date-fields-collapse.md)只能确认回读时日期字段折叠。[独立对照](../../history/issues/2026/12/I_20261209_cua-0415-followup-stages.md)发现点击已展开字段，查询未聚焦静态标签的 `AXSelectedTextRange` 才使它收起。这个对照把调查范围从鼠标派发移到了观察。

验证一次普通点击后字段能持续展开，分别覆盖普通树采集、写后回读、显式选区查询和真实文本输入框。以原控件效果和实际操作次数验收。[修复与实机证据](../../history/bugfix/2026/12/B_20261209_1031_selection-range-observation.md)

[回执与恢复](../specs/input.md) · [返回故障定位](INDEX.md)
