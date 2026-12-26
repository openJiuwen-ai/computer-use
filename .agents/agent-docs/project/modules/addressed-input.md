# [macOS] 定向输入、接收者与前台

处理“一次点击已派发却无效果”时，先确认请求引用的窗口和控件，然后分别记录合成活动态、实际用户前台、鼠标事件接收窗口、控件效果与后续读取。灰蓝外观、进程位于前台、AXPress 返回成功各自只能证明一部分事实。

| 要定位的现象 | 源码责任与验收 |
| --- | --- |
| 元素和图像点在同一位置，效果不同 | 图像点保留原窗口的事件地址；元素定向鼠标还要核对原控件或其拥有的交互部分。AX 对象动作、窗口命中和最终鼠标接收者各有资格判定。[定向接收](../../../../os_adapter/macos/Sources/Control/NativeAddressedPointerReceiver.swift) · [原生测试](../../../../os_adapter/macos/Tests/AddressedPointerTests.swift) |
| 应用看似活动、用户层序改变，或归还前台后原控件仍可点 | 调用的活动范围、进程实例和单个操作的生命周期独立。一次操作的按下、松开与清理完成后才可释放其所有权。观察用户是否取得了新的前台或层序，再决定本次可以恢复的准备。[活动范围](../../../../os_adapter/macos/Sources/Control/Focus/NativeApplicationUse.swift) · [窗口层序](../../../../os_adapter/macos/Sources/Control/Focus/NativeUserWindowOrder.swift) · [实机验收](../../../../tests/manual/macos_application_activity.py) |
| 显式全局点击移动后的窗口，或粘贴内容进入错误字段 | 全局点击应用目标按当前窗口几何更新位置，并按需准备原窗口。定向键盘输入则需查当前输入接收者；剪贴板的写入与归还还有独立的生命周期。[全局目标](../../../../os_adapter/macos/Sources/Control/NativeGlobalClickTarget.swift) · [键盘接收](../../../../os_adapter/macos/Sources/Control/NativeKeyboardReceiverReadiness.swift) · [剪贴板事务](../../../../os_adapter/macos/Sources/Control/PasteboardTransaction.swift) |

保留一组正反对照。归还用户前台后，仍存在的原表格应接收一次定向输入；移除原表格后，相同坐标的替代控件应收到零次。记录目标窗口、前台变化和真实输入效果。[输入契约](../specs/input.md) · [返回模块目录](INDEX.md)
