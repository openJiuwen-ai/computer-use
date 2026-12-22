# MCP 接入层导览

MCP 接入层将宿主发来的 Python 代码交给独立 worker 执行，并管理输出、取消和进程退出。它不实现控件查找、输入选路或原生动作，这些由 `computer_use` SDK 与平台驱动负责。

## 进程关系

```text
宿主 / MCP 客户端
  └─ MCP 服务进程：server → ExecutionSession
       └─ 持久 worker 进程：runtime.Runtime
            ├─ 模型代码的 Python 命名空间
            └─ computer_use SDK（computer_use_engine/，同进程导入）
                 └─ 平台驱动进程
```

worker 是执行进程，engine 是它导入的库，不是 worker 旁边的另一个服务。Runtime 负责执行代码与交付结果，桌面操作由 SDK 完成。worker 的进程隔离保护协议与生命周期，不构成权限沙箱。

模型代码同步调用 SDK。观察默认按实际交付的基线输出 diff，`read(full=True)` 请求完整展示。动作回执和观察分别交付，清空 worker 会清除观察基线。使用方法见 [MCP 接入指南](../../docs/mcp.md)。

## 通用工具中的拖动反馈

通过普通 `computer_use` 执行 SDK 代码，无需额外的拖动工具或引用表。先读取窗口，让模型收到图片；
下一次调用复用 Python 命名空间中的 `app`、`ref`，使用实际图片坐标：

```python
gesture = app.begin_drag((100, 200), window=ref, timeout=60)
feedback = gesture.move_and_observe((180, 200))
```

`move_and_observe()` 的动作回执、新图、坐标来源和原生状态会自动呈现，即使只赋值、不打印也一样。
模型收到结果后，在下一次调用中通过原 `gesture` 调整或释放。释放后重新读取窗口，核对真实控件结果。
执行器不暂停或重排 Python 语句，脚本中预先写好的 `read → release` 仍照常执行；
这不等于模型已在中间看到新图并作出决定。

`app.begin_drag()` 定向原应用和原窗口；`computer.begin_drag(app.point(..., window=ref))` 使用全局鼠标，
对应的 `move_and_observe(..., app=app, window=ref)` 显式指定观察窗口。全局路线要求目标可见、不被遮挡，
不会自动置前。当前两种分段输入均由 macOS 和 Windows 驱动提供，不支持的驱动明确拒绝，不静默降级。
App 定向事件不会设置系统全局鼠标按键位，轮询该状态的控件仍有兼容限制，详见
[SDK 说明](../../docs/app-drag.md)。

`begin_drag()`、`status()`、`release()` 不额外增加截图或状态查询；需要状态时显式执行
`gesture.status()`，工具会自动打印原生采样结果。时间以原生采样为准，展示层不缓存或推算手势状态。
部分失败仍交付已完成动作、可用图片与状态，并说明缺失阶段；保留原错误，不重放已派发动作。
重置 worker 会清除 Python 对象，并按原输入路线清理手势。一次性拖动继续保留。
完整使用流程见 [MCP 接入指南](../../docs/mcp.md#macos-拖动与视觉反馈)。

## 跨会话的应用经验

宿主读取应用目录的 `active.json`，或用 `computer-use://experience/catalog{?text}` 查询本轮提及的应用签名。目录查询不启动桌面 worker。用 `computer.app("com.apple.calculator").calculate_add(12, 7)` 调用已发布方法。工具元数据 `experienceCalls` 记录实际执行的方法、修订与完成状态。

如果脚本已经选定了文档或窗口，从 `computer_use.compile` 导入 `ExperienceLibrary`，用 `Calculator = ExperienceLibrary()("com.apple.calculator")` 取得已发布类，再调用 `Calculator.from_app(app).calculate_add(12, 7)`，沿用原句柄的窗口和观察。

用户要求保留流程时，Agent 用 `computer.document("compile")` 读取指南，通过文件工具直接编辑应用目录的 `experience.py`。本地 `verify` 命令运行实机示例并独立核验结果，`publish` 按源码摘要切换活动版本。文件工具和 MCP 共享 `COMPUTER_USE_EXPERIENCE_DIR` 指定的库，默认 `~/.computer-use/experiences`。例如，在同一对话中先要求计算加法，再说「把刚才的加法保存为可复用的方法」。[Compile 指南与完整示例](../../computer_use_engine/skills/compile-app/SKILL.md)

## 文件按职责归类

| 类别 | 文件 | 职责与状态归属 |
| --- | --- | --- |
| MCP 入口 | `__init__.py` | 包标识；无运行状态。 |
| MCP 入口 | `__main__.py` | `python -m computer_use_mcp` 的入口，转到 server.cli。 |
| MCP 入口 | `server.py` | 注册工具、校验参数、协商能力、发送 MCP 通知；服务进程创建 ExecutionSession。 |
| 内容交付 | `drag_presentation.py` | 将 SDK 分段拖动反馈呈现为状态、坐标来源与部分失败说明；复用既有动作和观察交付，不维护原生手势状态。 |
| 执行生命周期 | `session.py` | 服务进程监督 worker；持有在途执行、45 秒无进展看门狗、reset/退出屏障与 Journal。 |
| 执行生命周期 | `runtime.py` | worker 入口；持有 Python 命名空间、Computer 实例、执行守卫与输出回调；调用 SDK，不直接实现桌面动作。 |
| 内容交付 | `output.py` | OutputBuffer 限额与合并；ObservationOutput 暂存与去重；ObservationPresenter 保存差分基线。服务和 worker 各有独立输出缓冲，观察基线只在 worker。 |
| 内容交付 | `image_delivery.py` | 单张图片的尺寸与编码后字节上限（`COMPUTER_USE_IMAGE_MAX_BYTES`，默认 1 MiB Base64）；超限时从原图降低分辨率重新渲染。编码时取单张上限与 OutputBuffer 留给单张图片空间中较小的值，交付时再受本次调用剩余预算约束。 |
| 内容交付 | `baseline_store.py` | 已交付基线的内存与临时文件存储；容量决定存放位置，失效与生命周期决定何时清除。 |
| 通信与平台适配 | `worker_transport.py` | worker 私有通道连接、Windows 客户端认证、帧编解码、兼容旧 JSONL、诊断批量发送；不管理进程或重试。 |
| 通信与平台适配 | `windows_worker.py` | Windows 端创建 worker、Job Object 绑定、认证监听与后代退出屏障；保持平台机制独立。 |
| 诊断记录 | `diagnostics.py` | IPC 与日志共用的诊断 JSON 编码；服务进程的 Journal 写 JSONL 日志及日志元数据。导入模块不创建日志，只有实例化 Journal 才创建。 |
| 可选桌面接入 | `desktop_bridge.py` | 在交互登录会话中创建完整 MCP 子进程，认证并转发 MCP stdio；不只是转发引擎到驱动的协议。它有独立 CLI 与连接生命周期。 |
