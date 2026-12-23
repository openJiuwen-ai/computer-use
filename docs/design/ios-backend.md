# iOS 手机后端

首版面向交给 Agent 独占使用的单屏 iPhone。每台手机对 Agent 都是一个 `Computer`，与 Mac 和其他设备分别持有自己的会话。手机后端把指定的 App 带到最前端，直接在当前屏幕读写。实现位于 [os_adapter/ios](../../os_adapter/ios/GUIDE.md)，首轮实测使用 iOS 模拟器。

## 手机后端操作管线中的统一前台模块

手机后端在 Mac 上按 UDID 取得本机用户范围的文件锁，再建立 Appium 会话。同一台手机同时只服务一个 SDK 会话，第二个连接会收到设备占用错误。关闭、建立失败或异常退役时清理资源。各 UDID 拥有独立的会话和端口。该锁只协调同一用户的 iOS 适配包，外部 Appium 程序或人手操作仍可能干扰设备。

`os_adapter/ios/` 的操作管线从 App 或 Element 的绑定取得目标应用，在读写前调用统一的 `Foreground` 模块。模块只负责让目标 App 处于前台。已经在前台就继续，否则激活已运行的目标，或按本次 App 调用的启动语义打开它。后续直接在当前界面读取、轻点或输入。旧元素仍绑定原应用实例。

| 操作 | 手机后端行为 |
| --- | --- |
| `phone.app(bundle_id)`，然后显式读取或操作该 App | 创建句柄时不动手机，实际读写时才按需置前。对同一前台 App 连续操作时，激活次数为零。 |
| `phone.read()`、设备截图上的点、Home 或滑动 | 直接读取或操作眼前的屏幕。主屏、系统面板和权限提示都是可操作的当前界面，树缺失时仍可读屏幕图。 |
| 操作后自动读回 | 观察操作自然到达的界面。原 App 已离开前台时，其范围内的观察记录为缺口，设备级读屏可取得新界面。 |

同一 App 内以屏幕当前显示的页面为操作范围。比如表单弹出确认框后，直接点可见的“确认”，随后继续操作表单。页面切换、弹层和软键盘都按可见内容处理，省去桌面式窗口枚举、排序和遮挡恢复。

跨 App 跳转按屏幕实际结果继续。例如订单 App 的“查看地图”打开地图 App，点击回执归订单，手机停在地图。`phone.read()` 读地图，下次显式操作订单 App 时才置前订单。[Foreground](../../os_adapter/ios/src/computer_use_ios/foreground.py) 的 `ensure` 负责定向操作，`check_current` 只核对应用和进程。两者由 [IOSPipeline](../../os_adapter/ios/src/computer_use_ios/pipeline.py) 分别用于显式操作和写后观察。

Agent 沿用公共 SDK 的 `app.read()`、`click()` 和 `type_text()`。设备占用和前台准备都由手机后端实现。现有 `allow_foreground` 用于 Windows 的读取准备。[公共读取入口](../../computer_use_engine/client/computer.py) · [读取请求](../../computer_use_engine/interaction/agent/requests.py)

## 一个 Computer 表示一个设备

手机适配包提供 `ios.connect(udid) -> Computer`。它为指定 UDID 装配设备端口，复用现有 `native_computer(port)` 构造标准 `Computer` 实例。装配时只为这一实例挂接手机管线，沿用原执行线程、会话控制器、公开请求和 MCP 观察交付。示例中的两个应用是假设的测试夹具。[装配函数](../../computer_use_engine/client/factory.py) · [手机入口](../../os_adapter/ios/src/computer_use_ios/__init__.py)

```python
from computer_use import Computer
import computer_use_ios as ios

with Computer() as mac, ios.connect(udid="<UDID>") as phone:
    source = mac.app("org.openjiuwen.DesktopFixture")
    source.read(view="tree")
    title = source.element("交接标题").read_text().text

    app = phone.app("org.openjiuwen.FormFixture")
    app.read(view="both")
    app.element("标题").type_text(title)
    receipt = app.element("保存").click()
    print(receipt.status)
    app.read(view="tree")
```

示例里跨设备传递的是普通字符串。应用、元素、截图点、操作回执各自归属原会话。两台设备都可能返回元素编号 12，裸编号只在相应实例的观察范围内解释。带绑定的目标若传给另一个 `Computer`，现有 `as_target()` 可在派发前发现会话不符。关闭一个实例或手机断线只结束相应资源，另一台设备的绑定仍可使用。[目标归属检查](../../computer_use_engine/client/targets.py) · [会话资源所有权](../../computer_use_engine/client/execution.py)

在现有 MCP 的 Python 环境中导入 `computer_use_ios` 并保留 `phone`。多设备脚本须在产生截图的实例上调用 `point()`。通用图片提示中的 `computer`、`desktop`、`window` 来自公共展示层，手机截图仍使用手机实例的坐标映射。手机后端不修改公共展示层。[MCP 装配点](../../interface_adapter/mcp/runtime.py) · [截图提示](../../computer_use_engine/client/images.py)

## iOS 系统界面和设备动作

仓库里 Windows 的开始菜单有两种用途。调用方可把开始菜单中的准确显示名传给 `computer.app(...)`，驱动通过 `shell:AppsFolder` 解析启动项。前台恢复机制另用 `NativeStartMenu` 判断弹出的菜单是否属于这次准备。[Windows 应用启动](../mcp.md) · [启动项解析](../../os_adapter/windows/Sources/Windowing/NativeApplicationShell.cs) · [开始菜单归属](../../os_adapter/windows/Sources/Control/NativeStartMenu.cs)

| Agent 的意图 | iOS 后端的设计 |
| --- | --- |
| 打开或切换到已知应用 | `phone.app(bundle_id).read()` 进入定向读取。已知 bundle ID 可以直接解析。发现应用时，真机可用 Appium 的 `mobile: listApps`，模拟器可用 `simctl listapps`。[Appium 应用命令](https://appium.github.io/appium-xcuitest-driver/latest/reference/execute-methods/#mobile-listapps) |
| 回到主屏幕 | Home 是设备按钮。iOS 后端可用 `mobile: pressButton` 的 `home` 或 XCTest 的 `XCUIDevice.shared.press(.home)`。分别记录按钮派发和主屏界面确认，后者需结合实际画面或主屏图标判断。键盘 `press_key("Home")` 保留文本导航语义。[Apple 设备按钮](https://developer.apple.com/documentation/xcuiautomation/xcuidevice/button) · [Appium 设备按键](https://appium.github.io/appium-xcuitest-driver/latest/reference/execute-methods/#mobile-pressbutton) |
| 浏览主屏或 App 资源库 | iOS 后端提供按手指方向的单指滑动。搜索框、结果和图标沿用读取、文本输入和点击，系统树缺失时可用设备截图选点。[Apple App 资源库](https://support.apple.com/zh-cn/guide/iphone/iph87abad19a/ios) |
| 操作 App 切换器、控制中心、通知中心或权限弹窗 | 面板可见时通过当前屏幕观察和选择。主动打开面板所需的边缘手势、停顿与机型差异单独验收。应用内返回用当前导航栏按钮或该页面支持的返回手势。[Apple App 切换器](https://support.apple.com/zh-cn/118408) · [Apple 控制中心](https://support.apple.com/zh-cn/108330) · [Apple UI 中断](https://developer.apple.com/documentation/xctest/handling-ui-interruptions) |

Home 和单指滑动由手机适配包提供专属入口 `ios.show_home_screen(phone)` 和 `ios.swipe(phone, "left")`。两者复用公开的设备输入请求和已有 `action` 意图，手机后端负责解释动作并执行。

## Mac 宿主与 iOS 驱动

```mermaid
flowchart LR
    A["Agent / Python / MCP"] --> M["mac · Computer"]
    M --> N["macOS 后端"]
    A --> P["phone · Computer"]
    P --> S["SessionController / IOSPipeline"]
    S --> I["按 UDID 独占的手机会话"]
    subgraph IOS["os_adapter/ios"]
        I --> R["解析本次操作目标"]
        R -->|指定 App 或元素| F["按需置前目标 App"]
        F --> W["读取或操作当前屏幕"]
        R -->|设备操作或写后读回| W
    end
    F --> X["Appium XCUITest Driver"]
    W --> X
    X --> D["指定设备上的 WebDriverAgent / XCTest"]
```

已复用 Appium XCUITest Driver 管理 WebDriverAgent（WDA）的构建、启动和真机端口转发。Appium 服务绑定 Mac 回环地址，WDA 在指定设备的 UI 测试会话内查询元素、截图和派发手势。真机需要完成配对信任、适用版本的开发者模式、UI 自动化设置，以及 WDA Runner 的开发签名与描述文件。配置时由宿主准备 Xcode 和 Appium，真机签名链路仍需实测。[WebDriverAgent](https://github.com/appium/WebDriverAgent) · [Appium 设备准备](https://appium.github.io/appium-xcuitest-driver/latest/getting-started/device-setup/) · [Apple 真机签名](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices)

同一 Mac 可以复用 Appium 服务，每台 iOS 设备使用自己的 UDID、Appium 会话及宿主 WDA 端口。并发构建时分别指定 Derived Data 目录。手机后端按所有者回收会话与转发端口，关闭其中一台手机后其他设备可继续执行。[Appium 多设备会话](https://appium.github.io/appium.io/docs/en/advanced-concepts/parallel-tests/)

按 bundle ID 查状态、激活运行中的应用和启动新实例要分别处理。Apple 的 `activate()` 在应用未运行时会启动它，Appium 的 `mobile: activateApp` 对未运行的应用会报错。桥接层按实际调用报告影响。Appium 会话使用 `noReset=true`、`autoLaunch=false`、`forceAppLaunch=false`、`shouldTerminateApp=false`，关闭自动接受或关闭弹窗的选项。可观察的弹窗按钮交给模型判断。Appium 还可能调整键盘偏好，须在设备验收时核对并记录。[Apple 激活语义](https://developer.apple.com/documentation/xcuiautomation/xcuiapplication/activate%28%29) · [Appium 应用命令](https://appium.github.io/appium-xcuitest-driver/latest/reference/execute-methods/#mobile-activateapp) · [Appium 会话参数](https://appium.github.io/appium-xcuitest-driver/latest/reference/capabilities/) · [键盘设置影响](https://appium.github.io/appium-xcuitest-driver/latest/getting-started/device-setup/#automatic-adjustments)

## 观察与执行的接入边界

桌面 v6 目录、Rust 读引擎和握手包含桌面协调语义。iOS 的 `Device` 直接对接 XCUITest，手机管线复用 SDK 的 `AgentDispatch`、应用引用、观察发布、截图交付和动作回执。省去桌面驱动握手、窗口目录和遮挡判断。平台包依赖 SDK 的内部装配接口，升级时须结合相应 SDK 源码验证。[设备端口](../../os_adapter/ios/src/computer_use_ios/device.py) · [桌面目录](../../computer_use_engine/protocol/directory.py) · [公共请求派发](../../computer_use_engine/interaction/agent/pipeline.py)

普通 `click()` 在 iPhone 上对应一次单指轻点。`type_text()` 向原编辑器输入文字。XCTest 需要元素或其后代持有键盘焦点，文字机制在这次调用内按需点入编辑器。无指定目标的输入使用当前应用的键盘接收者。[Apple 元素手势](https://developer.apple.com/documentation/xcuiautomation/xcuielement) · [Apple 文字输入](https://developer.apple.com/documentation/xcuiautomation/xcuielement/typetext%28_%3A%29)

宿主用现有 `ImageCoordinates` 将 MCP 展示像素映回原 PNG。手机适配包再按整屏 PNG 尺寸和采集时的逻辑边界换算到 XCTest 点坐标。例如原图为 1170 × 2532 像素，展示为 585 × 1266 像素，完整屏幕为 390 × 844 点时，展示图上的 `(150, 300)` 对应原图 `(300, 600)`，实际触点是 `(100, 200)`。控件 `frame` 属于屏幕坐标系，元素相关的 `XCUICoordinate` 会随元素移动。旋转导致界面重排且旧点无法可靠映射时，只要求更新该点的观察。[现有图像换算](../../computer_use_engine/session/image_coordinates.py) · [Apple 元素边界](https://developer.apple.com/documentation/xcuiautomation/xcuielementattributes/frame) · [Apple 点坐标](https://developer.apple.com/documentation/xcuiautomation/xcuicoordinate)

[控件读取](../../os_adapter/ios/src/computer_use_ios/elements.py) 对每次查询使用新快照。旧实现对整棵树逐个求取可见性。直接将旧值写入 XCTest 查询也有问题，清空输入框后，旧值失配可能使同一控件无法继续解析。[原生快照筛选](../../os_adapter/ios/src/computer_use_ios/native/CUASnapshot.h) 先按精简视图或路径片段筛选候选，保留列表记录，再复用 WDA 的无障碍身份绑定、`displayed` 和属性编码。元素局部读取沿用已核对的所属行，独立记录标识变化时拒绝复用旧引用。完整视图保留快照的全部候选。子树读取保留上层坐标信息，只交付请求的范围。未提供快照扩展的 WDA 继续使用普通枚举。

[原生接收者检查](../../os_adapter/ios/src/computer_use_ios/native/CUAReceiver.h) 在系统计算的点击位置核对接收者。命中对象可能脱离普通父链。标题内部视图按无障碍对象身份在目标子树中查证。列表行的实体视图与虚拟单元格有不同身份时，核对命中视图的直接所有者、记录标识和共享子控件。不会单靠矩形重合或相同文字接受一次命中。

内联时间选择器的实际接收者可能是未出现在查询树中的临时行。实测 XCTest 在重建这条父链时会耗尽 30 秒命令预算。滚轮改用原生无障碍命中结果，按当前值、列边界和所属选择器核对临时行。若独立按钮同时声明完全相同的点击点，停止此次定向点击。范围有重叠仍可正常操作，不会自动关弹窗或改点其他位置。

Flow 收起标题建议后，应用和键盘仍按屏幕点报告大小，部分虚拟控件坐标却缩为原来的三分之一。此时 XCTest 可能返回成功，实际只收起了键盘。[坐标修正](../../os_adapter/ios/src/computer_use_ios/native/CUAGeometry.h) 只在父链断开、容器仍占满应用、连续两层内容根的宽高与设备比例一致时恢复屏幕点。控件矩形、子树、整页和点击使用同一比例，修正后的点击点再次核对接收者。正常大小的控件、键盘和用户指定的坐标保持原值。若最后一次清空需要对缩放异常的元素执行无法定向的三击，保留已经执行的部分并停止。

指定控件的输入在首次点入后最多等待 0.8 秒取得焦点，期间只更新快照。后续清空和键入仍逐次核对。无指定控件的输入使用当前前台进程的键盘，支持没有暴露焦点元素、但有可用且归属该进程的软键盘的编辑器。该能力不能区分同一进程内两个未暴露身份的编辑器。

首次写后读取按 [Appium 动画等待设置](https://appium.github.io/appium-xcuitest-driver/latest/reference/settings/#animationcoolofftimeout) 等待动画完成通知。WDA 对冷启动应用可能跳过派发时的空闲检查，实测动画通知可以先于列表变更到达。只在缺少这一步且启用了空闲等待时，首次读回才补一次 XCTest 空闲等待。两者共用原有的等待预算，默认两秒，不改变后续操作的等待设置。空树按 0.1、0.2、0.4 秒间隔重读。写后、启动和激活时，只返回应用根的树也可能是过渡帧，按同一上限重读。稳定的根仍可读取。重读前核对前台，写后观察沿用原有 8 秒预算，期间不重放操作。跨应用时保留派发回执，交给设备级读取观察新的前台。

每条 Appium 请求通过已有 `command_start` 和 `command_end` 事件记录进度，未向诊断事件写入文本输入或图像正文。操作按设备串行。写入丢失回执时返回 `execution_unknown`、`effect=possible`，退役并清理会话，禁止自动重放。替换时清空已完成而输入失败，记录部分效果。设备级输入只返回派发回执，App 操作的自动读回与回执分开。真机断连和长期取消行为仍待验证。

## 验收场景与后续工作

1. **验收设备独占和按需置前。** 同时申请同一 UDID 时，只建立一个驱动会话。关闭后可重新取得该设备。显式读写 A 时，若另一 App 在前台，已运行的 A 只激活一次。在 A 中填写表单、打开确认框并点“确认”，整段操作额外激活次数为零。再分别核对冷启动和已退出实例的旧元素。
2. **验证跨 App 跳转和结果读回。** 在 A 点“查看地图”进入 B，验证一次派发、回执归 A、自动读回与清理后 B 仍在前台，下一次显式操作 A 才切回。再覆盖系统权限提示、截图可用但树缺失，以及取消或 USB 断连时的派发状态和独占权回收。
3. **核验真机和公共调用链。** 在一台已配对真机上复核相同场景，记录 Xcode、iOS、Appium、驱动和 WDA 版本。分别从 Python 和 MCP 验证可接入的表单保存、读回和画布选点链路，核对缩放与旋转后的实际落点。协议尚不能承载的结果单列为接入缺口。
4. **验收跨设备任务。** 在同一段脚本中读取 Mac 上的文本并填入手机，交替展示两台设备的截图。验证切换或断开手机只影响该设备。再用两个 UDID 核对会话、端口、元素与回执的归属，分别报告模拟器与真机的一次调用成功率、错目标、重复效果和热读写延迟。

## 模拟器核对记录

2026-12-11，工作树基线 `8ba8a515`，Xcode 27.2（27B52），iPhone 17 Pro 模拟器，iOS 26.5。验证使用原生 XCTest 和单独安装的测试 App。

- **主屏幕。** 从前台测试 App 执行 `XCUIDevice.shared.press(.home)`，原 App 进入后台。SpringBoard 暴露 10 个可点击图标，整屏 PNG 可读。点测试 App 的图标后，原应用和标记控件回到前台。再次回主屏后直接激活原应用也成功。
- **App 资源库。** 从主屏向左滑入资源库，点击搜索框、输入测试 App 名称，再点击结果单元格，重新进入了同一个 App。首次仅按 `label` 查询未命中。该搜索框的 `label` 为空，`placeholderValue` 为“App资源库”。观察需要分别保留标签与占位文字。
- **应用目录。** 宿主的 `simctl listapps` 能按 bundle ID 查到测试 App。

## 2026-12-12 集成实测

按 computer-use-rsi 的 SDK 直连流程，以当前工作树的官方 `computer-use-mcp` 服务驱动 OS-Omni iOS v1。各题使用独立 iPhone 17 Pro Max 模拟器副本，iOS 26.5，Xcode 27.2，Appium 4.1.0，XCUITest Driver 13.9.3，WDA 17.2.3。使用 OS-Omni 原初始化器和独立评分器。输入由 Codex 通过 SDK 执行，过程中迭代了后端，结果仅代表工程试跑。

| 任务 | 结果 | 独立确认 |
| --- | --- | --- |
| `ios.contacts.add_contact_card` | PASS，更新后另起副本复测 PASS | 数据库中的姓名、组织、电话和邮箱 |
| `ios.habit.manage_seeded_habits` | PASS | 三项编辑、删除、新建和一项保留的本地状态，颜色通过截图选点 |
| `ios.reminders.manage_seeded_list` | PASS | 十个标题和目标顺序，包含多选删除、拖动重排及插入 |
| `ios.flow.add_expense_transaction` | 初始化 ERROR | 宿主缺 Flutter，未进入 SDK 操作或评分 |

Habit 的一次长调用因缺少原生命令进度导致 MCP 超时。重连后先读取已生效的状态，按剩余目标继续。补齐命令事件后，在两个独立模拟器上验证了同一 UDID 排他、跨实例引用拒绝、Home、滑动到资源库、按需置前和单实例关闭。连续 58.7 秒的 MCP 调用正常返回。实际手机、USB 断开和更多系统面板未测试。

### 同日补测

在独立运行目录中准备 Flutter 和 Flow 辅助工程后，重新初始化通讯录、Habit、提醒事项、日历和 Flow 五个任务。第一轮改进后的五项均通过原评分器，包含日历的更新和次日新建、Flow 的金额与备注。评分只验证最终状态。该轮仍需要对日历滚轮和 Flow 备注入口做人工补救，随后增加了针对原始操作的模拟器回归。

[UIKit 接收者测试](../../os_adapter/ios/tests/test_receiver_simulator.py) 根据应用触摸回调、实际编辑值和打开次数核对派发。[编辑器专项](../../os_adapter/ios/tests/test_editors_simulator.py) 检查日历滚轮点入后数字键盘与原始时间、Flow 标题变更前后的坐标和备注编辑器、提醒事项内嵌标题及通讯录字段。专项测试会修改模拟数据，需在独立副本执行。

在同一工作树上复跑五项时，日历滚轮和 Flow 备注均直接通过。提醒事项确认删除后仍有一次自动读回显示旧确认框，独立评分通过。在单独副本控制启动方式，已启动应用四轮均能立即读取更新列表，冷启动应用四轮均返回过渡帧。补齐写后空闲等待后，两条临时提醒的最小回归可直接读到剩余列表。持续动画用例仍可取得观察并执行下一次输入。
