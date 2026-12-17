# MCP：从源码构建、安装与接入

[返回 README](../README_CN.md) | [English](mcp.en.md) | [DeepAgent 接入](deepagent.md)

通过 stdio MCP 为已有 Agent 增加电脑操作能力，模型配置继续由 Agent 客户端管理。

## 1. 准备环境

按[源码构建指南](build-from-source.md)准备 Rust、系统工具链和桌面权限。构建和 MCP 服务均在被操作桌面的电脑上运行。

## 2. 安装源码并构建后端

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
```

SDK 和 MCP 服务以 editable 方式安装到仓库的 `.venv`，不安装模型依赖。以下命令均在仓库根目录执行。

构建或准备原生后端，并检查桌面访问条件：

```bash
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

## 3. 接入自己的 Agent

完成上述源码安装、平台依赖准备和后端构建后，即可把 MCP 服务接入自己的 Agent。
服务在被操作桌面的电脑上运行，使用独立的 `.venv`，由 Agent 客户端通过 stdio 启动和调用。
Agent 需支持 MCP 工具调用；要使用截图，还需客户端和模型支持图片输入。

**1. 配置连接器。** 在 Agent 的 MCP 配置中添加 `computer-use`。
对于采用 `mcpServers` 格式的客户端，macOS / Linux 可使用：

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use/.venv/bin/computer-use-mcp",
      "args": [],
      "env": {
        "PYTHONSAFEPATH": "1"
      }
    }
  }
}
```

将 `command` 替换为本机源码仓库中启动程序的绝对路径。
Windows 对应路径为 `C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe`。
`PYTHONSAFEPATH=1` 用于避免宿主工作目录中的同名文件夹遮蔽 SDK 包。

Windows 上，脚本开始操作桌面后，屏幕顶部会显示「Jiuwen 正在使用你的电脑…」。
集成方可在 MCP 启动配置的 `args` 中选填 `["--agent-display-name", "我的助手"]`，替换提示条上的名称。
按 `Esc` 停止当前工具调用。调用会直接返回用户终止信息和已经产生的输出，进度中的 `stopReason` 为 `user_stopped`。

如果客户端提供连接器表单（例如 WorkSwarm），选择 **stdio** 类型，名称填写 `computer-use`，
命令填写上述可执行文件路径，按需填写参数，并添加环境变量 `PYTHONSAFEPATH=1`。
其配置存储位置和启用方式由客户端管理。

需要手动启动服务调试时，也可在仓库根目录运行：

```bash
uv run --python 3.12 --no-sync computer-use-mcp
```

通过 wheel 安装时，为同一个 wheel 选择 `mcp` extra，例如
`uv pip install '/absolute/path/to/<wheel-filename>.whl[mcp]'`，
然后在该环境运行 `computer-use-mcp`。

**2. 启用并验证连接。** 保存配置后，启用连接器并重新连接 MCP；必要时重启 Agent 客户端。
确认客户端能发现 `computer_use` 和 `computer_use_reset` 两个工具，然后向 Agent 发送：

```text
请使用 computer_use 列出正在运行的应用，确认能够调用本机后端。
```

工具中已提供 `computer`、`print()` 和 `print_image()`，对应的首次验证代码为：

```python
print(computer.list_apps())
```

应看到后端返回的应用列表。工具发现确认 MCP 连通，应用枚举确认 Agent 能实际调用本机后端。
随后可选择一个有窗口的应用，执行下文的 `app.read(view="both")`，核对界面文字与截图，
并按前述说明授予所需平台权限。`computer_use_reset` 可用于清空当前 Python 执行会话。

**3. 更新源码后重新加载。** 按[源码构建指南](build-from-source.md#本地开发)更新 Python、Rust 或驱动，再重启 MCP 连接。

macOS 的 App 和 Element 操作使用对象或定向输入。需要全局输入时，显式使用 Computer 的直接输入方法。
在连接器的 `args` 加上 `--no-allow-global-input` 可限制全局输入。系统权限仍需在目标电脑授权。

## 4. 接口使用参考

SDK 方法同步返回结果。通过 `computer.app(id)` 选应用，用 `app.read(view="both")` 观察，再用
`app.element(name_or_path).click()` 等方法操作。显式读取每次重新采集。MCP 首次交付完整观察，
后续默认返回 diff，可用 `app.read(full=True)` 请求全文。SDK 的 `observation.text` 始终是完整文字。

同次工具调用保留每条动作回执。同一范围的自动观察可合并，独立弹层和显式读取仍分别交付。
对已编号的控件，结构化回执可在 `observed_control` 中给出原观察里的角色、名称和标识符。编辑框缺少标识符时，可附带当时确认的父控件标识。这些字段用于核对本次输入的目标。
对象写入可附带相关文字观察，查看 `result.observation`、`observation_status` 和
`observation_error`。观察失败不抹掉动作回执。需要截图时显式读取，派发回执由调用方结合界面判断。

### Python SDK

将以下示例保存为 `list_apps.py`，通过 `uv run --python 3.12 --no-sync python list_apps.py` 运行。

```python
from computer_use import Computer


with Computer() as computer:
    for app in computer.list_apps():
        print(app.id, app.display_name, app.is_running)
```

上下文管理器退出时调用 `Computer.close()`。嵌入 asyncio 或 GUI 应用时，在工作线程中运行阻塞的 SDK 操作。

**窗口范围。** 公开对象为 `Computer → App → Element`。用观察结果中 `choices` 提供的窗口编号调用
`app.read(window=ref)`，也可向 `element`、`point`、`click` 等 App 方法传入 `window=ref`。
已有元素和图像定位值保留原绑定。名称和路径可复用最近交付的观察，使用 `app.element(name, fresh=True)`
明确现场查询。

macOS 可用 `computer.list_windows(app_name=display_name)` 按准确显示名查找同名实例的窗口。
显示名无匹配时，也可以按准确的应用包名称定位唯一运行实例，例如使用 `TextEdit` 查找本地化显示名的文本编辑应用。
从 `catalogue.windows` 选择后调用 `computer.app(row.app_id).read(window=row.window_ref)`。
Windows 可用 `computer.app(window_title=title)` 绑定完整标题对应的唯一窗口。
macOS 和 Windows 支持 `app.close_window(ref)`，保存确认由调用方处理。

**Windows 应用启动。** 首次显式调用 `app.read()` 时，SDK 先查找正在运行的窗口。需要启动时，可用当前用户
开始菜单中的准确显示名、应用 ID（包括 AUMID）或绝对 `.exe` 路径指定应用。若名称匹配多个启动项，
错误中会提供可选应用 ID。SDK 确认匹配窗口后继续读取界面。`computer.list_apps()` 仍列出有可观察窗口的运行应用。

**截图坐标。** 使用实际展示图片的像素，原点在左上角。按图片旁的示例创建定位值，由 SDK 换算缩放和位置。

```python
p = app.point((120, 80), window=ref)  # 取自已收到的应用截图。
app.click(at=p)
# 若观察确认控件仍需前台鼠标输入，可复用该点执行 computer.click(target=p)。

p = computer.point((120, 80))         # 取自已收到的桌面截图。
computer.click(target=p)
```

若需检查落点，可先预览截图点。

```python
p = app.point((120, 80), window=ref)
p.preview()
```

MCP 自动返回选点附近的 3 倍局部放大图，准星标出所选位置。横纵刻度直接给出选点时收到的截图坐标。
若需修正，把刻度读数传给同一窗口的 `app.point()` 并再次预览。
需要看过预览再决定时，可在下一次工具调用中执行 `app.click(at=p)`。预览不会阻止同轮点击，已派发的点击无需重复。
桌面截图点使用相同的 `p.preview()`，看准后执行 `computer.click(target=p)`。
在普通 Python 中，`png = p.preview()` 同步返回 PNG 数据，供调用方展示。
预览只读取点所绑定的截图。若之后又读取了窗口，已有的 `p` 保留原图映射，新建的点使用新交付的截图。

macOS 的 App 单左键坐标点击精确命中已展开菜单的可选项时，可以使用该项的 Press。
需要实际鼠标事件时用 `app.click(at=p, force_pointer=True)`。

若 macOS 画布根据指针所在区域解释快捷键，先查看已交付的窗口截图，再用
`app.press_key("Tab", at=p, window=ref)`。也可以把同一张截图上的坐标传给 `at`。
SDK 先向原窗口发送移动事件，再向该窗口当前的本地接收者发键。它不会点击、请求激活或移动系统指针。
移动事件可能改变悬停状态。若接收者随后变化，回执会保留已执行的准备，检查界面后再决定下一步。
业务效果以写后观察为准。普通键和 Command 组合键使用 `app.press_key(key, window=ref)`。

**前台与全局输入。** macOS 的 `app.read()` 直接观察运行中的应用，旧参数 `allow_foreground=True`
在此平台已弃用。若应用正在运行且没有窗口，使用 `app.reopen()` 在后台请求打开窗口；
回执区分请求已派发与已确认的窗口状态。Windows 可显式传入
`app.read(window=ref, allow_foreground=True)` 为观察准备目标窗口，结果包含 `preparation`。
显式 `computer.click(at=(x, y))` 使用平台的屏幕坐标。当前 macOS、Windows 和提供 XTEST 的 X11 驱动均支持直接传入坐标，无需先截图。
macOS 的单位是屏幕 point，副屏可以有负坐标。若位置取自 SDK 交付的截图，可用 `app.point()` 或 `computer.point()` 保留图像到屏幕的换算关系。
macOS 的 `computer.click(target=p)` 接受窗口截图上的 `app.point(...)` 或元素，按需将原窗口置前并在同一次调用中点击。桌面截图点直接点击该屏幕位置。
全局按键进入系统当前键盘焦点。Linux 的全局输入按桌面能力提供，粘贴可用对象的 `paste()`。会话的 `Computer(allow_global_input=False)` 会限制全局输入。

#### 多步操作与延迟结果

一次 `computer_use` 请求可以执行整段同步 Python。仅减少请求往返时，直接依次调用各个方法即可。
同一窗口内的独立输入还可以用 `app.batch()` 共享最后一次自动观察。可以提前绑定控件，
也可以在块内用 `app.element(21, window=win).click()` 直接操作已有编号。
编号仍指向同一窗口的原对象且无需查询窗口归属时，取回它不会单独触发上一笔的观察。
按名称或路径查找、跨窗操作和显式读取会先完成待执行的观察。
只有适合合并读取的文本插入、替换和单次左击会推迟读取。
输入、按键释放和必要的焦点清理按原顺序完成，需要当场观察才能清理的步骤仍会读取。

`app.type_text(text, window=win)` 使用当前接收者，选择接收者前会先做完上一步等待的观察。
若输入实际发往指定的根窗口，可与下一次已绑定的同窗独立编辑或点击共享读取。
省略窗口或输入发往附窗时，仍单独读取。

假设当前表单中，12 是目的地，17 是加急选项，21 是保存按钮。变量 `first` 是提供这些编号的
`app.read(window=win)` 返回值。用户要求填写、加急和保存，且填写不会重建控件或改变加急选项。

```python
dest, express, save = (app.element(ref, window=win) for ref in (12, 17, 21))
initial = express.state_in(first).toggle
if initial not in ("on", "off"):
    raise ValueError("加急选项状态不明确，需要再观察")
with app.batch() as group:
    dest.type_text("Lake", replace=True)
    if initial == "off":
        express.click()
    save.click()
last = group.last_result
print(last.observation_status)
```

`element.state_in(observation)` 从该次观察保留的无障碍记录取得状态，不派发命令，也不要求解析显示文本。
`toggle` 可为 `"on"`、`"off"` 或 `"mixed"`，`expansion` 可为 `"expanded"`、`"collapsed"`、`"partial"` 或
`"leaf"`。`selected`、`enabled`、`focused` 和 `busy` 是布尔值。字段没有报告或同一对象在该次采集中的
报告相互矛盾时，该字段为 `None`。缺少原对象时抛出 `ComputerUseError`。视觉区域仅支持指针操作。
已有观察不会随输入更新。若状态可能改变，先 `current = express.read()`，再检查 `express.state_in(current)`。
只有在业务含义明确时才切换，不能把未知、混合或仅有的标题文字当成未勾选。

控件的启用状态和动作列表分别读取。`Action list: incomplete` 表示这次没有读全该编号的动作，
同一行已列出的命令仍有依据。带 `[elements …]` 的声明只涉及所列编号。窗口和其中的按钮可能各自有不同的报告。
需要按启用状态决定下一步时，检查 `button.state_in(observation).enabled`，区分 `True`、`False` 和 `None`。
即使报告已启用，执行结果仍要看操作回执和实际观察。

每次调用返回当时的结果。推迟读取的结果保留 `observation_status="not_requested"`。
在块内访问 `group.last_result` 会先完成待执行的观察，块结束后再访问可复用最近结果。
若没有参与操作，值为 `None`。切换窗口、显式查询或读取时保留必要的观察边界。
如果填写后加急状态可能改变，应在该处读取并判断。打开菜单、确认框或新窗口后也应按新观察选择下一步。
任意 Python 计算或 `print` 都不能替代主动读取。操作不会自动回滚。
脚本结束或关闭所属 Computer 时，SDK 会先完成仍待执行的观察。取消时不再启动补读。
即使生成器暂停在批次内，下一次脚本执行也不会接管该批次。保存下来的 `group.last_result` 只反映原批次的结果。

**等待新结果时只读。** 优先查看最后一步的实际观察。若已有同一任务的新凭证，无需追加查询。
例如，窗口 `win` 内的 21 是保存按钮，32 是订单状态区。本例中应用只在本次订单写入成功后，
才会在该区域给出包含唯一单号的完整提示。先核对旧状态，再决定是否需要提交。

```python
save, status = (app.element(i, window=win) for i in (21, 32))
expected = "Saved cargo #7314."
before = status.read().text
if expected in before:
    print("已有同一单号的凭证，先核对订单")
else:
    result = save.click()
    current = status.read(until_text=expected, timeout_ms=1800).text
    print("看到本单凭证" if expected in current else "尚未确认", result.status)
```

`until_text` 在原控件本次子树正文中查找非空的字面文本，区分大小写，不支持正则或续页游标。
这是子串匹配。`Saved #1` 会命中旧提示 `Saved #19`。若界面固定在单号后显示句点，连同句点一起匹配
`Saved #1.`，并核对文字来自本次订单的状态区。帮助文字、旧记录和其他编号可能包含同一片段。
长正文可能仅显示片段。没有看到匹配时，可用 `observation.read_details(element=ref)` 查看这次采集的详情，
或从 `element.read_text()` 开始读取当前文本，沿返回的 `page.next` 用 `element.read_text(cursor=page.next)` 取后续页。
等候时，SDK 会尽量保留目标分支中包含该字面值的片段。观察可另列关联对象，它们的独立分支不参与等待。
确认时核对编号、字段和完整文字。自动生成的角色、字段标签和省略提示也属于显示正文，不能单独证明任务完成。
未采集或已截断的部分仍未知。
有等待条件时默认预算为 2000 毫秒。`timeout_ms` 可设为 1 到 30000 的整数，范围刷新和多次采集共享预算。
未给等待条件时只读一次。等待只交付末次有效观察，仍须检查它是否包含所需的新事实。
超时可能仍看到原值，读取、失效或取消错误仍会传出。独立查询不会改写保存回执。
有些应用在保存后会换掉提示文字控件。如果树中有独立且稳定的状态区，先绑定这个区域，
等它的子项出现新凭证。区域本身失效时，重新读原窗口并核对新对象。原编号仍指向原对象。
如果应用没有可区分的新凭证，保留未确认状态。脚本异常或连接中断后，先查
[执行进度和已交付的观察](design/execution-progress.md)，再决定是否需要读取原目标。
用户主动中止后立即停止操作。

#### 客户端超时与取消

参考客户端在脚本请求超时或调用任务取消时，尽力通过原连接向原请求发送 MCP 取消通知。
它无需等到下一次调用才通知服务端，也不会自动重放脚本。通知没有停止确认，已经派发的输入可能仍会生效。
接入其他客户端时，请确认其是否会发送 `notifications/cancelled`，只停止本地等待可能让脚本继续执行。

保留原连接时，可直接读取 `computer-use://execution/progress`，查询不会清空会话。
如需继续任务，参考客户端会在下一次普通调用前尝试重置被中断的执行。
重置会清空 Python 变量和旧句柄。上次的可用回执放在 `interrupted_progress`，本次进度放在
`execution_progress`。即使上次脚本最终报错，也应先核对已派发的步骤。

若下一次调用也丢失回复，客户端会把已找回的回执留到下一次实际返回。最近一条见
`interrupted_progress`，更早的见 `earlier_interrupted_progress`，按执行顺序排列。直接调用
`computer_use_reset` 也能取回对应的中断记录。客户端最多暂存 16 条，超过时
`omitted_interruptions` 给出省略条数及其中已记录的派发和确认数量。每份记录都只描述各自的脚本。
重置和恢复回复不会把原观察块的序号指向新回复。

每条连接在内存中保留当前执行和最近 16 条终态，每条最多保留最后 8 步和 8 份回执。
累计数仍包含更早收到的记录。断开后，新连接不能取回这些记录。进度摘要不包含原截图或完整观察。
如果模型历史中的树已被裁剪，而任务仍需要当前完整状态，请重新取得应用和窗口，按同一范围调用
`app.read(window=ref, full=True)`。默认重读可能只返回变化或 `Tree: unchanged`。

#### 拖动与视觉反馈

`app.begin_drag(start, window=ref, timeout=30)` 与 `computer.begin_drag(start, timeout=30)`
同步返回同一种 `DragGesture`。前者将输入定向按下时绑定的原应用、原窗口，后者使用系统全局鼠标。
macOS、Windows、Linux X11 驱动提供这两条分段输入路线；Linux Wayland 尚不支持。
调用依据驱动能力，不支持的驱动会明确拒绝。窗口路线不会自动变成全局输入。

同一窗口图片上的起点和终点已知时，优先一次调用 `app.drag(start, end, window=ref)`。
需要观察中间状态再决定如何移动时，使用分段手势。macOS 应用可能在显式松开前结束拖放，
即使 SDK 状态仍为 `holding`，也要核对目标区域。

通过通用 `computer_use` 执行 SDK 代码即可。先读取窗口，让模型收到图片；下面的 `app`、`ref`
来自该次读取，示例坐标须替换为实际图片中的点。在下一次调用中按住并移动一次：

```python
gesture = app.begin_drag((120, 240), window=ref, timeout=60)
feedback = gesture.move_and_observe((260, 240))
```

MCP 自动呈现该步的动作回执、新图、坐标来源与原生状态，包括剩余期限；即使结果赋给变量、不调用
`print` 也会交付。App 手势默认观察原窗口，后续元组坐标来自该窗口最新交付的图片。
`app.point(..., window=ref)` 则保留创建时的图片映射。不能混入桌面坐标或其他窗口的图片坐标。

本次工具调用结束、模型看到新图后，比较控件实际位置与目标。需要修正时，在下一次调用中：

```python
feedback = gesture.move_and_observe((252, 240))
```

修正点应根据新图确定，不假设控件与鼠标逐像素同步，也不复用固定补偿量。
原有 `move_to()` 加显式 `app.read()` 仍可使用。MCP 不会暂停或重排脚本；如果同一段代码在截图后立即松开，
它仍会照常执行，模型不会在代码中途重新决策。确认可以松开时，再调用：

```python
gesture.release()
app.read(window=ref, view="image")
```

任务允许全局输入时，可以显式创建全局手势。它不会自动将窗口置前，控件应可见且不被遮挡：

```python
gesture = computer.begin_drag(app.point((120, 240), window=ref), timeout=60)
feedback = gesture.move_and_observe(app.point((260, 240), window=ref), app=app, window=ref)
```

`timeout` 是从按下起算的 1–60 秒绝对期限，包含读取和模型响应耗时，移动不会续期，过期手势不能继续。
本地 SDK 反馈循环可用 `with app.begin_drag(start, window=ref) as gesture:` 在退出时释放，全局手势也支持上下文管理。
`dispatched` 不代表已经对齐或保存，应在松开后核对界面结果。局部裁剪放大仅用于观察时，
必须把局部坐标按裁剪偏移和缩放映回实际交付的整图；自定义 PNG 不会自动提供这个映射。

`print(gesture.status())` 从创建手势的原生连接读取真实状态，不发送输入、不续期、不重连。
`holding` 表示采样时原生配对手势尚未结束，`expired` 表示已因期限结束，`released` 表示其他已结束状态；
`unknown` 表示驱动无法确认该手势状态。`remainingMs`、`timeoutMs` 是毫秒，
`sampledAtUptimeMs` 是驱动单调时钟采样时刻，`position` 是最后派发的原生屏幕 point，不能当成图片像素。
状态是采样事实；图片交付和模型响应期间仍会消耗期限，不能保证收到结果时仍按住。
App 的 `holding` 不代表系统全局左键位已改变；原接收者消失时，`releaseDispatch=notDispatched`
可与已终结状态同时出现，不能据此确认控件收到松开。详见[窗口定向拖动说明](app-drag.md)。

`move_and_observe()` 返回 `DragFeedback(action, observation, gesture, ...)`，移动后取图，再采样状态。
直接使用 SDK 时由调用方处理这些字段；MCP 在通用工具结果中自动呈现已取得的部分。
移动完成而取图或状态查询失败时，原异常继续抛出，已完成部分保存在异常的 `drag_feedback` 中，
反馈标明缺失阶段；不会自动重放移动。观察未包含图片时返回 `observation_error`，
调用方应先核对已完成动作，避免重复输入。不支持新状态能力的旧驱动会明确报错，不会按本地计时伪造状态。
普通 `begin_drag()`、`status()`、`release()` 不会额外触发截图，释放动作的回执仍照常交付。

在 macOS 上，轮询系统鼠标按键状态的控件收到定向拖动事件时仍可能读到左键已松开。
即使窗口在前台，一次性拖动和分段手势也都有此限制。
应核对控件实际位置或数值；需要全局输入时由调用方明确选择，App 拖动不会自动切换路线。

完整签名见 [SDK API](../computer_use_engine/__init__.pyi)。只安装 SDK 可用 `uv sync --no-dev`。
开发出包见[打包说明](../PACKAGING.md)。

### 在 MCP Apps 宿主中显示窗口预览

支持 MCP Apps 的客户端在初始化时声明 `io.modelcontextprotocol/ui` 和 MIME 类型
`text/html;profile=mcp-app`，即可使用 `computer_use` 工具关联的内嵌视图。
宿主需支持视图通过 `serverResources` 读取服务端资源。要看到第一次操作，请在工具调用开始时挂载视图。
画面跟随 Agent 最近操作的应用或窗口，空闲和读取桌面目录时继续显示。macOS 有屏幕录制权限时，
预览按桌面层序合成该应用实例的可见窗口。点击预览中的放大按钮可请求宿主切换到画中画或全屏模式。
重置或结束会话会清空预览，关闭视图可释放采集资源。普通 stdio 连接通过宿主资源桥观看，
适用于客户端与桌面位于不同电脑的情况。浏览器和桌面明确
在同一台电脑时，可以给 MCP 服务设置环境变量 `COMPUTER_USE_PREVIEW_LOCAL_MEDIA=1`，
通过只读回环地址连续播放，连接不可用时组件自动使用资源桥。

有自定义 Web 或 Electron 界面的宿主可以直接挂载播放器。组件源码随项目放在
`interface_adapter/mcp/preview/`，在前端项目中用 `npm install /绝对路径/interface_adapter/mcp/preview`
安装。以下的 `client` 是已连接的 MCP 客户端。

```js
import { ComputerUsePreview, mcpPreview } from "@openjiuwen/computer-use-preview";

const view = ComputerUsePreview.mount(sidebarElement, mcpPreview(client));
// 宿主销毁侧栏时调用 view.dispose()。
```

嵌入 Python SDK 的宿主可用 `async with window_preview(computer) as preview`
（从 `computer_use_mcp.preview` 导入）。在首次读写前进入该上下文，将
`await preview.local_url()` 交给同机前端的 `mediaPreview(url)`，或从 `preview.frames()`
异步读取最新帧，通过宿主自己的已授权连接交付给远端用户。观看地址在该上下文存续期间有效。
macOS 使用系统窗口选择器授权时，预览只显示获准共享的窗口。Windows 使用 WGC 采集所选窗口。

## 5. 独立桌面模式（Windows）

独立桌面使用 Windows child session：CUA 的 worker、SDK 和原生驱动都运行在独立会话里，
键鼠焦点和截图与主桌面隔离；主桌面只显示一个缩略预览，不会抢焦点。Windows 当前只允许
一个活动 child session，因此独立桌面同一时间只能跑一个任务；需要多个互不干扰的窗口时，
请使用虚拟机（每个 VM 一个桌面），不要依赖多个 child session。

独立桌面首次需要录入一次 Windows 登录密码。Windows 的 RDP 默认凭据 SSO 只能通过 NLA 认证，
本地账户的交互登录仍需要明文密码，因此无法直接复用主桌面已登录的凭据。密码用 **当前用户作用域的
DPAPI** 保护后保存在该用户配置下，之后启动不会再询问；**同一 Windows 用户下的其他进程也能解密**，
因此这不是跨用户保险箱。推荐用专用的非管理员本地账户完成 enroll，用完执行
`computer-use-isolated clean` 清除。child session 会忽略自定义 `StartProgram` 宿主，因此
`setup` 会安装一个**一次性** SYSTEM 计划任务：在 RemoteConnect / 会话登录时启动
`isolated_launcher` 把 `desktop_bridge` 注入子会话后退出，**不再常驻内存 broker**。

### 5.1 一次性准备

在**管理员终端**中运行一次（需要 `WTSEnableChildSessions` 提权，并注册一次性启动任务）。
录入的登录密码应属于将运行独立桌面的账户；尽量避免用日常管理员账户的口令做 enroll：

```powershell
uv run --no-sync computer-use-isolated setup
# 或未安装 console script 时：
.venv\Scripts\python.exe -m computer_use_mcp.isolated setup
```

按提示输入一次 Windows 登录密码。之后可检查：

```powershell
computer-use-isolated status
```

如果之后只修改了 Windows 密码，无需管理员，运行：

```powershell
computer-use-isolated enroll
# 或强制重新录入：
computer-use-isolated enroll --force
```

`clean` 会删除已保存的凭据、会话状态、一次性启动任务，以及旧版本残留的常驻 broker。

### 5.2 接入别的 Agent

在 MCP 客户端配置中新增一个连接器，命令仍是本项目的 MCP 入口，只增加 `--desktop isolated`：

```json
{
  "mcpServers": {
    "computer-use-isolated": {
      "command": "C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe",
      "args": ["--desktop", "isolated"],
      "env": {
        "PYTHONSAFEPATH": "1"
      }
    }
  }
}
```

客户端看到的仍然是 `computer_use` 和 `computer_use_reset` 两个工具，调用方式不变。
需要预览时默认会在主桌面右下角显示缩略窗口；可用 `--isolated-preview hidden` 隐藏，
`--isolated-topmost` 置顶，`--isolated-size 1872x1248` 指定独立桌面尺寸。

child session 是单实例的：第二个 `ConnectToChildSession` 连接会停在“连接中”，不会建立，
因此不要为并行任务同时启动多个隔离桌面实例。需要并行且互不干扰时，使用多个虚拟机，
每个 VM 运行一个 MCP 服务实例。单实例内部仍遵循原有的一次一个执行会话约束。

### 5.3 边界

- child session 是**输入/桌面隔离**，不是安全边界：worker 仍以当前用户身份访问同样的文件、网络和
  已保存凭据。要隔离不可信应用，请使用虚拟机。
- 存储的登录密码仅受当前用户 DPAPI 保护：同用户下的模型代码或其他软件可读出并复用该口令。
  使用专用低权限账户 enroll，不用时 `computer-use-isolated clean`。
- `--desktop isolated` 必须由交互登录会话中的客户端启动；如果 MCP 服务运行在 session 0
  （例如 SSH 服务会话），无法显示预览，也不应创建交互 child session。
- 创建失败时先运行 `computer-use-isolated status` 确认密码仍被接受，再检查
  `~/.computer-use/isolated/session-*/creator.log` 和 `bridge.log`。
