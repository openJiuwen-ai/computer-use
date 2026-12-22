# JiuwenSwarm 电脑操作插件

在本机 WorkSwarm 的扩展管理中导入插件 ZIP，启用「电脑操作」，随后在新对话里试试「查看我打开的文本编辑器」。在「设置 → 电脑操作」可以启用桌面子智能体、切换 Compile 和检查权限。插件使用包内 SDK，无需配置 Git、编译器、模型接口或 MCP 服务。

- 主智能体通过 `task_tool(subagent_type="cua_agent", task_description="查看当前打开的文本编辑器")` 委派桌面任务。宿主会展示任务并请求授权，可选择本次允许、会话内记住、永久记住或拒绝。已保存的桌面委派授权继续生效。
- 授权覆盖本次桌面任务。子智能体通过 `cua_repl` 以宿主用户权限运行 Python，可以读屏、启动应用、点击和输入。它接收 SDK 的界面树、截图与操作回执，向主智能体报告结果和阻塞原因。
- 同一对话的不同委派可以复用应用、元素和变量。子智能体通过 `computer_use_reset` 清空当前对话的运行状态。其他对话各自独立。
- 对支持 WebUI 的本机客户端，操作时右侧面板可显示目标应用的只读预览。悬停后点放大按钮可进入浏览器画中画，窗口移动和缩放由系统提供。浏览器能力不足时仍可使用面板。预览在本轮结束时停止。
- macOS 14 及以上版本使用启动 WorkSwarm 的应用的辅助功能和屏幕录制授权。Windows x64 需要已登录且解锁的交互桌面。Linux 依赖桌面 Python 的 PyGObject 和 AT-SPI，Wayland 的截图与输入能力取决于 SDK 后端。

## 复用桌面操作

**启用 Compile** 默认开启。可以在对话里说「把刚才导出报表的步骤保存为应用方法」。子智能体可以在当前 SDK 工作进程中查看编写指南，按要求编写、验证并发布方法。验证会实际执行操作，请选用可安全重复的示例。后续对话可按应用名称查找方法，使用稳定应用标识和新的参数调用。

切换选项后，各对话从下一轮开始使用新的 Python 会话，原有变量和句柄失效。关闭时，子智能体停止主动提示和自动加载本地方法。已发布的文件保留在 SDK 方法库，重新启用即可复用。默认目录为 `~/.computer-use/experiences`，可通过环境变量 `COMPUTER_USE_EXPERIENCE_DIR` 指定。

**检查权限** 随时可用，点击只读取状态。macOS 显示辅助功能和屏幕录制状态，Windows 检查交互桌面，Linux 分别显示无障碍、截屏和输入通道。修改系统授权后可再次检查。

## 构建

构建机在同一份源码上生成各平台的 SDK wheel。正式 ZIP 包含 macOS arm64 和 x86_64、Windows x64、Linux x86_64 和 aarch64 五个后端。每种平台仅放一个对应的 cp311-abi3 wheel，Linux 使用含可移植驱动的发行 wheel。打包器检查共享 SDK 一致性、平台标记和驱动摘要。

```sh
uv run --group build python -m interface_adapter.plugins.jiuwenswarm.build_plugin \
  --wheel dist/*.whl --output computer-use-jiuwenswarm.zip
```

单平台验证时，使用本机 wheel 并加 `--single-platform`。在 macOS 上可以用以下命令构建并验收。

```sh
uv run --group build python -m build --wheel --no-isolation -o .artifacts/jws-wheel
uv run --group build python -m interface_adapter.plugins.jiuwenswarm.build_plugin \
  --wheel .artifacts/jws-wheel/*.whl --single-platform --output .artifacts/jiuwenswarm-local.zip
uv run python tests/manual/jiuwenswarm_plugin.py \
  /Applications/WorkSwarm.app/Contents/Resources/backend/workswarm \
  .artifacts/jiuwenswarm-local.zip --macos
```

验收脚本使用临时目录、真实宿主和脚本化模型回复，覆盖安装、开关、权限检查、方法发布与跨会话复用、子智能体注册与还原、委派审批与拒绝、失败回传、变量隔离、重置和卸载。`--macos` 额外启动两个临时窗口，跨两轮读取、点击和输入，检查子智能体收到的截图、两次预览以及窗口自身记录的输入效果。

## 接入边界

插件使用 WorkSwarm 0.2.11 的回合事件和子智能体注册接口。回合开始时挂载 `cua_agent`，沿用宿主的桌面委派提示和审批。若宿主已有内置桌面子智能体，插件仅在本轮替换该入口。自定义同名子智能体保持原样。

每次委派结束时注销子智能体的工具。主回合结束时还原宿主的子智能体列表，释放应用活动态和预览。会话结束、关闭开关或卸载时释放工作进程。宿主回合号用于关联事件，原生应用活动使用独立 UUID。

打包版宿主和 SDK 可以各自加载不同版本的 Computer Use。插件按内容校验自己的运行目录，使用宿主可执行文件启动独立 Python 工作进程。工作进程沿用 SDK 的执行、取消、超时与回执机制。
