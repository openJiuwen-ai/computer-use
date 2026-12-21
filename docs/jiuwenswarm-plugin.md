# JiuwenSwarm 电脑操作插件

在本机 WorkSwarm 的扩展管理中导入插件 ZIP，启用「电脑操作」，随后在新对话里试试「查看我打开的文本编辑器」。在「设置 → 电脑操作」可以开关工具、查看桌面权限提示并重新检测。插件使用包内 SDK，无需配置 Git、编译器、模型接口或 MCP 服务。

- 主智能体使用 `computer_use` 运行 Python。确认框显示本次代码，请按需选择授权范围。选择永久允许后，未来会话也可运行 Python。插件独立记录直接执行的授权。
- 同一对话可以跨轮复用应用、元素和变量。调用 `computer_use_reset` 可清空当前对话的运行状态。其他对话各自独立。
- 对支持 WebUI 的本机客户端，操作时右侧面板可显示目标应用的只读预览。悬停后点放大按钮可进入浏览器画中画，窗口移动和缩放由系统提供。浏览器能力不足时仍可使用面板。预览在本轮结束时停止。
- macOS 14 及以上版本使用启动 WorkSwarm 的应用的辅助功能和屏幕录制授权。Windows x64 需要已登录且解锁的交互桌面。Linux 依赖桌面 Python 的 PyGObject 和 AT-SPI，Wayland 的截图与输入能力取决于 SDK 后端。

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

验收脚本使用临时目录、真实宿主和脚本化模型回复，覆盖安装、设置、审批恢复、变量隔离、重置和卸载。`--macos` 额外启动两个临时窗口，跨两轮读取、点击和输入，检查模型收到的截图、两次预览以及窗口自身记录的输入效果。

## 接入边界

插件基于 WorkSwarm 0.2.11 的扩展事件和主智能体工具注册接口。回合开始时临时接入工具和审批，审批恢复复用原注册。回合结束时还原宿主工具和提示，释放应用活动态和预览。会话结束、关闭开关或卸载时释放工作进程。宿主回合号用于关联事件，原生应用活动使用独立 UUID。

打包版宿主和 SDK 可以各自加载不同版本的 Computer Use。插件按内容校验自己的运行目录，使用宿主可执行文件启动独立 Python 工作进程。工作进程沿用 SDK 的执行、取消、超时与回执机制。
