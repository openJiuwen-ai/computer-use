# iOS 手机后端

在 Mac 上使用 Appium XCUITest 控制独占的 iPhone 或模拟器。每台设备是一个独立的同步 `Computer`，所有手机读写均在前台完成。适配包使用同一工作树中的 SDK 内部接口，开发时一起安装。

## 准备

1. 安装并启动 Xcode，准备一台已启动、解锁的 iPhone 模拟器。用 `xcrun simctl list devices booted` 取得 UDID。
2. 安装 [Appium 和 XCUITest 驱动](https://appium.github.io/appium-xcuitest-driver/latest/installation/)。已有服务时可直接使用。新环境可运行以下命令。

```sh
npm install -g appium
appium driver install xcuitest
appium --address 127.0.0.1 --port 4723
```

3. 在另一个终端进入仓库根目录，安装当前 SDK 和手机端包。使用 `uv run --no-sync` 或直接使用 `.venv/bin/python`，避免再次同步时移除单独安装的适配包。

```sh
uv sync --extra mcp
uv pip install -e ./os_adapter/ios
.venv/bin/pytest -o addopts= os_adapter/ios/tests
```

## 使用

设置环境变量 `IOS_UDID` 后运行以下示例。MCP 中可在 `computer_use` 的 Python 代码里直接导入同一适配包。保留 `phone` 和 `app` 变量，任务结束时关闭手机会话。

```python
import os

import computer_use_ios as ios

with ios.connect(os.environ["IOS_UDID"]) as phone:
    app = phone.app("com.apple.MobileAddressBook")
    app.read()
    print(app.element([{"role": "button", "name": "Add"}]).click().status)
    app.read(view="both")
```

例子中的按钮名适用于英文界面。也可以用 `phone.list_apps()` 取得应用编号，或使用屏幕上返回的元素编号，例如 `app.element(17)`。应用句柄按需启动或激活应用。已绑定的控件保留原应用实例、XCTest 元素和可识别的列表记录身份。输入回执中的 `dispatched` 表示已派发，写后界面和业务效果须分别确认。

| 需要 | 调用 |
| --- | --- |
| 读取前台或指定应用 | `phone.read()`、`app.read(view="both")`，也可选 `"tree"` 或 `"image"`，`full=True` 附带逻辑坐标 |
| 查看或操作控件 | `element.read()`、`read_text()`、`click()`、`type_text(text, replace=True)`、`scroll("down")` |
| 输入到当前编辑器 | `app.type_text(text)`、`phone.press_key("Return")`，也支持 Tab、空格、退格和普通单字符 |
| 轻点、滚动、拖动 | `phone.click(at=(x, y))` 使用屏幕逻辑点，`phone.scroll("down", at=(x, y))`，`phone.drag(start, end)` |
| 使用所见截图 | `app.click(at=(x, y))` 或 `phone.click(target=phone.point((x, y)))` 使用相应实例实际收到的图像像素，含 MCP 缩放 |
| 系统手势 | `ios.show_home_screen(phone)`、`ios.swipe(phone, "left")`。滑动方向指手指移动方向 |

`connect` 默认连接 `http://127.0.0.1:4723`，可通过 `server_url` 指定地址。驱动启动参数通过扁平的 `capabilities` 传入。真机需要[设备准备和 WDA 签名](https://appium.github.io/appium-xcuitest-driver/latest/getting-started/device-setup/)，本轮仅实测模拟器。

## 触摸轨迹

[通用触摸操作](../../docs/mobile-touch.md)支持在同一次调用中编排长按、折线、停顿和多指输入。App 截图点按交付的图片像素解释，`phone.gesture()` 的裸坐标是屏幕逻辑点。请使用本版配套的 WDA。交叠触点应同时按下，延后移动的手指先用 `hold()` 停留。连续接触组之间的短间隔可能因 XCTest 调度变长。

惯性滑动时，滚轮的无障碍值可能暂时不变。配套 WDA 可在抬手后的首次观察中临时取帧，仅比较触点附近的画面。这些采样帧只在设备内存中处理，不落盘、不回传。采样不可用时继续通过无障碍信息观察。若结果仍提示运动，先复读再决定下一步。详见[滚轮实验](../../docs/design/mobile-touch.md)。

## 定向点击和输入

在本机使用 Appium 时，适配器从 `APPIUM_HOME` 下寻找 WebDriverAgent 源码，默认目录为 `~/.appium`。如果服务使用独立安装目录，请让 SDK 进程使用相同的 `APPIUM_HOME`，或传入 `capabilities={"appium:bootstrapPath": "/path/to/appium-webdriveragent"}`。也可从已有 `appium:derivedDataPath` 中 Xcode 记录的项目路径定位源码。

首次连接时，适配器在 `~/Library/Caches/computer-use/ios/wda/` 下准备每台设备的项目副本，由 Appium 使用 Xcode 构建。原安装和原 DerivedData 保留。已验证 WDA 17.2.3。远程或预装的 WDA 由宿主管理。将 [原生扩展目录](src/computer_use_ios/native/) 下的全部 `*.h` 文件放入 WDA 项目副本的 `WebDriverAgentLib` 目录，在该目录应用 [receiver.patch](src/computer_use_ios/native/receiver.patch)（`patch -p1 -F0`）后构建。缺少接收者检查时，定向操作返回 `input_unavailable`，读屏和显式坐标操作仍可用。

普通本地模拟器第一次成功建会话后会保留一份构建产物。重连或接入另一台同版本模拟器时，适配器验证源码、适配补丁、Xcode、架构、运行时和产物摘要，拷贝到该设备自己的 DerivedData 并使用 [Appium 的预构建模式](https://appium.github.io/appium-xcuitest-driver/latest/reference/capabilities/)。此模式关闭 `useSimpleBuildTest` 和 `prebuildWDA`，避免重复构建。真机、自定义签名和外部管理的驱动不参与共享。

- **指定控件。** 点击前用原生命中结果核对控件及其内部视图。输入前按需点入。只有刚点入且焦点尚未到达时才短暂等待，随后逐次核对清空、删除和键入的接收者。焦点持续偏离时停止输入，回执保留取焦或清空已经发生的事实。
- **当前编辑器。** 已打开自绘富文本编辑器时可用 `app.type_text(text)`。WDA 在派发处核对前台进程，使用当前焦点。若应用没有暴露焦点元素，需确认可操作的屏幕键盘属于该进程。指定元素输入失败时不会转发给当前键盘。
- **滚轮和内容缩放。** 内联时间滚轮按当前列和选中行核对接收者。另一个按钮明确声明同一点击点时停止定向点击，不替用户选择别的点。虚拟控件树丢失屏幕缩放时，只有嵌套内容根和应用边界共同确认比例，才同步修正控件几何和点击点。
- **读回。** 默认树和查找在新快照上筛选候选。完整视图仍可用 `app.read(full=True)`。首次写后观察时，若 XCTest 在派发时跳过了应用空闲检查，则在原有动画等待预算内补上。空树可在原调用中短暂重读。写入、启动或激活后，若只读到应用名也会短暂重读。应用切换或观察失败不改变已派发的回执。SDK 不会替调用者关闭弹窗。

使用已启动的专用模拟器和本地 Appium 运行回归测试。测试会安装临时 UIKit 应用并在完成后卸载。

```sh
CUA_IOS_TEST_UDID="$IOS_UDID" .venv/bin/pytest -o addopts= os_adapter/ios/tests
```

[编辑器专项用例](tests/test_editors_simulator.py) 需要独立的可丢弃模拟器，会修改测试数据。按文件开头的说明准备三个编辑器后设置 `CUA_IOS_EDITORS_UDID`。使用另一台尚未打开过新建联系人表单的英文模拟器设置 `CUA_IOS_CONTACTS_UDID`。日历展开的时间滚轮和 Flow 空白账单分别设置 `CUA_IOS_PICKER_UDID` 和 `CUA_IOS_FLOW_FORM_UDID`，按各自要求单独准备初始界面。设置 `CUA_IOS_REMINDERS_UDID` 前，在独立英文副本中打开短列表 Benchmark Tasks，退出提醒事项进程。该用例会新建两条带随机标识的提醒，只选择并删除这两条。未设置相应变量时跳过该组。

## 边界

- 本机同一用户下的手机适配包按 UDID 加锁。请分配专用设备，其他 Appium 客户端和人工触摸不受该锁约束。不同设备各自持有 WDA 端口和会话。
- `allow_global_input=False` 禁止直接设备输入，包括 `phone.gesture()` 和系统手势。`app.gesture()` 和其他 App、Element 操作仍可在手机前台执行。操作打开新 App 时，自动读回不会切回旧 App。通过 `phone.read()` 观察新界面和系统弹窗。
- 配套 WDA 检查锁屏状态。请在长任务中保持设备解锁。适配器不更改自动锁定设置、不模拟额外点击保亮，也不保证真实 iPhone 在其他应用前台时持续亮屏。
- 树视图是当前可见控件的带编号列表。单个控件可用路径或编号选择。树缺失时使用 `view="both"` 保留截图。未提供后台执行、桌面窗口管理、键盘组合键、剪贴板粘贴或持续按住的拖动。MCP 的通用图片提示可能写作 `computer`，请使用产生图片的实际变量。
- 断线或派发结果不确定时不自动重试写入。重连后重新观察设备，旧元素和截图点不能跨会话传递。

[架构、实测环境和 OS-Omni 验证](../../docs/design/ios-backend.md)
