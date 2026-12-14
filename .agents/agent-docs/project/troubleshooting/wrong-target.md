# 操作落到其他窗口或控件

让原控件 A 和相邻控件 B 各自记录事件或内容变化。用不同的可辨认初值重现一次。按下、松开、按键和粘贴的实际接收者可以不同，分别记录。进程号、窗口外观和同名标签只能提供部分证据。

| 在哪一步分离 | 如何区分 | 源码入口 |
| --- | --- | --- |
| Agent 指定 A，SDK 已经解析成 B | 对齐调用方看到的编号、树节点、窗口、截图坐标系和原绑定。压缩前后检查操作归属 | [编号](../../../../computer_use_engine/interaction/read/numbering/) · [会话绑定](../../../../computer_use_engine/session/bindings.py) |
| 解析仍是 A，准备改变了窗口或位置 | 分别移动原窗和替换原控件。前者核对坐标变换，后者核对旧引用是否仍指向原对象 | [锁定目标](../../../../computer_use_engine/interaction/write/passes/pin_operation_target.py) · [Windows 点击点更新](../../../../os_adapter/windows/Sources/Control/Click/Passes/RefreshClickPointPass.cs) |
| 地址仍是原窗，实际收到输入的是 B | 对照接收窗口、实际命中的控件、命中部分是否属于 A。键盘另查当前文本接收者 | [macOS 定向鼠标](../../../../os_adapter/macos/Sources/Control/NativeAddressedPointerReceiver.swift) · [键盘](../../../../os_adapter/macos/Sources/Control/NativeKeyboardReceiverReadiness.swift) · [Windows 文本接收](../../../../os_adapter/windows/Sources/Control/Keyboard/TextDispatch/Passes/ValidateTextDispatchReceiverPass.cs) |

## 验收

固定同一坐标做两组实验。归还用户前台后，原表格仍在时 A 收到一次，B 收到零次。原表格被移除、同名表格接替时 B 仍收到零次。双击另核对首击引发的控件变化，保留已派发的进度。[同框替换反例](../../history/issues/2026/11/I_20261121_cua-0147-chromium-double-click-delayed-receiver.md) · [定向接收回归](../../../../os_adapter/macos/Tests/AddressedPointerTests.swift) · [实机夹具](../../../../tests/manual/macos_element_click_geometry.py)

若 A 在应用主树中可见，实际属于子窗，还要核对[观察范围](missing-observation.md)和[弹窗原件](../../history/bugfix/2026/12/B_20261208_cua-0385-repair.md)。

[观察契约](../specs/observation.md) · [返回故障定位](INDEX.md)
