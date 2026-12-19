# [Windows] UI Automation、窗口命中与鼠标输入

从一次失败的点击入手，分别查原 UIA 对象及其可用动作、Win32 窗口、选定路线上需要的可见区域，以及原生派发进度。布局故障可以使鼠标机制暂不可用；声明可执行的 UIA 动作仍有自己的资格和验证方式。

| 需要解释的行为 | 入口 |
| --- | --- |
| 控件有 Invoke 等模式，按钮点击却被提前挡住 | 先看 UIA 对象观察、候选与具体动作的准备，再检查鼠标所需的几何是否扩散到了对象动作。[对象机制](../../../../os_adapter/windows/Sources/Control/Object/) · [行为回归](../../../../tests/native/windows/IntentTests.cs) |
| UIA 看得见按钮，鼠标实际落在弹窗或其他控件 | 对齐原根窗口、当前可见区域、实际命中和控件身份。窗口准备后重新取得元素点；已经捕获的图像点保留其原始映射。[鼠标资格](../../../../os_adapter/windows/Sources/Control/NativePointerClickAdmission.cs) · [点位更新](../../../../os_adapter/windows/Sources/Control/Click/Passes/RefreshClickPointPass.cs) |
| 输入文字时接收者改变，或不清楚哪一段已送达 | 检查键盘准备及派发前接收者，区分 UIA 的当前报告、实际输入接收、以及按键序列的清理进度。[派发前接收者](../../../../os_adapter/windows/Sources/Control/Keyboard/TextDispatch/Passes/ValidateTextDispatchReceiverPass.cs) · [机制测试](../../../../tests/regression/background/test_windows_intent_mechanisms.py) |

[输入契约](../specs/input.md) · [返回模块目录](INDEX.md)
