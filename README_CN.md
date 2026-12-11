<div align="center">

# Computer Use

**Your agent has a plan. Give it a desktop.**

openJiuwen 的跨平台桌面好帮手。<br>
读取真实界面，操作桌面应用，把执行结果交回 Agent。

[English](README.md) · 简体中文

<a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-green.svg" alt="License" /></a>
<img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python" />
<img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey.svg" alt="Platform" />

[MCP 接入](docs/mcp.md) · [DeepAgent](docs/deepagent.md) · [ComputerUseEngine 接口](computer_use_engine/__init__.pyi)

</div>

## 演示

| Baba Is You · 解谜操作 | Blender · 场景编辑 |
| :--- | :--- |
| ![Baba Is You 操作关键帧：移动、推动石头、绕过障碍，最后出现通关画面。](docs/assets/baba-is-you-preview.gif) | [![Blender 操作精选：调整底座、设置球体材质、旋转轨道圆环。](docs/assets/jiuwen-cua-blender-preview.gif)](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |
| 移动角色、推动石头并绕过障碍，最后出现 **CONGRATULATIONS!** 通关画面。 | 调整底座，创建球体与轨道圆环，设置材质与灯光，保存工程。[查看或下载完整演示 ↗](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |

<sub>两者均为演示剪辑，播放时长不代表实际任务耗时。</sub>

## 接入方式

Computer Use 为 Agent 提供 `Computer → App → Element` 接口：读取应用与窗口、结合无障碍树和截图定位目标、执行操作，再读取结果。模型负责理解任务和判断是否完成；ComputerUseEngine 负责目标解析、输入派发与操作回执。

| 你的起点 | 接入方式 | 从这里开始 |
| --- | --- | --- |
| 已有支持 MCP 的 Agent | MCP 提供 `computer_use(title, code)`，Python 变量跨调用保留 | [MCP 接入指南](docs/mcp.md) |
| 想直接控制观察和操作流程 | ComputerUseEngine 的同步 Python 接口，可与自己的模型、应用或脚本组合 | [ComputerUseEngine 使用参考](docs/mcp.md#python-sdk) |
| 使用 openJiuwen 构建应用 | DeepAgent 提供 `invoke()`、`stream()` 和 `Runner` 接入 | [DeepAgent 接入指南](docs/deepagent.md) |

### ComputerUseEngine 示例

选一个应用，读取界面，按观察中的编号点击，再检查变化。完成下方安装后，可将示例保存为 `try_desktop.py`，运行 `uv run --python 3.12 --no-sync python try_desktop.py`：

```python
from computer_use import Computer

with Computer() as computer:
    for item in computer.list_apps():
        print(item.id, item.display_name)

    app = computer.app(int(input("App ID: ")))
    print(app.read().text)

    target = int(input("Element ref: "))
    result = app.element(target).click()
    print(result.status)
    print(app.read().text)
```

ComputerUseEngine 调用同步返回。需要图像时使用 `app.read(view="both")`；在 MCP 中，文字、图片和动作回执会交付给 Agent。游戏与自绘画布可结合截图和坐标输入，参见[截图坐标与全局输入](docs/mcp.md#4-接口使用参考)。

## 快速开始

在要操作的电脑上运行，保持图形桌面已登录、未锁屏。先按[源码构建指南](docs/build-from-source.md)准备对应平台的工具链与系统依赖，再安装 MCP 与 ComputerUseEngine：

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

然后按 [MCP 指南](docs/mcp.md#3-接入自己的-agent)配置客户端，让 Agent 完成第一次观察：

```text
请使用 computer_use 列出正在运行的应用，并读取我指定的应用窗口。
```

接入 DeepAgent 时，将安装选项改为 `--extra agent`，并按 [DeepAgent 指南](docs/deepagent.md)配置支持工具调用和图片输入的模型。它也提供可直接对话的 CLI。

<details>
<summary><strong>平台支持与运行要求</strong></summary>

| 平台 | 运行条件 |
| --- | --- |
| macOS | macOS 14.0+，Apple 芯片或 Intel；读取与控制应用需要辅助功能权限，截图需要屏幕录制权限。 |
| Windows | Windows 10 1903 / Build 18362+ 或 Windows 11，x64；需要 .NET Framework 4.8 或 4.8.1。 |
| Linux | glibc，x86_64 或 ARM64；需要 PyGObject、AT-SPI 2、图形会话的 D-Bus，以及 X11 / xkbcommon。截图与模拟键鼠需要 X11；Wayland 可读取应用的无障碍树并执行应用暴露的无障碍动作。 |

ComputerUseEngine / MCP 使用标准版 CPython 3.11–3.15，DeepAgent 使用 3.11–3.13。Linux 驱动还需要能加载 PyGObject 的系统 Python 3.11+。Debian 13 的 AT-SPI 已验证；Debian 12 自带版本可能在应用枚举时超时。预编译 wheel 须匹配操作系统、架构与 glibc 要求。详见[平台构建指南](docs/build-from-source.md)。

</details>

## 功能

| 能力 | 说明 |
| --- | --- |
| 界面观察 | 无障碍树、窗口截图、名称与编号定位；MCP 默认返回文字差异，减少重复上下文。 |
| 目标输入 | 应用、窗口与元素范围；macOS 的 App / Element 操作优先使用后台或定向路线，显式 Computer 输入走全局路线。 |
| 拖动反馈 | `begin_drag()` 持按，`move_and_observe()` 获取新图，调整后 `release()`。见[拖动与视觉反馈](docs/mcp.md#拖动与视觉反馈)。 |
| 回执与观察 | 保留动作回执与写后观察，区分“已经派发”和“结果已确认”；日志写入 `~/.computer-use/logs`。 |
| 应用方法复用 | 在 ComputerUseEngine 会话中调用 `computer.document("compile")`，了解如何发现、编写、验证与发布可复用的应用方法。 |

桌面操作的基本循环是 **观察 → 操作 → 再观察**。应用的控件机制与平台能力不同，实际效果由后续观察核对。

## 项目结构

![架构：外部 Agent 与 DeepAgent 经 MCP 调用 ComputerUseEngine，Python 应用直接调用 ComputerUseEngine，原生平台驱动操作桌面应用。](docs/assets/computer-use-engine-architecture.png)

| 目录 | 职责 |
| --- | --- |
| [`computer_use_engine/`](computer_use_engine) | ComputerUseEngine：界面观察、目标解析与操作执行 |
| [`os_adapter/`](os_adapter) | 各平台的原生驱动与资源 |
| [`interface_adapter/mcp/`](interface_adapter/mcp) | MCP 工具、持久 Python 会话与结果交付 |
| [`computer_use_agent/`](computer_use_agent) | DeepAgent 组装、模型配置与 CLI |
| [`tests/`](tests) · [`scripts/`](scripts) | 验证、构建与平台准备 |

## 文档

[构建与安装](docs/build-from-source.md) · [MCP](docs/mcp.md) · [DeepAgent](docs/deepagent.md) · [ComputerUseEngine 接口](computer_use_engine/__init__.pyi) · [开发打包](PACKAGING.md)

## 参与贡献

欢迎通过 Issue 与 Pull Request 参与。提交前请确保：

1. 原生驱动改动附带可在本机编译通过的说明；
2. 引擎层改动不引入对任何智能体框架的依赖；
3. 新增行为有对应的单元测试或可复现的探针脚本。

项目约定见 [AGENTS.md](AGENTS.md)。

## 开源许可证

本项目基于 [Apache License 2.0](LICENSE) 开源。

本产品仅作为流程编排工具，不包含 AI 模型能力；用户在连接 AI 模型用于特定业务场景时，需自行承担欧盟 AI 法案等相关合规义务。
