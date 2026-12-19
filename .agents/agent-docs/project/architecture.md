# 项目架构

Computer Use 的四层分别负责任务决策、工具接入、跨平台执行和系统操作。项目自带的 DeepAgent 和外部 MCP Agent 都可以通过工具操作桌面。Python 程序也可以直接导入 `computer_use`，使用同一套 SDK。

## 一次桌面请求经过哪些组件

```mermaid
flowchart TD
    Host["应用或命令行"] --> Agent["参考 Agent · openJiuwen DeepAgent"]
    Agent -->|桌面工具| MCP["MCP 服务与 Python 工作进程"]
    External["外部 MCP 客户端"] --> MCP
    MCP --> SDK["Engine · computer_use SDK"]
    Python["Python 程序"] --> SDK
    SDK --> Port["NativePort · 系统后端接口"]
    Port --> Mac["macOS · Swift"]
    Port --> Win["Windows · C#"]
    Port --> Linux["Linux · Python"]
```

箭头表示桌面请求的调用方向。一次会话连接其中一个系统后端。观察和操作回执沿调用链返回，直接使用 Python 的调用方拿到 SDK 对象，MCP 客户端拿到工具响应中的文本、图像和回执。

## Agent、接入层和引擎的职责

| 组件 | 负责什么 | 从哪里读源码 |
| --- | --- | --- |
| 参考 Agent（`computer_use_agent/`） | `ComputerUseAgent` 组装模型、会话上下文与工具循环，通过 `invoke()`、`stream()` 或 CLI 接收任务。模型根据观察决定下一步并判断业务目标是否达成。启用 `route_task` 时，Agent 可以为整项任务选择已登记的 API、CLI 或 GUI 路径。 | [Agent 组装](../../../computer_use_agent/agent.py) · [工具与任务路由](../../../computer_use_agent/toolkit.py) · [CLI](../../../computer_use_agent/cli/main.py) |
| MCP 接入（`interface_adapter/mcp/`） | 服务端公布 `computer_use` 和 `computer_use_reset`，处理请求、取消与重置。工作进程向工具代码提供 `computer`，在连续调用间保留 Python 变量。接入层把 SDK 产生的观察、截图和回执组织成模型实际收到的工具响应。 | [工具端点](../../../interface_adapter/mcp/server.py) · [执行会话](../../../interface_adapter/mcp/session.py) · [工作进程运行时](../../../interface_adapter/mcp/runtime.py) |
| Engine（`computer_use_engine/`，导入名 `computer_use`） | 提供同步的 `Computer`、`App`、`Element`。会话持有已公布的窗口、元素和截图点的绑定。读取管线决定采集范围、编号和交付内容。写入管线为**本次具体操作**解析原目标，根据平台事实选择机制，在预算内恢复并累积派发、确认和清理进度。 | [公开 API](../../../computer_use_engine/__init__.pyi) · [会话控制器](../../../computer_use_engine/interaction/controller.py) · [请求分流](../../../computer_use_engine/interaction/pipeline.py) |

Windows 的 MCP 默认使用主桌面。以 `computer-use-mcp --desktop isolated` 启动时，工作进程、SDK 和原生驱动都在 Windows 子会话内运行，键鼠焦点和截图也属于该会话。[MCP 启动参数](../../../interface_adapter/mcp/server.py) · [子会话入口](../../../interface_adapter/mcp/isolated.py)

SDK 的同步执行器负责把公开调用接入内部事件循环。MCP 会话保留的 Python 变量引用 SDK 对象，这些对象的有效范围由引擎和驱动会话决定。排查断连后引用失效时，先查原连接及会话绑定。[同步执行器](../../../computer_use_engine/client/execution.py) · [会话绑定](../../../computer_use_engine/session/bindings.py)

引擎中，无障碍树压缩、编号投影、文本呈现与差量由跨平台的 Rust 阅读组件处理。登记、准入和验证可复用程序的代码位于 `computer_use_engine/programs/`。构建和准备系统驱动的开发命令位于仓库根目录的 `scripts/`。[无障碍阅读组件](../../../computer_use_engine/interaction/read/accessibility/src/lib.rs) · [程序准入](../../../computer_use_engine/programs/admission.py) · [驱动构建](../../../scripts/native.py)

## 三个系统后端的职责

Engine 经 `NativePort` 请求窗口与控件事实、截图和输入。后端持有原生对象，核对所选机制的实际接收者，在同一原生执行边界完成最终检查和派发，报告已发生的准备、输入及清理。各平台负责以下系统事实。[端口合同](../../../computer_use_engine/native/port.py) · [连接与驱动生命周期](../../../computer_use_engine/native/connection.py)

| 后端 | 负责采集和执行的系统事实 | 实现与机制说明 |
| --- | --- | --- |
| macOS（Swift） | 通过 Accessibility（AX）读取和操作原控件，关联原生窗口与截图。定向输入负责目标窗口、活动态、接收者和窗口层序。显式 `Computer` 全局输入按目标类型准备窗口或使用桌面坐标，键盘事件进入系统当前焦点。 | [驱动入口](../../../os_adapter/macos/Sources/Runtime/Driver.swift) · [定向输入与前台](modules/addressed-input.md) |
| Windows（C#） | 通过 UI Automation（UIA）读取元素、调用控件声明的动作。Win32 提供窗口句柄（HWND）、布局、命中及键鼠输入，捕获工作进程采集窗口图像。UIA 动作和物理鼠标点击各自核实所需条件。 | [驱动入口](../../../os_adapter/windows/Sources/Runtime/Driver.cs) · [窗口捕获](../../../os_adapter/windows/Workers/Capture/Program.cs) · [UIA 与窗口命中](modules/automation-patterns.md) |
| Linux（Python） | 通过 PyGObject 调用 AT-SPI，读取应用树并执行控件提供的动作。桌面截图和模拟键鼠输入依赖 X11，指针和按键派发使用 XTEST。在 Wayland 会话仍可使用应用提供的 AT-SPI 能力。 | [后端组装](../../../os_adapter/linux/src/computer_use_linux/runtime/native_backend.py) · [AT-SPI 与桌面输入](modules/desktop-input.md) |

## 沿一次读取和点击定位问题

1. **`app.read()` 显示了什么。** 后端返回本次窗口范围内的原生事实，引擎把树和请求的截图交付给调用方，并保存编号与原对象的对应关系。后端已经读到控件而模型看不到时，沿编号、呈现和 MCP 输出逐层核对。[读取管线](../../../computer_use_engine/interaction/read/pipeline.py) · [观察与绑定](specs/observation.md)
2. **`app.element(ref).click()` 发给了谁。** 引擎用刚才的编号解析原控件、评估候选。后端按所选机制准备窗口或控件，在派发前核对当时的接收者。例如 Windows 的鼠标点击需要可用几何，仍能执行的 UIA Invoke 应继续参与选择。在公开入口统一要求几何会同时挡住这两条路线。[写入管线](../../../computer_use_engine/interaction/write/pipeline.py) · [Windows 原生回归](../../../tests/native/windows/IntentTests.cs)
3. **调用之后能确认什么。** 后端上报输入进度，引擎把操作回执与随后取得的观察分开交付。MCP 把这些事实传回 Agent，模型据此判断界面是否达到任务目标。如果按下已经送达，要沿原进度完成配对清理，保留效果未知的事实。[写后观察](../../../computer_use_engine/interaction/write/request/observation.py) · [MCP 回执](../../../interface_adapter/mcp/receipts.py) · [输入与恢复](specs/input.md)

[项目开发准则](INDEX.md) · [按源码模块定位](modules/INDEX.md) · [构建与验证](development/INDEX.md)
