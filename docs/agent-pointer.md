# Agent 光标

macOS、Windows 和 Linux X11 默认显示带光晕的纸飞机。它标记 Agent 的操作点，保留用户自己的系统光标。要关闭显示，在启动驱动前设置 `COMPUTER_USE_POINTER=0`。

**文本输入支持 I 形提示。** 插入、替换和粘贴可以直接触发。定向输入优先标记已有观察中的控件中心，也可以使用同一窗口里已知的编辑器或焦点控件。全局输入缺少控件坐标时可以用当前鼠标位置提示活动。图标无法指示精确的字符插入位置、输入法候选位置或选区边界。显示层不跟踪用户打字，不读取输入内容来判断状态。

## 44 种状态

三端都能绘制下面的图形。**动作**来自 Agent 的请求或已派发的事件。**控件**来自已有的 AX、UIA 或 AT-SPI 记录。**系统**要求系统光标和操作点重合，且能识别其类型。**—** 表示该端目前没有可靠的自动触发信号。未知状态回到可用的动作提示、纸飞机或隐藏。

| 状态 | macOS | Windows | Linux X11 | 触发条件 |
| --- | --- | --- | --- | --- |
| 常态 `normal` | 动作 | 动作 | 动作 | 移动到已知操作点，机头对准热点 |
| 按下 `press`、长按 `hold`、松开 `release` | 动作 | 动作 | 动作 | 按住后的 460 毫秒出现第二道环，原地松开显示释放反馈 |
| 单击 `click`、双击 `double-click` | 动作 | 动作 | 动作 | 一次或两次点击波纹 |
| 右击 `right-click`、中键 `middle-click` | 动作 | 动作 | 动作 | 蓝紫色波纹或滚轮标记 |
| 拖动 `drag`、放下 `drop` | 动作 | 动作 | 动作 | 包括一次拖动和跨请求拖动。放下只表示松开的地点 |
| 滚动 `scroll-up`、`scroll-down`、`scroll-left`、`scroll-right` | 动作 | 动作 | 动作 | 按滚动方向显示箭头 |
| 闲置 `idle` | 计时 | 计时 | 计时 | 空闲 5 秒后变淡，30 秒后隐藏。按住期间独立计时 |
| 悬停 `hover` | 控件 | 控件 | 控件 | 当前目标被标为按钮、菜单项等 |
| 文本 `text` | 动作、控件、系统 | 动作、控件、系统 | 动作、控件、系统 | `insert`、`replace`、`paste`、粘贴快捷键或文本控件 |
| 竖排文本 `vertical-text` | 系统 | — | 系统 | 竖排 I 形，不能从普通输入意图判断书写方向 |
| 链接 `link` | 控件、系统 | 控件、系统 | 控件、系统 | 链接控件或指向手势 |
| 单元格 `cell` | 控件 | 控件 | 控件、系统 | AXCell、UIA 同时给出行列、AT-SPI 表格单元格或主题名称 |
| 帮助 `help` | 快捷键、控件 | 快捷键、系统 | 快捷键、系统 | 例如 F1 |
| 快捷菜单 `context-menu` | 动作、系统 | 动作 | 动作、系统 | 打开菜单或菜单快捷键。普通右击保留独立反馈 |
| 复制 `copy` | 快捷键、系统 | 快捷键 | 快捷键、系统 | 复制快捷键或系统拖放复制信号 |
| 创建别名 `alias` | 系统 | — | 系统 | 系统给出链接拖放标记 |
| 禁止 `not-allowed` | 控件、系统 | 控件、系统 | 控件、系统 | 已观察到禁用状态或系统明确禁止。未知状态不视为禁用 |
| 不可放置 `no-drop` | 系统 | 系统 | 系统 | 拖动期间收到禁止信号 |
| 处理中 `progress`、等待 `wait` | 计时、控件 | 计时、系统 | 计时、系统 | 已定位的操作持续约 650 毫秒、1.8 秒。点击和拖拽反馈优先 |
| 放大 `zoom-in`、缩小 `zoom-out` | 快捷键、系统¹ | 快捷键 | 快捷键、系统 | 放大缩小组合键或相应的系统放大镜 |
| 精确选择 `crosshair` | 系统 | 系统 | 系统 | 十字光标 |
| 手写笔 `pen` | — | — | 系统 | 主题给出 pen 或 pencil |
| 可抓取 `grab`、抓取中 `grabbing` | 系统 | — | 系统 | 张开或握住的手掌 |
| 移动 `move` | — | 系统 | 系统 | 四向移动光标 |
| 全向滚动 `all-scroll` | — | — | 系统 | 主题明确标记全向滚动 |
| 位置 `pin`、人物 `person` | — | 系统 | 系统 | 对应标准句柄或命名光标 |
| 水平 `ew-resize`、垂直 `ns-resize` | 系统 | 系统 | 系统 | 边缘调整箭头 |
| 对角 `nwse-resize`、`nesw-resize` | 系统¹ | 系统 | 系统 | 两条对角线分别匹配 |
| 列宽 `col-resize`、行高 `row-resize` | 系统¹ | — | 系统 | 有明确的列或行分隔线信号 |

¹ 该系统信号使用 macOS 15 起提供的标准图像。图形、热点及映射见 [roles.json](../os_adapter/assets/agent-pointer/roles.json)，动作时序见 [motion.json](../os_adapter/assets/agent-pointer/motion.json)。系统主题、应用自绘光标和后台定向操作都可能使系统信号不可用。快捷键只提示操作意图，等待图标只提示耗时。它们不能证明应用接受了输入、允许拖放或已停止响应。

## 显示与执行的边界

三端按 [motion.json](../os_adapter/assets/agent-pointer/motion.json) 中的 `display.scale` 将光标、光晕和动效放大到设计尺寸的 1.728 倍。缩放围绕各图形的热点进行，实际输入坐标保持不变。

驱动只向长度有限的队列投递通知。显示模块在后台读取已发布的记录，独立的 UI 进程绘制穿透窗口。发给 UI 的消息只含位置、窗口定位信息、匿名序号与绘制提示，不含键入的文本、截图或控件树。系统光标识别只发生在 UI 进程内。显示不额外请求无障碍信息，不修改系统光标或焦点，不向执行端发送指令或回执。

队列拥塞允许丢帧。显示缺失、停滞或崩溃时，输入、释放、取消与截图都不等待 UI，也不重放操作。显示恢复前可能短时缺少动画或停留在旧位置。各平台的约束如下。

- [macOS 显示模块](../os_adapter/macos/Sources/AgentPointer/) 将 [NSCursor.currentSystem](https://developer.apple.com/documentation/appkit/nscursor/currentsystem) 的图像与已知图像匹配。该属性可以为空。桌面截图用 [ScreenCaptureKit 的排除列表](https://developer.apple.com/documentation/screencapturekit/sccontentfilter/init%28display%3Aexcludingwindows%3A%29) 排除可见及暂时隐藏的装饰窗口。截图期间新建的光标窗口会推迟到下一次可绘制时再显示，采图不等待显示进程。应用目录按进程身份过滤当前驱动的光标助手。实际点击和滚动位置优先于观察到的控件中心。
- [Windows 显示模块](../os_adapter/windows/Sources/AgentPointer/) 将 [GetCursorInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getcursorinfo) 返回的句柄与[系统预定义光标](https://learn.microsoft.com/en-us/windows/win32/menurc/about-cursors) 匹配。控件提示使用窗口内坐标，窗口平移时一同移动。优先采用本次观察中窗口根节点的边界。只观察子树时，显示模块在后台采样窗口位置，采样前发生的移动可能造成偏差。相同的尺寸调整箭头不能可靠区分窗口边框和表格分隔线。装饰窗口请求 [WDA_EXCLUDEFROMCAPTURE](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity)。Windows 10 2004 以前会退回 WDA_MONITOR，不能保证每种录制方式都能排除该窗口。
- [Linux 显示模块](../os_adapter/linux/src/computer_use_linux/agent_pointer/) 使用 [X Shape](https://www.x.org/releases/X11R7.7/doc/xextproto/shape.html) 的空输入区域。XFixes 2 可读取主题提供的光标名称，未命名的图形不做形状猜测。[XGetImage](https://www.x.org/releases/X11R7.5/doc/man/man3/XGetImage.3.html) 读取根窗口时没有排除窗口列表。桌面读取开始后异步隐藏标记，繁忙或挂起时首帧仍可能带光标。释放结果未知时清除拖动提示，不播放放下动画。仅在解释器退出时为回收挂起的显示进程预留最多 600 毫秒。没有合成器时仅绘制轮廓。Wayland 会话没有此 X11 叠层，详见 [Linux 依赖](build-from-source/linux.md)。

## 验证入口

在仓库根目录运行基础检查。Windows 绘制测试需要 .NET Framework 4.8，或具备 libgdiplus 的 Mono。后者仅覆盖可移植逻辑。

```sh
uv run pytest tests/regression/test_agent_pointer_isolation.py tests/unit_tests/test_windows_pointer_artwork.py os_adapter/linux/tests/test_agent_pointer.py
swift test --package-path os_adapter/macos --filter AgentPointer
```

在已登录并允许屏幕录制的 macOS 上，可用白色测试窗口验证桌面截图。测试会在窗口枚举完成后首次显示光标，比较返回 PNG 中相同区域的像素，并检查应用目录。测试不会保存截图。

```sh
CUA_POINTER_INTEGRATION=1 swift test --package-path os_adapter/macos --filter AgentPointerIntegrationTests
```

macOS 上还可以用仓库自带的临时编辑器核验真实效果。测试关闭全局输入，挂起当前驱动自己的光标子进程后读取窗口并继续打字，再结束该子进程，检查文本逐次追加、窗口未抢占前台且驱动未重连。需要辅助功能和屏幕录制权限。

```sh
env -u COMPUTER_USE_POINTER COMPUTER_USE_MACOS_DRIVER=parent uv run python tests/manual/macos_agent_pointer.py
```

仅在隔离的 Linux X11 测试显示器上运行真实输入测试。该测试会派发按键和鼠标事件，检查点击穿透、首帧截图、显示异常以及拖动释放。

```sh
env -u WAYLAND_DISPLAY XDG_SESSION_TYPE=x11 CUA_X11_NATIVE_TEST=1 \
    xvfb-run -a dbus-run-session -- python3 -m pytest os_adapter/linux/tests/test_held_drag_x11.py -q
```
