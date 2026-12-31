# 用户在飞书输入时，允许 SDK 操作无冲突的后台控件

## 1. 背景与问题

用户在飞书回复消息，委托的电脑任务正准备点击备忘录的按钮。原有 `pause_on_user_input` 在调用工具之前检查整机空闲。在 experimental 的内置服务中，这项检查也让原本无需切换窗口的操作等待。Driver 选择具体动作时才知道，当前按钮到底能直接通过无障碍接口操作，还是必须准备窗口或使用指针。

## 2. 目标与非目标

保持全局输入权限与活动等待两个开关独立。第一步只在 macOS 内置桌面服务试用单次已观察元素点击。把确认条件放在 SDK 最终派发前，不能因为模型写了 `click()` 就认定不会影响前台。其他平台、脚本组合、键盘、粘贴、需要激活的路线继续走已有检测。网页自身的接管与恢复另行评审。

## 3. 业界调研

[Windows GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo) 描述当前会话的最近输入，单靠空闲时长无法判断输入落在哪个窗口。[macOS 的 AXUIElementPerformAction](https://developer.apple.com/documentation/applicationservices/1462091-axuielementperformaction) 对指定元素调用动作。Driver 还可以通过 [NSWorkspace.frontmostApplication](https://developer.apple.com/documentation/appkit/nsworkspace/frontmostapplication) 核对前台应用。一个解决操作对象，一个提供冲突证据。应用收到动作后仍可能自行展示窗口。

## 4. 方案设计

宿主保持原有工具，在内置 MCP 的默认输入模式下显式试用。新配置 `background_clicks` 默认关闭。它要求活动等待开启且显式全局输入关闭。

```python
config = AgentConfig(
    allow_global_input=False,
    pause_on_user_input=True,
    background_clicks=True,
)
```

模型照常在上一次观察的基础上引用元素编号。

```python
computer.app("备忘录").element(42).click()
```

```mermaid
flowchart TD
  A["桌面操作"] --> B{"用户活动且支持受限单步点击？"}
  B -->|否| C["原有观察或空闲检查"]
  B -->|是| D["内置 MCP 检查既有应用和元素"]
  D --> E["引擎选择实际命令"]
  E --> F{"原窗口仍在后台，直接 AXPress，无需准备？"}
  F -->|是| G["派发给 Driver 一次并返回证据"]
  F -->|否| H["禁止输入，等空闲并重新观察"]
```

| 目录 | 分工 |
|---|---|
| `computer_use_agent/` | 继续检查整机空闲，仅向协商成功的服务发送受限点击请求 |
| `interface_adapter/mcp/` | 从宿主元数据传递限制，校验已有句柄、桌面模式与窗口归属 |
| `computer_use_engine/interaction/write/` | 复核实际命令及后台证据，拒绝改走指针、菜单、窗口准备或全局输入 |

只有内置服务协商 `computer-use-background-click` v1 后才能试用。模型代码只确定能否进入检查。此路径直接解析已保留的应用和元素，支持示例的写法和 `app.element(42).click()`，不执行任意脚本。窗口目录必须明确显示同一应用实例、窗口和表面仍在后台。引擎再次核对当前焦点与原节点，限普通按钮、单选框和复选框已就绪的 `macos.axAction.AXPress`。菜单、窗口关闭、弹层、点击坐标、准备动作和改换接收者不适用。

没有可靠证据时不给原生输入，也不会自动换一条更有干扰的路线。若进入等待，仍按原逻辑每 0.5 秒检查一次，连续空闲 5 秒后重新观察，最长 60 秒。已派发或结果不明时保留原回执，不重放。

## 5. 初步实验结果

在连续模拟键鼠活动下，内置服务声明能力且返回已尝试时，Agent 发出一次受限请求，无整机等待。拒绝路线的模拟回执触发等待，没有第二次派发。实启 MCP 子进程验证了受限请求无法执行普通赋值代码，正常请求仍能继续。

在 SDK 同步接口与实际会话线程间，模拟原生端确认后台按钮时收到一次命令。派发前将目标置前，原生端收到零次。窗口归属不符、需要准备、显式全局输入、改走指针及旧服务缺少能力声明均有回归用例。以上未操作真实窗口。实机需单独核对前台焦点、接收应用变化和输入回执，网页后台运行不能替代桌面点击验收。

## 6. 风险与回滚

窗口目录和实际系统调用之间仍有竞态。无障碍操作避免模拟真实鼠标键盘，不能禁止目标应用自行切换焦点。设回 `background_clicks=False` 恢复原等待路径，不调整全局输入权限。
