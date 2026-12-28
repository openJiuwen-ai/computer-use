# CUA 特性树与三端能力总表

CUA 共 **6 大类、16 项能力**。先查[能力总表](#能力总表)了解三端支持情况，再按编号查找[对应接口](#特性树与对应接口)和[月报示例](#使用示例与说明)。

## 能力总表

- **支持**：已有能够完成该项主要用途的实现
- **△ 部分支持**　只实现了部分主要功能
- **— 暂不支持**　尚无对应实现

<table>
  <thead>
    <tr>
      <th>大类</th>
      <th>ID / 子能力</th>
      <th>macOS</th>
      <th>Windows</th>
      <th>Linux</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td rowspan="3" align="center" valign="middle">找应用窗口</td>
      <td>APP-01 应用发现与启动</td>
      <td>✓ 可发现已安装应用和运行实例，并按需后台启动。</td>
      <td>✓ 可发现有运行窗口的应用；指定名称或标识时，还会查找安装入口并尝试启动。</td>
      <td>✓ 通过 AT-SPI/Gio 发现和启动应用，X11 补充窗口信息；部分 <code>.desktop</code> 启动形式尚不支持。</td>
    </tr>
    <tr>
      <td>APP-02 窗口目录选择</td>
      <td>✓ 支持应用/窗口范围，并提供专用 <code>list_windows()</code> 目录。</td>
      <td>✓ 支持应用/窗口范围及精确标题选窗；没有专用 <code>list_windows()</code>。</td>
      <td>✓ 可从应用观察中选择窗口范围；没有专用 <code>list_windows()</code> 或精确标题选窗入口。</td>
    </tr>
    <tr>
      <td>APP-03 窗口关闭与重新打开</td>
      <td>✓ 支持正常关窗与界面重新开窗；另有 <code>App.reopen()</code> 后台重开扩展。</td>
      <td>✓ 支持正常关窗及应用提供的重新开窗流程；没有统一的后台 <code>reopen()</code> 合同。</td>
      <td>✓ 可通过应用公开的关闭、新窗动作或 X11 界面操作完成；没有专用 <code>App.close_window()</code> / <code>App.reopen()</code> 实现。</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">看界面</td>
      <td>OBS-01 无障碍树查询与处理</td>
      <td>✓ 通过 AX 读取结构、查询控件，并读取文本、菜单和分页内容。</td>
      <td>✓ 通过 UIA 完成相应读取与查询；内容取决于应用公开的信息。</td>
      <td>✓ 通过 AT-SPI 完成相应读取与查询；Wayland 下也可使用应用公开的无障碍信息。</td>
    </tr>
    <tr>
      <td>OBS-02 截图与坐标映射</td>
      <td>✓ 支持窗口、应用及桌面取像，按授权范围复用窗口帧流，并将图片位置映射到操作目标。</td>
      <td>✓ 支持窗口与桌面取像及坐标映射；隐藏、最小化等状态存在限制。</td>
      <td>✓ X11 支持窗口与桌面取像及坐标映射；Wayland 无通用取像实现。</td>
    </tr>
    <tr>
      <td>OBS-03 OCR 与视觉引用</td>
      <td>✓ 使用 Vision 识字，并为有效文字区域建立 <code>VisualRef</code>。</td>
      <td>✓ 使用系统 OCR 识字，并为有效文字区域建立 <code>VisualRef</code>。</td>
      <td>— 没有内置 OCR 来源；X11 截图仍可交给支持图片输入的模型理解。</td>
    </tr>
    <tr>
      <td rowspan="3" align="center" valign="middle">输入操作</td>
      <td>INPUT-01 模拟鼠标</td>
      <td>✓ 支持点击、滚动、一次性拖动和跨调用持按调整。</td>
      <td>✓ 支持点击、滚动、一次性拖动和跨调用持按调整。</td>
      <td>✓ X11 支持上述鼠标操作，包括全局与窗口定向持按；Wayland 无通用模拟鼠标路线。</td>
    </tr>
    <tr>
      <td>INPUT-02 模拟键盘</td>
      <td>✓ 支持文本输入/替换、粘贴、按键和焦点准备。</td>
      <td>✓ 支持文本输入/替换、粘贴、按键和焦点准备；粘贴后保留新的剪贴板内容。</td>
      <td>✓ X11 支持模拟键盘和对象粘贴；没有全局 <code>Computer.paste()</code>。应用提供 EditableText 时也可直接编辑文本。</td>
    </tr>
    <tr>
      <td>INPUT-03 元素原生动作</td>
      <td>✓ 调用控件公开的 AX 动作及菜单动作。</td>
      <td>✓ 调用控件公开的 UIA 动作及菜单动作。</td>
      <td>✓ 调用控件公开的 AT-SPI Action；合格动作在 Wayland 下也可使用。</td>
    </tr>
    <tr>
      <td rowspan="2" align="center" valign="middle">执行可视化</td>
      <td>SHOW-01 画中画</td>
      <td>✓ 可持续预览目标窗口，支持应用多窗合成。</td>
      <td>✓ 可持续预览目标窗口，没有同款应用多窗合成预览。</td>
      <td>— 没有原生连续预览帧源；仍可按需读取 X11 截图。</td>
    </tr>
    <tr>
      <td>SHOW-02 虚拟光标</td>
      <td>✓ 展示 Agent 的指针、点击及拖动状态。</td>
      <td>✓ 展示 Agent 的指针与操作位置。</td>
      <td>— 没有同类原生虚拟光标。</td>
    </tr>
    <tr>
      <td rowspan="4" align="center" valign="middle">运行与接入</td>
      <td>RUN-01 SDK</td>
      <td colspan="3">✓ 通过 Python 操作应用、控件或整个桌面。</td>
    </tr>
    <tr>
      <td>RUN-02 MCP</td>
      <td>✓ 两个通用工具及持久 Python 执行环境。</td>
      <td>✓ 使用同一 MCP 接入。</td>
      <td>✓ 使用同一 MCP 接入；桌面操作需要相应图形会话。</td>
    </tr>
    <tr>
      <td>RUN-03 DeepAgent</td>
      <td>✓ 提供参考 Agent、Toolkit 和命令行入口。</td>
      <td>✓ 使用同一参考 Agent 装配层。</td>
      <td>✓ 使用同一参考 Agent 装配层；具体操作受后端范围限制。</td>
    </tr>
    <tr>
      <td>RUN-04 插件</td>
      <td colspan="3">— 暂未提供独立的宿主插件包。</td>
    </tr>
    <tr>
      <td rowspan="1" align="center" valign="middle">独立桌面</td>
      <td>DESK-01 独立桌面会话</td>
      <td>— 没有对应入口。</td>
      <td>✓ 支持 Windows child session，可在独立交互会话中执行并预览。</td>
      <td>— 没有对应入口；Linux 会话 launcher 不等于创建独立桌面。</td>
    </tr>
  </tbody>
</table>

## 特性树与对应接口

`Computer` 代表桌面，`App` 代表选定的应用，`Element` 代表控件。`gesture` 是 `begin_drag()` 返回的拖动对象。

```text
CUA
├─ 找应用窗口（Application / Window）
│  ├─ APP-01 应用发现与启动
│  │  ├─ 发现应用 → Computer.list_apps()
│  │  └─ 选择应用、按需启动 → Computer.app(selector) → App.read()
│  ├─ APP-02 窗口目录选择（Window scope）
│  │  ├─ 查看窗口候选 → App.read()；Computer.list_windows(app_name=...)〔macOS〕
│  │  └─ 选定窗口范围 → App.read(window=...) / App.element(..., window=...)
│  │                     Computer.app(window_title=...)〔Windows〕
│  └─ APP-03 窗口关闭与重新打开
│     ├─ 关闭或新建窗口 → Element.click() / perform_action() / App.click() / press_key()
│     ├─ 未运行应用按需启动 → Computer.app(selector) → App.read()
│     └─ 专用扩展 → App.close_window(window)〔macOS / Windows〕；App.reopen()〔macOS 后台重开〕
├─ 看界面（Observation）
│  ├─ OBS-01 无障碍树查询与处理（Accessibility tree）
│  │  ├─ 读取结构与变化 → App.read(view="tree") / App.read(full=True) / Element.read()
│  │  ├─ 按编号、名称或层级查找控件 → App.element(...) / ElementPath / ElementMatch
│  │  ├─ 查看已读控件的详细信息 → Observation.read_details(element=...)
│  │  ├─ 读取文本与分页内容 → Element.read_text(cursor=..., length=...) / Element.read(cursor=...)
│  │  └─ 读取菜单 → App.read(view="tree", menu_path=[...])
│  ├─ OBS-02 截图与坐标映射（Screenshot / Capture）
│  │  ├─ 获取应用、窗口或桌面图像 → App.read(view="image"或"both", window=...) / Computer.read()
│  │  ├─ 订阅最新帧及变化区域 → App.watch() / Computer.watch() / FrameStream.wait_changed()
│  │  ├─ 核对操作后画面 → FrameStream.checkpoint() / latest(confirmed_after=...)〔支持原生确认的 macOS 驱动〕
│  │  ├─ 按输出限制生成 JPEG 或 PNG → Frame.render(ImageSpec(...)) / RenderedImage.source_point()
│  │  ├─ 让用户确认共享指定窗口 → prepare_window_sharing(...)〔macOS 15.2+〕
│  │  ├─ 按截图标尺选点 → App.point(...) / Computer.point(...) → Target
│  │  └─ 放大 3 倍核对落点、按原图坐标修正 → Target.preview() / Target.at((x, y))
│  └─ OBS-03 OCR 与视觉引用（OCR / VisualRef）
│     ├─ 识别图中文字 → App.read(view="image"或"both", visual="always")
│     └─ 引用文字区域 → App.element(VisualRef(n)) → VisualElement.read_text() / click() / scroll()
├─ 输入操作（Input / Actions）
│  ├─ INPUT-01 模拟鼠标
│  │  ├─ 点击 → Computer.click() / App.click() / Element.click()；ClickOption
│  │  ├─ 滚动 → Computer.scroll() / App.scroll() / Element.scroll()
│  │  ├─ 一次性拖动 → Computer.drag() / App.drag()
│  │  └─ 持按、分段调整与松开 → Computer.begin_drag() / App.begin_drag()
│  │                            gesture.move_to() / move_and_observe() / status() / release()
│  ├─ INPUT-02 模拟键盘（Keyboard / Focus）
│  │  ├─ 输入与替换文本 → Computer.type_text() / App.type_text() / Element.type_text(replace=...)
│  │  ├─ 粘贴文本 → Computer.paste()〔macOS / Windows〕 / App.paste() / Element.paste()
│  │  └─ 发送按键与设置焦点 → Computer.press_key() / App.press_key() / Element.press_key() / Element.focus()
│  └─ INPUT-03 元素原生动作（Native actions）→ Element.perform_action(action) / Element.open_menu()
├─ 执行可视化（Execution visibility）
│  ├─ SHOW-01 画中画（Preview）
│  │  ├─ 在宿主中嵌入窗口预览 → window_preview(computer) / ComputerUsePreview.mount(...)
│  │  └─ 查看实时画面或单帧 → PreviewStream.frames() / snapshot() / local_url()
│  └─ SHOW-02 虚拟光标 → 随指针操作展示；无独立公开光标控制 API
├─ 运行与接入（Runtime / Integration）
│  ├─ RUN-01 SDK
│  │  ├─ 操作指定应用、控件或整个桌面 → App / Element / Computer
│  │  ├─ 限制全局键鼠输入 → Computer(allow_global_input=False)
│  │  └─ 宿主接收界面与操作结果 → set_observation_handler() / set_action_handler()
│  ├─ RUN-02 MCP
│  │  ├─ 启动服务 → computer-use-mcp〔可加 --no-allow-global-input〕
│  │  ├─ 连续执行代码、重置环境 → computer_use / computer_use_reset
│  │  ├─ 查看界面变化与自定义图片 → 默认输出树差异 / print_image(png)
│  │  └─ 指定一次任务的活动范围 → computer-use-activity-scope〔macOS 扩展〕
│  ├─ RUN-03 DeepAgent
│  │  ├─ 创建并运行 Agent → create_agent() / ComputerUseAgent.invoke() / stream()
│  │  ├─ 接入已有 Agent → ComputerUseToolkit
│  │  └─ 单次命令或交互对话 → computer-use-agent [task]
│  └─ RUN-04 插件（Plugin）〔尚未交付独立宿主插件包〕
└─ 独立桌面（Isolated desktop）〔仅 Windows〕
   └─ DESK-01 独立桌面会话（Windows child session）
      ├─ 启动独立执行与预览 → computer-use-mcp --desktop isolated
      └─ 配置与管理 → computer-use-isolated setup / enroll / status / clean
```

## 使用示例与说明

下面用“编辑并导出月报”串起各项能力。假设编辑器里同时开着上月和本月的两份月报。

> 帮我把本月月报里的图表和表格左边对齐，导出成 PDF 放到桌面。上月的那份别改。

以下示例按能力分组，可通过 SDK、MCP 或 DeepAgent 操作。

### 找应用窗口

- **APP-01 应用发现与启动**　用 `computer.app(...)` 选中编辑器。首次调用 `app.read()` 时，SDK 会查找运行实例，必要时尝试启动应用。
- **APP-02 窗口目录选择**　先从 `app.read()` 的结果里找到本月月报的窗口编号，再用 `window=` 限定操作范围，避免改到上月那份。
- **APP-03 窗口关闭与重新打开**　三端都可以通过应用提供的按钮、菜单或快捷键关窗、再开窗。macOS 和 Windows 还可调用 `app.close_window(window)`。在 macOS 上，若应用仍在运行，可用 `app.reopen()` 请求它在后台重新开窗。

### 看界面

- **OBS-01 无障碍树查询与处理**　从无障碍树查找“文件”菜单，用 `menu_path=["文件"]` 读取子菜单。遇到同名控件时，按层级、角色或标识符区分。长文本可用 `read_text()` 返回的游标接着读。
- **OBS-02 截图与坐标映射**　拖图表前，用 `p = app.point((x, y))` 标记位置。`p.preview()` 把原图局部放大 3 倍。读出标尺上的新坐标后，用 `p = p.at((x, y))` 修正。预览沿用原图，点击前也不会每次都重新截图。界面布局变化后要重新截图选点。
- **OBS-03 OCR 与视觉引用**　如果无障碍树里找不到“导出”，可用 `app.read(view="both", visual="always")` 请求 OCR。识别出文字和位置后，用这张图返回的编号 `n` 调用 `app.element(VisualRef(n)).click()`。换图后要重新选编号。

<details>
<summary>OBS-02 · 用 Python SDK 持续观察指定窗口</summary>

在支持精确绑定的 macOS 驱动上，使用同一 `Computer` 实例中已选定的 `app` 和 `window_ref`。窗口改名后仍观察原窗口，关闭或替换后原订阅失效。同一授权范围内，多个进程可共享兼容的单窗采集器，各自独立读取和退出。

```python
from computer_use import ImageSpec

spec = ImageSpec(format="jpeg", max_size=(1280, 720), max_bytes=196608)
with app.watch(window=window_ref, fps=10, require_exact=True) as stream:
    first = stream.latest()
    image = first.render(spec)
    print(image.size, len(image.data), image.metadata.confirmed_at)
    changed = stream.wait_changed(after=first.frame_id, timeout=0.5)
    if changed is not None:
        print(changed.dirty)
```

- `latest()` 取最新帧。`wait_changed()` 等待画面变化，超时返回 `None`。跳过中间帧时，`dirty` 可能覆盖全图。
- macOS 的共享桌面流（含区域裁剪）在 `latest()` 开始时检查最近确认。若早于 125 毫秒或一个采集周期中较长的时间，SDK 请求同一来源补采。未在预算内取得合格画面时报错。检查指定输入之后的画面请显式传入检查点。
- 操作返回后立即记录 `mark = stream.checkpoint()`，再调用 `stream.latest(confirmed_after=mark, timeout=0.3)`。静止画面也能获得新确认。超时抛出 `ComputerUseError`，操作效果仍需核对画面或控件状态。
- `render()` 按尺寸和字节上限输出 JPEG 或 PNG，同帧同规格可复用编码结果。用 `point = image.source_point((x, y))` 将输出图上的点映射回原帧，再用 `first.screen_point(*point)` 转为采集时的屏幕坐标。
- `app.read(view="image")` 和 `app.read(view="both")` 优先复用窗口身份、几何和时间均符合要求的帧，否则按原窗口截图。没有现成帧流时，频繁读图才尝试自动订阅，空闲后释放。设置 `COMPUTER_USE_LIVE_OBSERVATION=0` 可关闭自动订阅。
- Windows、Linux 和旧驱动保留原有取图路径。缺少精确绑定或原生时间确认时，`require_exact=True` 或 `checkpoint()` 会报告 `unsupported_operation`。

`frame.metadata`、`image.metadata` 和 `app.read(...).screenshot_metadata` 都返回只读的 `ImageMetadata`。没有截图时，`screenshot_metadata` 为 `None`。元数据独立于图片字节和观察文本。

- `source` 标明连续帧（`stream`）、单次截图（`native`）、合成图（`composite`）或来源未知（`unknown`）。合成图通过 `components` 分别提供各窗口的来源、时间和在原画布中的位置 `canvas_rect`。整图不沿用某个窗口的帧 ID。
- `captured_at` 是这一版本像素的首次采样时间，`confirmed_at` 是最近一次确认时间。静止时，`frame_id` 和采集时间可以保持不变。`started_at` 和 `completed_at` 表示原生截图请求的采集区间。以上均为 Unix 秒。驱动只能提供区间时，具体采样和确认时间留空。
- 判断操作后的新鲜度时，用同一台主机的 `confirmed_monotonic_ns` 与 `stream.checkpoint()` 比较。单调时钟单位为纳秒。缺少显示时间的原生探测使用保守的时间下界。`read_started_monotonic_ns` 只表示读取开始，不证明画面已更新。
- `source_size`、`source_rect`、`output_size` 分别描述原图、裁剪范围和实际交付尺寸。`source_point()` 将交付图中的有效点映射回原图。订阅的 `dirty` 使用原帧像素坐标，空元组表示未变化，`None` 表示没有变化信息。

</details>

### 输入操作

- **INPUT-01 模拟鼠标**　落点明确时直接用 `drag()`。需要精确对齐时，用 `begin_drag()` 按住图表，调用 `move_and_observe()` 查看移动结果，调到合适的位置再 `release()`。
- **INPUT-02 模拟键盘**　在保存对话框中，用 `element.type_text("本月月报", replace=True)` 替换旧文件名，再按回车确认。
- **INPUT-03 元素原生动作**　如果导出格式下拉框提供“展开”动作，可以先用 `perform_action()` 打开列表，再选择 PDF。

### 执行可视化

- **SHOW-01 画中画**　用户可以在小窗里看图表是否对齐。模型需要新画面时，仍要通过工具获取。
- **SHOW-02 虚拟光标**　虚拟光标标出 Agent 正在操作的位置。设置 `COMPUTER_USE_POINTER=0` 可以关闭显示。

### 运行与接入

- **RUN-01 SDK（Python 开发接口）**　步骤固定时可写脚本操作指定窗口。用 `Computer(allow_global_input=False)` 禁用全局键鼠输入。若某个操作只能依靠全局输入完成，这时就无法执行。
- **RUN-02 MCP（桌面工具接入）**　已有 Agent 可通过 `computer_use` 分次执行代码并复用变量。例如先预览截图点 `p`，收到预览图并确认位置后，再在下一次调用中点击。
- **RUN-03 DeepAgent（对话式操作）**　用 `computer-use-agent` 直接交代月报任务，或把 `ComputerUseToolkit` 接入已有的 DeepAgent。
- **RUN-04 插件**　目前没有可单独安装的宿主插件。若要在已有助手中处理月报，可通过 MCP 接入。

### 独立桌面

- **DESK-01 独立桌面会话**　Windows 上可让 Agent 在[独立桌面](mcp.md#5-独立桌面模式windows)编辑月报，用户留在主桌面继续工作。
