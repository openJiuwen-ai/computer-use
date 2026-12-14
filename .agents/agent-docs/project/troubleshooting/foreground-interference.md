# 前台被占用、窗口遮挡或用户输入受干扰

先核对 Agent 发出的原始调用及目标。macOS 的 App、Element 定向操作优先后台，显式 Computer 全局输入允许按目标准备原窗口。Windows 和 Linux 要核对实际桌面及平台机制。[输入契约](../specs/input.md) · [平台实现](../modules/INDEX.md)

## 分开记录窗口和输入

在调用前、准备后、首次按下前、释放后和清理结束时记录原应用窗口、用户前台、窗口层序与键盘接收者。在隔离的前台文本框中用可区分的输入验证真实收件。要发现短暂遮挡，需要覆盖调用期间的采样。

| 看到的现象 | 验证方法 |
| --- | --- |
| 目标呈现活动外观，用户仍能在原窗打字 | 分别核对应用内部活动态与系统前台。在原接收者保留及被移除两种初态下验证首次按下。[活动范围](../../../../os_adapter/macos/Sources/Control/Focus/NativeApplicationUse.swift) · [!48 原始对照](../../history/features/2026/12/F_20261201_1952_public-pr-48.md) |
| 用户仍是前台，窗口短暂覆盖用户内容 | 对照准备前、原生菜单打开期间和归还后的层序。用户主动切换窗口后，检查清理只撤销本次仍拥有的变化。[层序回归](../../../../os_adapter/macos/Tests/NativeCommandWindowOrderTests.swift) · [CUA-0159](../../history/issues/2026/11/I_20261121_cua-0159-native-menu-order-transient.md) |
| 全局点击置前后仍点不到 | 区分应用窗口点与屏幕点，核对移动后的换算、遮挡和实际命中。[macOS 全局点](../../../../os_adapter/macos/Sources/Control/NativeGlobalClickTarget.swift) · [Windows 点位资格](../../../../os_adapter/windows/Sources/Control/NativePointerClickAdmission.cs) · [遮挡反例](../../history/bugfix/2026/10/B_20261018_cua-0014-repair.md) |
| 操作已生效，归还失败后会话失效 | 分开核对层序恢复、输入资源释放和派发事实。[CUA-0494](../../history/issues/2026/12/I_20261208_1718_cua-0494.md) |

验收同时报告业务效果、前台输入归属和调用内层序变化。用户接管与无人干预分别验证。[macOS 实机夹具](../../../../tests/manual/macos_application_activity.py) · [错投定位](wrong-target.md) · [返回故障定位](INDEX.md)
