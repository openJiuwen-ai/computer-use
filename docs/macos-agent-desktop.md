# 在同一台 Mac 上使用两台 Computer

现有的 `computer` 操作用户 A 的桌面。启用可选功能后，`agent_computer` 在另一标准账号 B 的独立图形桌面上操作。以下步骤只需一台 Mac，示例中 B 的短名称为 `cuaagent`。首次配置需要登录 B 并完成系统授权，之后可由 A 启停 B 的虚拟连接。

## 1. 在同一台 Mac 上准备两个账号

1. 在“系统设置 → 用户与群组”中创建标准用户 B。在“通用 → 共享 → 屏幕共享”中允许 B 连接。首次使用时，从这台 Mac 登录 B，完成账号初始化。记下 A 和 B 各自的短名称，可分别在终端执行 `id -un` 查看。[Apple 屏幕共享指南](https://support.apple.com/zh-cn/guide/mac-help/mh14066/13.0/mac/13.0)
2. A、B 分别安装本项目同一版本。A 安装 SDK，使用 MCP 或参考客户端时再安装相应 extra。B 的 Python 环境安装含配套原生驱动的 SDK。wheel 可以共用，两个账号均需能读取各自运行的 Python 和驱动，且 B 使用随项目构建的 `Jiuwen CUA.app`。[构建与 wheel 安装](build-from-source.md)
3. 在 **B 的终端**激活已安装 SDK 的环境，运行 `computer-use-permissions --request`，按系统提示给 B 的 `Jiuwen CUA` 授予辅助功能及屏幕录制权限，再用 `computer-use-permissions` 检查状态。在屏幕共享创建的 B 桌面内，也可用 `computer-use-permissions --request-screen-capture` 让签名后的驱动向系统申请屏幕录制。重新连接驱动后，用 `app.read(view="image")` 检查能否取得 B 窗口的图像。

频繁更新驱动时，在 A 配置固定的 Apple Development 签名身份，用 `uv run --no-dev computer-use-build` 构建。部署前用上一版的签名身份规则验证新包，再把完整的 `Jiuwen CUA.app` 更新到 B 服务使用的位置。关闭旧 SDK 客户端，新建 `AgentComputer` 并调用 `start()`，用已知的 B 窗口复验截图。后台屏幕共享连接可以一直保留。[项目签名配置](build-from-source.md) · [Apple 的应用签名身份说明](https://developer.apple.com/documentation/technotes/tn3127-inside-code-signing-requirements/)

## 2. 在 B 安装常驻服务

仍在 B 的终端操作。将下面的 `user_a` 替换成 A 的短名称。登录服务使用此处 `python` 对应的解释器，安装后请保留该 Python 环境。

```sh
mkdir -p "$HOME/Library/LaunchAgents"
plist="$HOME/Library/LaunchAgents/org.openjiuwen.computer-use.isolated-endpoint.plist"
python -m computer_use.native.isolated_endpoint launch-agent-plist --allow-user user_a > "$plist"
launchctl bootstrap "gui/$(id -u)" "$plist"
launchctl print "gui/$(id -u)/org.openjiuwen.computer-use.isolated-endpoint"
```

B 每次图形登录时，macOS 会启动一个 SDK 服务。服务异常退出由 `launchd` 重新拉起，正常注销时结束。使用固定安装位置的 Python 环境和已签名的驱动。旧的手工测试服务曾在注销后占用按 UID 共用的 socket，把新登录的客户端送到已经结束的会话。新版把 socket 和锁放在每次登录各自的目录。迁移时，先确认没有客户端使用旧服务，再在 B 中结束对应进程。

## 3. 在 A 配置菜单栏连接器

在 A 安装独立的 `Desktop Connector.app`，运行一次 `DesktopConnector configure cuaagent`，在配置窗口把 B 的凭据保存到 A 的钥匙串。SDK 自动查找 `~/Applications` 和 `/Applications` 中的连接器。自定义位置可将 `COMPUTER_USE_DESKTOP_CONNECTOR` 设置为应用内可执行文件的绝对路径。菜单栏的「查看桌面」复用当前连接，「断开并退出」释放连接。[连接器构建、安装与控制接口](https://gitcode.com/xutuo/computer-use/blob/48290ab1b402aa49608a3f00b13c81071166bd99/os_adapter/macos/ScreenSharingConnector/README.md)

## 4. 从 A 使用 SDK、MCP 或 DeepAgent

在 MCP 参数中添加 `--agent-account cuaagent`，或在 DeepAgent 配置 `AgentConfig(agent_account="cuaagent")`，即可同时使用 `computer` 和 `agent_computer`。[MCP 配置](mcp.md)

```python
from computer_use import AgentComputer, Computer

def read_desktop(desktop):
    return desktop.read(view="tree").text

with Computer() as computer, AgentComputer("cuaagent") as agent_computer:
    agent_computer.start()
    print(read_desktop(agent_computer))
    # 需要读取用户当前桌面时，调用 read_desktop(computer)。
```

- **启动。** `start()` 请求独立连接器建立或复用 B 的虚拟连接，再等候 B 的 SDK 服务。服务入口和锁按账号 UID 及本次图形登录的审计会话 ID 区分。SDK 核对内核报告的 socket 对端、原生驱动握手和系统当前的 B 登录后返回。B 原生驱动执行点击、键盘输入和截图。
- **跨任务使用。** 每个 SDK 客户端拥有自己的驱动。退出 `with` 或调用 `close()` 只释放此客户端。多个 SDK 在同一个桌面共享鼠标和焦点，依赖连续焦点的多步任务由宿主串行安排。
- **重新登录。** B 注销会结束这次登录的服务和驱动。再次 `start()` 可从已注销状态登录 B 并接入新服务。锁屏导致旧驱动失效时，也在解锁后调用 `start()` 并重新取得 App 和元素。
- **显式断开。** `agent_computer.stop()` 或菜单栏的「断开并退出」关闭相应的屏幕共享连接，使用该连接的 SDK 随之失效。需要释放 B 桌面内存时，单独正常注销 B。
- **已有外部查看器。** 若已通过 Apple 屏幕共享登录 B，可显式设置 `COMPUTER_USE_DESKTOP_CONNECTOR=""` 直接接入 B 的服务。此时查看器管理连接，`stop()` 只释放当前 SDK 客户端。

## 双账号实机验收

冷登录和多客户端用例从 B 已正常注销、菜单栏连接器已断开开始。在 A 运行以下命令，选择一个尚不存在的输出目录。用例在同一个 B 编辑器中交错执行两个独立 SDK 进程的输入，核对三次真实保存和第二个驱动的身份。结束后可在菜单栏查看或断开连接。

```sh
python tests/manual/macos_isolated_login.py --account cuaagent --output /Users/Shared/cua-login-test-01
```

在 macOS 26.6.1 的最终版本实测中，从只有 A 登录到 B 原生驱动握手完成约 10 秒。两个独立 Python 进程使用同一 B 登录的不同驱动，测试编辑器收到了三次保存。第一个客户端关闭后，第二个用原驱动和原元素引用完成最后一次输入与保存。两个客户端都关闭后，菜单栏进程和连接 ID 保持一致。另一次测试强制终止 B 的 SDK 服务后，`launchd` 自动启动了新进程，A 上的 SDK 通过它读取了 B 的窗口树和截图。

在 B 的终端运行第一条命令，在 A 运行第二条。两个目录都使用本轮的新路径，B 创建的目录应允许 A 读取。按脚本提示，在 A 弹出的测试窗口持续输入数字 1。

```sh
python tests/manual/macos_isolated_desktop.py receiver /Users/Shared/cu-b-001
```

```sh
python tests/manual/macos_isolated_desktop.py verify --account cuaagent \
  --agent-evidence /Users/Shared/cu-b-001 --local-evidence "$HOME/cu-a-001"
```

脚本以 B 的编辑器实际收到的点击、替换后的文字与保存文件为证据，同时检查 A 的输入、焦点和剪贴板。[验收入口](../tests/manual/macos_isolated_desktop.py) · [完整设计与覆盖范围](design/macos-isolated-desktop.md)

要自动复验，可以在 A 的 `verify` 命令末尾加上 `--simulate-a-typing`。A 的测试应用仅在自己的窗口和编辑器持有焦点时，在应用进程内部派发数字 1 的按键。B 仍执行相同的真实 SDK 操作。输出中的 `aTypingMode` 用 `simulated` 标明应用内模拟，用 `physical` 标明默认的实体键盘验收。

浏览器可以用独立的页面事件核实结果。在 B 运行 `python tests/manual/macos_isolated_browser.py receiver /Users/Shared/b-browser-probe`，在 A 运行 `python tests/manual/macos_isolated_browser.py verify /Users/Shared/b-browser-probe --account cuaagent`。每次使用新的目录。测试页会记录菜单及拖放的接收对象、次数和最终状态。[浏览器验收脚本](../tests/manual/macos_isolated_browser.py)

### B 的拖放目标在操作中被遮挡

在 B 的 `receiver` 命令末尾加 `--cover-drop`，测试页会在拖动期间用另一个接收区盖住原目标。再加 `--pointer-drag` 可复验用 JavaScript 捕获鼠标、忽略 Escape 的控件。验收同时核对 SDK 的部分派发和清理回执、两个接收区的提交次数，以及页面实际收到的释放位置。

在同一台 Mac 的 Chrome 实测中，HTML5 和 JavaScript 两种遮挡场景的错误提交均为零。正常可见页面上的 HTML5 拖放从公开调用到返回约 0.80 秒，Chrome 将页面标为隐藏时约 5.73 秒。纯 JavaScript 控件上的正常拖放约 6.01 秒，其中包括等待浏览器处理已发出的移动。这项等待只用于 B 的 Chromium 网页元素拖放。[网页拖动准备](../os_adapter/macos/Sources/Control/IsolatedWebDrop.swift)

### 输入路线拆分后的复验

以下为同一台 Mac 上的接收端记录。基础三条路线使用签名驱动 `8977be03` 复验，窗口截图后关闭另用 `97f408fc` 复验。最终驱动 `bc17b94f` 在 A、B 两端完成签名及握手核对，并复验了浏览器全流程及写后读取。A 为物理控制台，B 为独立图形会话，Apple 屏幕共享查看窗口已关闭。[输入路线与模块边界](design/macos-input-routes.md)

| 验证 | 观测结果 |
| --- | --- |
| B 的元素点击、替换、保存 | 同一编辑器收到一次前台点击和一次保存，文件内容与标记完全相同。三次 SDK 调用各有一次派发尝试。最终驱动在 B 完成相同函数约 568 毫秒，A 约 1.67 秒。 |
| A 的元素点击、替换、保存 | 在确认原窗口为 key 且编辑器持有焦点后，使用与 B 相同的函数，实际收到一次编辑器点击和一次保存。点击走 `macos.windowDirected.v1`。再做两组新旧交错复验，四次都点中编辑器并保存正确，新版替换为 395、393 毫秒，旧版为 390、399 毫秒。另一次新版替换出现 2.74 秒长尾。初次运行在点击前记录到失焦，应用收到鼠标事件但编辑器没有收到，该轮未通过。 |
| A 的显式全局点击 | 从工作树默认 `Computer()` 调用 `click(target=field)`，A 编辑器记录一次前台单击。回执记录了 HID 派发和完整清理。 |
| 一页滚动 | 同一接收窗口中，内层列表高 158 点、窗口高 342 点、显示器高 1440 点。旧驱动三次都发 1440 点。新版的元素、窗口截图点、裸屏幕点分别产生 158、342、1440 点的单次滚轮事件。外层容器位置始终为零。 |
| 窗口和桌面截图 | 590 × 277 窗口截图的 Left 和 4096 × 1278 桌面截图的 Right，各对应 B 测试按钮的一次点击。 |
| A 的鼠标和应用内模拟键盘 | B 八次交替点击时，A 光标采样均保持原位。最终驱动并发测试中，B 从单击到保存约 475 毫秒。期间 A 收到 9 个由测试编辑器产生的按键，7 个与 B 的同步 SDK 调用重叠。A 保持焦点和原剪贴板。上一版本的实体键入结果见下节。 |
| Chrome 菜单和拖放 | 本地测试页独立记录 DOM 事件。最终驱动首次打开菜单用时 306 毫秒。第二次调用在 127 毫秒内确认已展开，回执为零派发，页面仍只展开一次。随后 Express 只被选择一次，拖放各有一次开始、放下和结束，原窗口也已关闭。五个 SDK 调用共 1.42 秒。 |
| Chrome 写后读取 | 同一页面在旧驱动上已记录一次放下与结束，但首次读取只显示拖动开始。最终驱动中，普通单击后可见 Express，拖动后开始、放下、结束均为一次。操作回执附带的自动观察、第一次显式 `app.read()` 和页面独立事件日志三方一致。可在浏览器验收命令中加 `--read-after click` 或 `--read-after drag` 复验。 |
| 截图后关闭原窗 | 初次在 B 对窗口截图后，系统的持续共享指示器会遮挡原窗口关闭按钮。B 采用单帧截图后，在同一客户端截图、滚动、关闭，AppKit 收到原窗口关闭通知，WindowServer 确认其从原位置消失。 |
| B 生命周期 | 关闭 SDK 客户端后再次连接复用授权。显式停止约 0.16 秒，重新启动约 1.22 秒，旧 App 引用失效，新客户端可读取 B 的应用目录。 |

使用相同 Python 环境和同一份 Rust 读扩展进行对照。单元及专项 Python 联跑通过 506 项，跳过 3 项，macOS 原生 Swift 测试通过 43 项。另跑 111 项 SDK 边界回归，重构前后及干净的 `dad5695b` 都是 84 项通过、同样的 27 项失败，逐项异常信息一致。全量回归收集仍有基线已有的 39 个错误。

### 独立桌面初版的实机结果

以下结果来自一台运行 macOS 26.6.1 的 Apple silicon Mac。

- **B 的前台操作。** 实测已取得辅助功能权限，SDK 读到了 B 的窗口无障碍树。对 B 的测试编辑器依次调用 `editor.click()`、`editor.type_text(marker, replace=True)` 和 `app.press_key("super+s")`。编辑器记录到一次前台单击和一次前台保存，保存文件的完整内容等于本轮生成的唯一标记。关闭 A 上的 Apple 查看窗口、仅由后台客户端保持连接后，在 B 的新编辑器中用另一标记重复以上操作，结果相同。另已在 B 的终端应用实测按键和文字输入。
- **A 的应用内模拟键入与 B 并发。** 两个账号的测试应用在各自的真实图形会话中记录事件。B 的原生驱动完成了上述操作链，编辑器收到一次前台单击和一次保存。在 B 收到单击到保存之间，A 的编辑器收到 7 个应用内模拟的数字 1 按键。A 窗口全程持有焦点，新增文字与收到的按键逐个吻合，A 的剪贴板未变化。
- **A 的鼠标和 B 的鼠标。** 关闭 Apple 查看窗口后，B 的两个按钮准确收到 8 次交替点击。A 同时采集了 524 个光标位置，相邻样本的最大间隔为 7.2 毫秒。在 A 硬件鼠标静止的 5 次点击期间，327 个样本的位置都没有变化。另外 3 次点击与 A 的硬件鼠标活动重叠，采样到的光标始终距对应 B 目标至少 319 点。[双鼠标复验脚本](../tests/manual/macos_isolated_cursor.py)
- **截图坐标点击。** 关闭 Apple 查看窗口后，SDK 从 B 的 590 × 277 窗口截图定位 Left 按钮，从 4096 × 1278 桌面截图定位 Right 按钮。用 `app.point(..., window=0)` 和 `agent_computer.point(...)` 分别绑定截图坐标，再调用 `agent_computer.click(target=...)`。B 的测试窗口在前台依次收到了各一次点击。
- **浏览器菜单和拖放。** 在 B 的 Chrome 158 中打开本地测试页面，通过 SDK 展开配送菜单、选择 Express，再把测试包裹拖到发货区。三次操作均首次成功。页面记录到一次选项变更、一次拖放开始和一次放下，接收区读到了预期的包裹标识，浏览器将交互事件标记为 `isTrusted=true`。
- **MCP。** 从 A 启动带 `--agent-account cuaagent` 的真实 stdio 服务，在同一次调用中取得两台 Computer 并读取 B 的应用目录。查看器关闭时，MCP 返回了 B 的窗口 PNG 和桌面 PNG，均带 `[agent_computer]` 标记。4096 × 1278 的桌面图作为 2048 × 639 的附件交付，从附件识别出的按钮位置 `(1046, 534)` 映射到原图 `(2092, 1068)`。一次 MCP 点击对应 B 测试窗口记录的一次前台 Left 点击。
- **B 的窗口截图和驱动更新。** 本机最初返回 `SCStreamErrorDomain -3801`。系统日志显示，原录屏授权只接受一个旧构建的代码哈希。在 B 的「录屏与系统录音」中移除该应用的旧条目，重新添加实际使用的签名包后，当前驱动成功取得 B 编辑器的窗口截图。随后用同一证书重新编译并替换驱动，新进程直接沿用了录屏授权。两个构建的 CDHash 分别以 `5367b7c2`、`c17bbd67` 开头，均返回了 540 × 312 的 PNG，OCR 在两张图中均读到了测试编辑器的文字 `River Map`。
- **实体键盘。** 用户在 A 的本地编辑器连续轻按数字 1。第一轮记录到约 139 毫秒的失焦，WindowServer 日志确认是 A 的另一自动化进程把 LibreOffice 置前后恢复。该轮未通过焦点检查。第二轮 A 收到 9 次实体按键，最后的文本正好为 9 个 1。B 从单击到保存约 451 毫秒，其间 A 收到 3 次按键，其中 2 次发生在 B 的同步 SDK 输入调用期间。A 保持焦点和原剪贴板，B 窗口收到一次前台单击、一次保存，文件内容与 B 输入的标记相同。
