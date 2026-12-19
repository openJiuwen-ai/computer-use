# 目标仍然存在，操作却被拒绝

先从[写入进度](../../../../computer_use_engine/interaction/write/progress.py)核对操作停在哪里。若业务输入可能已经派发，先查[重复执行](repeated-actions.md)。以下对照用于已经确认没有业务输入的情况。

| 停止位置 | 最小对照 | 修改落点 |
| --- | --- | --- |
| 语义路径找不到已公布的控件 | 在同一窗口分别用原元素引用和路径定位。核对解析后的身份、匿名布局节点的真实能力和唯一性 | [目标解析](../../../../computer_use_engine/interaction/write/resolution/)及对应查询机制 |
| 解析到同一元素，普通点击无候选 | 在独立初态比较对象动作和原窗口定向鼠标。分别检查动作是否有效、点位是否可达、命中部分是否属于原控件 | [路线选择](../../../../computer_use_engine/interaction/write/routes/selection/)与[平台机制](../modules/INDEX.md) |
| 准备完成仍沿用旧条件 | 对照准备前后原窗口、焦点、几何和输入接收者。确认本次准备改变了哪一项 | 在使用该事实的机制中刷新；保留[原操作绑定](../../../../computer_use_engine/interaction/write/passes/pin_operation_target.py) |

例如，Windows 的鼠标路线依赖点位和可见区域。缺少这些信息时，继续核对原控件的 UIA 动作。某个显式动作成功只证明该动作可用，普通点击还要满足本次手势、目标和授权。[Windows 案例](../../history/bugfix/2026/10/B_20261018_cua-0013-repair.md) · [macOS 标签与同名控件的复验边界](../../history/issues/2026/12/I_20261208_cua-0459-verification.md)

## 验收

- 保留原目标，撤去一条路线的条件。存在同义路线时，一次调用产生一次预期效果。[Windows 原生回归](../../../../tests/native/windows/IntentTests.cs) · [Linux 已选页面案例](../../history/bugfix/2026/12/B_20261209_1121_public-pr-77.md)
- 移除原目标，让同名邻居占用原位置。邻居应收到零次输入。准备后仍需核对实际接收者。[首次按下回归](../../../../os_adapter/macos/Tests/NativeFirstPressActivityTests.swift)

[输入契约](../specs/input.md) · [返回故障定位](INDEX.md)
