# HarmonyOS 手机后端

一台设备对应一个同步的 `Computer`。后端通过华为 HDC 连接已授权的 HarmonyOS 手机或本地模拟器，使用系统窗口服务、UITest 和输入工具。操作期间请把手机前台交给 Agent 独占。开发机和不同手机可以同时拥有各自的 `Computer`。

基础功能曾在官方 HarmonyOS 6.0.2（API 22）、7.0.0（API 26）ARM64 手机模拟器和一台 HarmonyOS 7.0 真机上验证。0.0.2 的新画面采集路径在 macOS 连接 7.0.0（API 26.0.1）ARM64 模拟器上验证。真机、其他系统版本及宿主需独立验证。

## 准备

需要 Python 3.11 或更新版本、同一源码版本的 Computer Use SDK 和 [HDC](https://developer.huawei.com/consumer/cn/doc/doccenter-capabilities/hdc/)。可以从 [DevEco Studio](https://developer.huawei.com/consumer/cn/download/deveco-studio) 获取工具。将包含 `hdc` 的目录加入 PATH，或向 `connect` 传入完整的 `hdc=` 路径。使用本地模拟器时先按[华为的模拟器说明](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-emulator-command-line/)下载并启动手机镜像。

使用真机时，先按[设备开发者模式说明](https://developer.huawei.com/consumer/cn/doc/harmonyOS-guides/ide-developer-mode/)开启调试，选择 USB 或下文的 Wi-Fi 连接，在手机上确认授权。解锁并保持屏幕亮起。连接已有应用只需系统调试能力，无需在手机上安装或签名配套 HAP。不同固件的调试权限和系统工具可能有差异。仍支持 Android 工具链的旧机型若只提供 ADB，可用[Android 适配包](../android/GUIDE.md)。

在仓库根目录运行以下命令。后续使用 `.venv` 内的 Python 或 `uv run --no-sync`，避免单独安装的适配包被重新同步移除。

```sh
uv sync --inexact
uv pip install --no-deps -e ./os_adapter/harmonyos
hdc list targets
export HDC_SERIAL='127.0.0.1:5555'  # 替换为上一步看到的设备连接键
.venv/bin/python -m computer_use_harmonyos "$HDC_SERIAL"
```

最后一条是只读检查。它不会启动应用或发送按键，输出只含状态、数量、像素尺寸和错误码。退出码 0 表示连接、应用目录、元素引用和截图都可用，2 表示仅部分可用，1 表示连接失败。传入 `--hdc /path/to/hdc` 可以指定工具路径。屏幕锁定、受保护页面和系统授权状态都会影响结果。

遇到连接问题时用 `hdc list targets -v` 核实设备在线，再运行 `hdc -t "$HDC_SERIAL" shell uitest help` 检查系统工具。首次聚焦时，如果切到输入法的设置或服务声明，由设备使用者完成选择后再继续。后端不会替使用者同意。

## 使用 Wi-Fi

让电脑和手机接入允许设备互访的可信局域网。按[华为 HDC 说明](https://developer.huawei.com/consumer/cn/doc/HarmonyOS-Guides/hdc/)在手机开发者选项打开无线调试，确认来自这台电脑的调试请求。请勿将调试端口映射到公网。

如果已经插线，先用 `hdc list targets -v` 找到目标手机的 USB 连接键。运行下列命令，适配器会从这台手机读取当前 WLAN IPv4 和调试端口，通过 TCP 连接并比较两条通道的开机标识。成功后把返回的 `endpoint` 作为 `HDC_SERIAL`，即可拔线。

```sh
.venv/bin/python -m computer_use_harmonyos --wifi '替换为 USB 连接键'
```

如果已经知道手机当前的地址和端口，可以直接指定。此方式也适用于系统不提供开机标识、调试端口或 `wlan0` 信息的设备。示例地址需要替换。

```sh
export HDC_SERIAL='192.168.1.8:34567'
.venv/bin/python -m computer_use_harmonyos --wifi "$HDC_SERIAL"
```

`--wifi` 只验证连接及 UITest，不读屏、不输入、不保持亮屏。直接调用 `harmony.connect("192.168.1.8:34567")` 也会按需运行 `hdc tconn`。后续使用同一个 `Computer`，所有设备命令都明确指向该地址。USB 同时在线时不会自动切到有线连接。

如果连接超时，检查当前 IP 和端口、网络是否隔离客户端，以及 VPN 是否影响到手机的路由。换网或重开无线调试后地址、端口可能变化。断线后用当前连接键新建 `Computer`，先观察屏幕确认上次操作的结果。关闭 `Computer` 释放 SDK 会话，HDC 连接仍可供本机其他工具使用。用 `hdc tconn "$HDC_SERIAL" -remove` 断开该 TCP 连接，使用完毕后在手机上关闭无线调试。

### 通过虚拟网络连接

使用 Tailscale 等虚拟网络时，直接指定手机的虚拟 IPv4 和无线调试端口。按 USB 连接键自动发现的地址来自 `wlan0`。手机显示在线后，还需验证系统调试服务能否通过虚拟网卡回到电脑。某台鸿蒙 7.0 真机上，应用流量和 HDC 服务使用不同的路由，需单独配置回程才能连接。SDK 不修改手机路由。中继网络的首次读屏可能较慢，详见[真机验证记录](../../docs/design/harmonyos-backend.md#本地验证记录)。

## 触摸轨迹

[通用触摸操作](../../docs/mobile-touch.md)支持精确滑动、惯性滑动、长按、折线和多指。`app.gesture()` 使用应用元素或图片像素，`phone.gesture()` 的裸坐标是屏幕物理像素。设备端通过 `uinput` 或临时 ARM64 UITest 扩展执行完整轨迹。7.x 的多指矩阵要求同一组触点同时按下和抬起。临时路径、库和回执由本次调用清理，不安装常驻应用。可用 `python native/build.py` 从源码重建取帧和触摸扩展。

## 连接和使用

通过项目 Agent 使用时，默认在一轮操作期间刷新亮屏手机的空闲计时。直接使用 Python 时，可用 `harmony.connect(serial, keep_awake=True)` 从第一次界面操作保持到 `close()`，建议配合 `with`。指定 `False` 始终关闭此功能。手机仍使用原来的休眠设置，需要用户自行解锁。

以下代码只读取设备状态，适合首次检查连接。截图与控件文本可能包含个人信息，使用真实设备时请自行选择是否交给模型。

```python
import os

from computer_use.devices import harmony_phone as harmony

with harmony.connect(os.environ["HDC_SERIAL"]) as phone:
    phone.list_apps()
    screen = phone.read(view="both")
    print(len(screen.screenshot or b""))
```

在 Python 或项目 Agent 的 `computer_use` 工具中都可以使用相同的调用。在 MCP 中要确保服务进程使用的 Python 已安装适配包。若跨轮复用，在首轮显式指定连接键建立 `phone`，后续复用变量，结束时调用 `phone.close()`。多设备场景下所有操作都使用对应的手机变量，包括图片提示里的 `computer`。下例需要先在测试模拟器上安装本包的测试表单。普通应用可直接用完整包名、唯一显示名或本次 `list_apps()` 返回的编号。

```python
import os

from computer_use.devices import harmony_phone as harmony

with harmony.connect(os.environ["HDC_SERIAL"]) as phone:
    form = phone.app("org.openjiuwen.harmonyfixture")
    form.read(full=True)
    first = form.element([{"identifier": "first"}])
    first.type_text("你好 HarmonyOS", replace=True)
    first.read_text()
    result = form.element("Save").click()
    print(result.status, result.observation_status)
    phone.read(view="tree")
    harmony.go_back(phone)
    harmony.show_home_screen(phone)
```

| 场景 | 语义 |
| --- | --- |
| 应用发现 | `phone.list_apps()` 枚举已安装包。系统也可能列出没有桌面入口的服务。优先按完整包名选择，应用编号只在本会话有效。 |
| 前台 | 创建 App 句柄不启动应用。App 读取、查找、输入按需将应用置前。操作完成后只读回，跨应用跳转时用 `phone.read()` 查看新前台。 |
| 观察 | `view="tree"` 读取焦点窗口，`"image"` 获取屏幕像素，`"both"` 同时请求二者。组件缺失时保留可用部分。使用 `full=True` 查看控件标识和物理坐标。 |
| 查找 | `app.element("文字")`、`app.element(编号)` 或带有 `name`、`role`、`identifier` 的路径。保留的引用始终指向原控件。 |
| 触摸 | 元素和截图点可单击、双击或滚动。支持 `app.drag(start, end)` 和 `phone.drag(start, end)`。滚动表示文档方向，`harmony.swipe(phone, "up")` 表示手指向上滑。 |
| 文字 | `type_text` 插入单行 Unicode 文本。元素支持 `replace=True`，空串用于清空。支持 `focus()`、`press_key("Return")` 等按键。部分字符或长文本可能由系统 UITest 通过剪贴板粘贴，可能覆盖手机剪贴板。 |
| 输入权限 | `connect(serial, allow_global_input=False)` 禁止直接设备输入，包括 `phone.gesture()` 和系统手势。`app.gesture()` 和其他 App、Element 操作仍可在手机前台执行。 |
| 范围 | 面向单屏、单前台。没有后台输入、遮挡推断、自动处理授权弹窗、桌面窗口选择或鼠标悬停。 |

`app.click(at=(x, y))` 使用该应用最近一次已交付的图片像素。`phone.point((x, y))` 保留设备图片上的点。控件树中 `(x, y, width, height)` 和直接传给 `phone.click(at=(x, y))` 的元组都使用设备物理像素。同窗口内内容可能变化，优先使用有明确身份的元素。

若按树中的位置换算图片点，按实际画面内容的宽高分别缩放两轴，扣除客户端添加的右侧和底部标尺。例如在一版 DSH 中，1280×2832 的屏幕交付为 972×2048，去掉标尺后的手机画面为 908×2010。手机点 (640, 566) 在图上约为 (454, 402)。不同客户端的边距和尺寸可能不同。

`dispatched` 记录系统已收到输入命令。业务结果应通过回读或下一次观察确认。激活、聚焦或全选后停下时，错误会保留已发生的准备动作。出现 `execution_unknown` 时先重新连接并观察，避免重复保存或提交。连接关闭后，重新获取应用、元素编号和截图。

## 获取画面

有些应用在收到系统截屏事件时会弹出分享面板。模拟器通过已授权设备上的 UITest 单次扩展读取系统显示帧，保留原始分辨率。扩展、画面和完成标记在本次 HDC 命令的临时文件中传递，命令退出时清理。没有常驻手机服务，无需安装 HAP。只读控件树不会发起取图。预览可复用交付的图片，只有订阅预览的宿主才需要额外刷新画面。

部分真机会拒绝加载未签名的 UITest 扩展。可选的[视频取帧模块](src/computer_use_harmonyos/mirror.py)使用 [HOScrcpy](https://gitcode.com/OpenHarmonyToolkitsPlaza/HOScrcpy/releases/tag/v1.0.17-beta) 的视频组件。准备 FFmpeg、此适配包的 `mirror` 依赖和官方 `hosScrcpy-1.0.20-beta.jar`，执行 `python os_adapter/harmonyos/native/install_mirror.py /path/to/hosScrcpy-1.0.20-beta.jar`。脚本校验发布摘要，只提取视频组件。主机在 `~/.local/share/computer-use/harmonyos` 查找该文件，也可通过 `CUA_HARMONYOS_MIRROR` 指定完整路径。

具备对应系统库和本机工具时，适配器通过 HDC 临时加载厂商视频组件并转发本地视频流，使用 FFmpeg 在内存里解码。它复用手机原有的前台操作管线。收起预览或结束会话时关闭视频流和端口转发。没有订阅时，单独的带图请求只在取图期间使用视频流。USB 接入和设备探测不会自动读屏。固件、设备策略、受保护窗口、其他投屏会影响可用性。视频不可用时仍可尝试单次扩展。

安装包附带 ARM64 扩展。它依赖 UITest 的扩展入口和系统显示服务的 C++ 接口，设备版本差异可能导致取图失败。系统权限及隐私保护仍由设备决定。请求 `both` 时保留成功读取的部分，单独请求 `image` 时报告错误。后端不会自动改用引发截屏通知的命令。若确需旧设备的兼容模式，可在启动 Python 进程前显式设置 `CUA_HARMONYOS_CAPTURE=screenCap`。这会让 SDK 带图请求触发应用可感知的系统截屏。预览不会使用该兼容路径。

开发者可使用 DevEco Studio 的原生 SDK 重建[扩展](native/frame.cpp)。在仓库根目录设置 `DEVECO_SDK_HOME` 指向 Studio 的 `sdk` 目录后运行 `python os_adapter/harmonyos/native/build.py`。精简版 macOS SDK 若仅保留 sysroot，还需要 Xcode 的 Clang 以及 LLD 或 Rust 工具链中的 rust-lld。重建后重新打包适配器和宿主插件。

## 连续操作

同一轮任务复用一个 `phone`。支持交互式 HDC 的 POSIX 主机会保留该设备的命令通道。后端按需读取前台页面和目标控件，使用系统工具完成单击、按键和文字输入，无需在手机上部署常驻服务。交互通道或 ArkUI 信息不可用时，保留普通 HDC 命令和 UITest 路径。

每次应用操作仍会尝试返回新观察。需要核对结果时可以直接读 `result.observation`。动画、输入法首次展开、应用启动或跳转可能晚于首次回读，必要时再用 `app.read()` 观察。复用同一控件句柄仍会在派发前核对真实目标。

非 ASCII 或较长文本的输入可能覆盖系统剪贴板。短文本在受支持的通道中以数据传输，其他情况用临时文件。调试接口可能返回包含敏感内容的应用状态，后端不把原始调试输出或输入正文写入命令诊断。只连接获授权的专用设备。

## 验证

```sh
.venv/bin/python -m pytest -q -o addopts= os_adapter/harmonyos/tests
```

未设置下列两个变量时，设备用例自动跳过。普通测试涵盖 SDK 句柄、设备作用域、控件身份、命令行和回执。POSIX 环境另有 shell 脚本回归，装有项目 MCP 依赖时还会启动独立 MCP 进程测试图片交付。

设备测试只在专用本地模拟器上运行，会安装并卸载本包无权限的临时表单、改变前台和输入法状态。不要指向日用手机。先完成模拟器输入法的首次设置。编译表单才需要 DevEco Studio 构建工具。Mac 上将 `DEVECO_HOME` 设为应用包内的 `Contents` 目录。可选设置 `CUA_HARMONYOS_TEST_PEER_SERIAL` 指向第二台专用本地模拟器，验证两个会话的目标隔离。

```sh
export DEVECO_HOME="/Applications/DevEco-Studio.app/Contents"
export CUA_HARMONYOS_TEST_SERIAL="$HDC_SERIAL"
export CUA_HARMONYOS_TEST_HAP="$(mktemp -d)/fixture.hap"
.venv/bin/python os_adapter/harmonyos/tests/fixture/build.py "$CUA_HARMONYOS_TEST_HAP"
.venv/bin/python -m pytest -q -o addopts= os_adapter/harmonyos/tests/test_harmonyos_emulator.py
```

在支持窗口调试的 7.0.0 模拟器上，用下列命令复测连续 8 次查找、点击和回读。每次都校验实际计数，最后独立再读一次。计时不含建连、启动表单和安装卸载。

```sh
.venv/bin/python -m pytest -q -o addopts= --log-cli-level=INFO os_adapter/harmonyos/tests/test_harmonyos_emulator.py -k eight_foreground_taps
```

实现边界和验证记录见[后端设计说明](../../docs/design/harmonyos-backend.md)。
