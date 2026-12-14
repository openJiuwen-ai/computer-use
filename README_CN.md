<div align="center">

**Computer Use · openJiuwen**

<h1>Your agent has a plan.<br> Give it a desktop.</h1>

openJiuwen 的跨平台桌面好帮手。<br>
看清界面，动手操作，再确认结果。

[**开始使用 →**](#开始使用) &nbsp; · &nbsp; [MCP](docs/mcp.md) &nbsp; · &nbsp; [DeepAgent](docs/deepagent.md) &nbsp; · &nbsp; [English](README.md)

| Baba Is You · 解谜操作 | Blender · 场景编辑 |
| :---: | :---: |
| ![Baba Is You 操作关键帧：移动、推动石头、绕过障碍，最后出现通关画面。](docs/assets/baba-is-you-preview.gif) | [![Blender 操作精选：调整底座、设置球体材质、旋转轨道圆环。](docs/assets/jiuwen-cua-blender-preview.gif)](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |
| [走到旗帜](docs/assets/baba-is-you-preview.gif) | [查看或下载完整演示 ↗](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |

<sub>两者均为演示剪辑，播放时长不代表实际任务耗时。</sub>

**macOS · Windows · Linux**

</div>

## Introduction

模型决定下一步，**操控引擎把它落实为桌面操作。**

**读取。** 获取应用的无障碍树和截图，通过控件名称、观察中的编号或图上的坐标定位。

**操作。** 沿着 `Computer → App → Element` 点击、输入、滚动与拖动。macOS 的 App / Element 操作优先使用后台或定向路线，减少前台干扰。

**确认。** 保留动作回执，再读取一次界面。输入已经派发、任务已经完成，是两件事。

## 开始使用

### 交给 Agent

将对应文案发送给能修改项目代码、执行命令的编程 Agent：

**通过 MCP 接入：**

```text
请阅读 https://gitcode.com/openJiuwen/computer-use/blob/main/docs/mcp.md，按文档从源码构建安装 Computer Use，通过 MCP 接入我正在使用的 Agent 并验证接入。
```

**接入 DeepAgent：**

```text
请阅读 https://gitcode.com/openJiuwen/computer-use/blob/main/docs/deepagent.md，按文档从源码构建安装 Computer Use，将 Computer Use DeepAgent 接入当前项目并验证接入。
```

### 自己接入

| 你已有… | 接入方式 | 从这里开始 |
| :--- | :--- | :--- |
| 支持 MCP 的 Agent | **MCP** | [为它接上桌面工具](docs/mcp.md#3-接入自己的-agent) |
| Python 代码 | **SDK** | 下方完整示例 · [完整接口](computer_use_engine/__init__.pyi) |
| openJiuwen 应用 | **DeepAgent** | [集成到你的应用](docs/deepagent.md) |

**从 MCP 开始。** 在要操作的电脑上运行，保持图形桌面已登录、未锁屏。先按[构建指南](docs/build-from-source.md)准备平台工具链和依赖，然后：

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

<details>
<summary><strong>连接 MCP 客户端</strong></summary>

在支持 `mcpServers` 的客户端中添加：

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use/.venv/bin/computer-use-mcp",
      "args": [],
      "env": { "PYTHONSAFEPATH": "1" }
    }
  }
}
```

将 `command` 替换为本机仓库中可执行文件的绝对路径。Windows 使用 `C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe`。启用连接器并重新连接 MCP，应能发现 `computer_use` 和 `computer_use_reset`；使用截图还需客户端和模型都支持图片输入。[完整配置说明 →](docs/mcp.md#3-接入自己的-agent)

</details>

接着，让 Agent 看一眼你的桌面：

> 请使用 computer_use 列出正在运行的应用，并读取我指定的应用窗口。

接入 DeepAgent 时，将 `--extra mcp` 换成 `--extra agent`，再[配置模型](docs/deepagent.md)。也可以通过它的 CLI 直接交代任务。

<details>
<summary><strong>平台支持与运行要求</strong></summary>

| 平台 | 运行条件 |
| --- | --- |
| macOS | macOS 14.0+，Apple 芯片或 Intel；读取与控制应用需要辅助功能权限，截图需要屏幕录制权限。 |
| Windows | Windows 10 1903 / Build 18362+ 或 Windows 11，x64；需要 .NET Framework 4.8 或 4.8.1。 |
| Linux | glibc，x86_64 或 ARM64；需要 PyGObject、AT-SPI 2、图形会话的 D-Bus，以及 X11 / xkbcommon。截图与模拟键鼠需要 X11；Wayland 可读取应用的无障碍树并执行应用暴露的无障碍动作。 |

ComputerUseEngine / MCP 使用标准版 CPython 3.11–3.15，DeepAgent 使用 3.11–3.13。Linux 驱动还需要能加载 PyGObject 的系统 Python 3.11+。Debian 13 的 AT-SPI 已验证；Debian 12 自带版本可能在应用枚举时超时。预编译 wheel 须匹配操作系统、架构与 glibc 要求。详见[平台构建指南](docs/build-from-source.md)。

macOS、Windows 和 Linux X11 默认用带光晕的纸飞机标记 Agent 的操作位置。点击、按住、拖拽和滚动有独立反馈，文本输入可显示 I 形光标。系统光标保持原样。显示进程独立运行，驱动不等待绘制。启动驱动前设置 `COMPUTER_USE_POINTER=0` 可关闭显示。详见[光标状态与平台限制](docs/agent-pointer.md)和 [Linux 显示依赖](docs/build-from-source/linux.md)。

</details>

<details>
<summary><strong>运行完整 Python 示例</strong></summary>

完成上方安装后，保存为 `try_desktop.py`，运行 `uv run --python 3.12 --no-sync python try_desktop.py`。从打印的观察中选择应用和控件。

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

需要截图时使用 `app.read(view="both")`；MCP 会把文字、图片和动作回执交给 Agent。游戏与自绘画布可结合[截图坐标与全局输入](docs/mcp.md#4-接口使用参考)。

</details>

## 源码导览

MCP 和 DeepAgent 把 Agent 接到 ComputerUseEngine，Python 可以直接调用。原生驱动将操作送入 macOS、Windows 和 Linux。

![架构：外部 Agent 与 DeepAgent 经 MCP 调用 ComputerUseEngine，Python 应用直接调用 ComputerUseEngine，原生平台驱动操作桌面应用。](docs/assets/computer-use-engine-architecture.png)

<details>
<summary><strong>从哪个目录开始</strong></summary>

| 目录 | 内容 |
| :--- | :--- |
| [`computer_use_engine/`](computer_use_engine) | ComputerUseEngine：界面观察、目标解析与操作执行 |
| [`os_adapter/`](os_adapter) | 各平台的原生驱动与资源 |
| [`interface_adapter/mcp/`](interface_adapter/mcp) | MCP 工具、持久 Python 会话与结果交付 |
| [`computer_use_agent/`](computer_use_agent) | DeepAgent 组装、模型配置与 CLI |
| [`tests/`](tests) · [`scripts/`](scripts) | 验证、构建与平台准备 |

</details>

MCP 默认返回文字差异，减少重复上下文。在会话中调用 `computer.document("compile")`，可以了解如何发现、编写与验证可复用的应用方法。操作日志保存在 `~/.computer-use/logs`。

[构建与安装](docs/build-from-source.md) · [MCP 指南](docs/mcp.md) · [DeepAgent 指南](docs/deepagent.md) · [开发打包](PACKAGING.md)

## 特性树

- [ ] TODO：补充特性树。

## 参与贡献

欢迎通过 Issue 与 Pull Request 参与。提交前请确保：

1. 原生驱动改动附带可在本机编译通过的说明；
2. 引擎层改动不引入对任何智能体框架的依赖；
3. 新增行为有对应的单元测试或可复现的探针脚本。

项目约定见 [AGENTS.md](AGENTS.md)。

## 开源许可证

本项目基于 [Apache License 2.0](LICENSE) 开源。

本产品仅作为流程编排工具，不包含 AI 模型能力；用户在连接 AI 模型用于特定业务场景时，需自行承担欧盟 AI 法案等相关合规义务。
