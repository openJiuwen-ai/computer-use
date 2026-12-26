# 缺少窗口、控件、编号或文字

在同一次读取中选一个可辨认的对象，从原生数据追到模型实际收到的内容。保留请求范围、窗口身份、区域、观察代次及缺口说明。完整读取、差量和续读要核对调用方已经持有的内容。

| 首次缺失位置 | 最小对照 | 入口 |
| --- | --- | --- |
| 窗口目录或原生子树 | 同时打开主窗和附属弹窗，比较应用范围与明确窗口范围。区分窗口仍在但局部树不可读、窗口已经关闭 | [窗口视图](../../../../computer_use_engine/interaction/read/views/) · [macOS 弹窗关系](../../../../os_adapter/macos/Sources/Windowing/NativePopupAttachment.swift) · [部分发现回归](../../../../os_adapter/macos/Tests/NativePopupScopeOmissionTests.swift) |
| 采集有节点，表示后控件或动作消失 | 在相邻同名控件上保留不同状态和动作，比较压缩前后编号、动作归属以及绑定窗口 | [阅读组件](../../../../computer_use_engine/interaction/read/accessibility/) · [编号投影](../../../../computer_use_engine/interaction/read/numbering/) |
| SDK 已生成内容，调用方看不到 | 比较驱动响应、SDK 输出和宿主最终的文本与图片。隔离单字段校验、裁剪和交付限制 | [交付](../../../../computer_use_engine/interaction/read/delivery/) · [接入层](../modules/integration.md) · [Windows 描述字段案例](../../history/issues/2026/11/I_20261116_cua-0033.md) |

## 验收

让一部分树不可读，确认其余窗口、可用图像和缺失范围能准确交付。弹窗仍在时按其编号核对真实绑定；关闭后复用旧引用，主窗同名控件应收到零次输入。[弹窗绑定案例](../../history/bugfix/2026/12/B_20261208_cua-0385-repair.md) · [多窗口图像与文字](../../history/bugfix/2026/12/B_20261208_cua-0478-repair.md)

若读取本身改变了界面，转到[操作无效](ineffective-actions.md)。若总在特定规模或时限下丢内容，转到[性能与预算](performance.md)。

[观察契约](../specs/observation.md) · [返回故障定位](INDEX.md)
