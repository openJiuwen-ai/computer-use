# 按源码模块定位

从[组件架构图](../architecture.md)可以看到三种接入方式。下表按要修改的行为给出源码入口。

| 模块 | 负责的事实或副作用 | 首读与验证 |
| --- | --- | --- |
| 参考 Agent | 模型、任务级路由、上下文和工具循环 | [Agent 组装](../../../../computer_use_agent/agent.py) · [工具集](../../../../computer_use_agent/toolkit.py) |
| MCP 接入 | 运行工具代码，保留跨调用变量，将文本、图片和回执交付给模型 | [MCP 服务](../../../../interface_adapter/mcp/server.py) · [接入与运行时](integration.md) |
| 客户端和会话 | 公开同步对象、执行线程、窗口与元素的既有绑定 | [客户端](../../../../computer_use_engine/client/) · [会话](../../../../computer_use_engine/session/) · [窗口关闭绑定回归](../../../../tests/regression/background/test_window_close_binding.py) |
| 管线与查询 | 按明确合同组合阶段，在会话中选择对应请求 | [管线原语](../../../../computer_use_engine/pipeline/) · [会话路由](../../../../computer_use_engine/interaction/pipeline.py) · [组合检查](../../../../tests/unit_tests/test_interaction_composition.py) |
| 读取与呈现 | 取得应用范围、窗口、树和图像，向调用方公布编号和缺口 | [读取源码](../../../../computer_use_engine/interaction/read/) · [观察契约](../specs/observation.md) |
| 写入与恢复 | 绑定本次操作目标、评估路线、累积已执行事实并交付回执 | [写入源码](../../../../computer_use_engine/interaction/write/) · [输入契约](../specs/input.md) |
| 驱动端口与系统机制 | 连接与驱动代际、平台事实、最终收件和输入 | [端口](../../../../computer_use_engine/native/port.py) · [macOS](../../../../os_adapter/macos/Sources/) · [Windows](../../../../os_adapter/windows/Sources/) · [Linux](../../../../os_adapter/linux/src/) |
| 可复用程序 | 登记程序、判断准入、核对执行产物和验收证据 | [程序准入](../../../../computer_use_engine/programs/admission.py) · [程序执行](../../../../computer_use_engine/programs/pipeline.py) |
| 构建与测试 | Python 包、平台驱动、Rust 阅读组件、端口夹具和实机工作流 | [开发与验证](../development/INDEX.md) |

平台机制从具体行为进入。[macOS 定向输入、接收者与前台](addressed-input.md) · [Windows UI Automation 与窗口命中](automation-patterns.md) · [Linux AT-SPI 与桌面输入](desktop-input.md)

需要判断修改落在哪一层时，先查[故障定位手册](../troubleshooting/INDEX.md)里的最小对照，再查[公共契约](../specs/INDEX.md)。选择测试范围见[开发与验证](../development/INDEX.md)。

[返回项目手册](../INDEX.md)
