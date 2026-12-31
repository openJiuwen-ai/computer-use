# 异步桌面 Agent

`computer_use_agent.async_agent` 支持 Windows 和 macOS 的桌面前台操作，使用 [realtime_interface](../../computer_use_engine/realtime_interface/README.md)。同一助手在一份连续对话中切换推理强度。前台独占设备，后台可复核进展和压缩旧历史。默认使用 DeepSeek Flash，也可选择阿里云百炼 Qwen4 35B A3B 或自定义视觉模型。

## 在同一轮任务中使用网页

全桌面模式支持单独一行 `browser_action {"kind":"navigate","url":"https://example.org/"}`。首次网页动作启动独立的 Chrome 会话。后续步骤使用 [Browser 模式](../../docs/browser-session.md) 的动作校验、执行和观察回执。使用 `browser_action {"kind":"snapshot"}` 观察网页，普通快照优先使用 DOM。读取表格可用 `browser_action {"kind":"snapshot","domWatch":"records"}`。模型只收到当前网页回执和可选网页图像，网页步骤不额外采集桌面。每轮开始仍观察桌面。

单独发送 `desktop` 重新观察桌面，下一批再用新编号操作。浏览器保留到对话重置或关闭。用户指定已有标签页或登录态时保留原桌面上下文。限定窗口的任务不开放独立浏览器。运行 `python tests/manual/async_browser.py` 可用脚本模型、模拟桌面和真实无头 Chrome 验证切换。

## 推理期间的持续观察

每次前台推理只监听当前界面。桌面约每 100 毫秒通过 `latest_image` 取样，复用 `wait` 的缩略图比较和稳定性判断。大范围稳定变化可中断旧推理，小范围变化等回复完成后复核。交还输入权后和同一批的后续输入前会重新检查画面。检测到旧画面失效时跳过剩余输入，再取新帧。

独立浏览器导航、切换标签、点击或填写成功后，回执的 `scene` 附带一次独立快照，操作结果仍以原回执为准。完整 DOM 快照和记录查询共用文档的 MutationObserver。单次变化从 35 毫秒开始合并，连续通知延长至 120 毫秒，持续突发时最多等 200 毫秒便检查一次。页面只保存最新投影和已发出的差分基线。普通内容更新第一次通知前台后继续合并，原推理可正常结束。弹窗或地址变化可提前中断推理。控件变化先合并，收到回复后再判断它是否影响当前动作。

单条、来自当前完整 DOM 快照的 `ref` 点击或填写可按控件校验。浏览器在隔离环境里记录控件所属的表单、对话框、行、列表项或独立区域，复用同一 MutationObserver 跟踪区域内的改动。目标所在区域没有变时，其他区域刷新不要求重新推理。接受回复、交还输入权和 SDK 解析目标时都会核验。没有明确边界时仍按整页比较。表单状态检查不记录字段原文。

依赖其他区域条件的动作应先用 `fact` 说明条件。带事实的回复、最终答复、坐标操作和记录查询沿用原有的全局检查。DOM 结构无法推断所有业务依赖，未说明的跨区域条件仍有风险。

接受回复和交还输入权后会重新检查当前观察。若校验通过，可继续使用回复。目标区域内的改动即使恢复也可能使该动作失效。校验未通过时，保留已交付的观察作为差分基线，放弃旧回复并用最新观察重新推理。此时旧请求即使正常完成，也消耗了模型用量。日志中的 `scene_pending`、`scene_interrupt`、`scene_superseded` 分别表示普通网页变化、提前中断、完成时判定过期。`scene_changed` 记录新旧帧号。用户停止会取消监听。

变化检测受限于页面投影和桌面像素阈值。纯像素网页、无事件的脚本赋值、分页、局部控件观察、借用标签页及整树 AX 回退不保证通知。输入仍需经过原有 SDK 目标和文档校验。外部应用界面变化与输入派发无法原子化。

## Serial P 的维护入口

本目录承接实时桌面助手的 Serial P 正式实现，以 2026 年 12 月 28 日 23 时运行的版本为迁移基准。悬浮窗、命令行和 Python 入口共用 [AsyncAgent](agent.py) 和同一个 [Serial 循环](react.py)。后续直接在本目录维护，运行和打包均无需研究仓或实验调度器。

macOS 全局桌面沿用 Serial P 的切档协议和 SDK 观察格式。SDK 已提供树或变化报告时，直接交给模型，保留当轮编号。Windows 和限定窗口模式按平台能力提供可用命令。

两档直接输出纯文本命令，回答以 `done` 开头。模型无需生成结束标记。支持停止序列的原有接口仍使用 `\nEND`，解析器继续接受独立成行的 `END`。当前树里能明确定位时优先使用控件编号。兼容解析只转换参数完整、目标唯一的结构化调用，沿用相同的命令解析与当前帧绑定。数字字符串标签保留引号，显式编号与坐标仍是整数。

首次写入历史时使用纠正后的命令。整批明确无效时保留观察和错误回执，省略失败的助手消息。已部分派发或效果不确定的批次保留公开输出。诊断记录保留原文。压缩按已完成决策的边界截取前缀。

命令列表在模型代写的用户消息或回执之前结束。支持停止序列的 DeepSeek 和百炼接口在生成时也会截断常见的回执前缀。设备回执只来自实际执行。服务端明确报告输出超限时，整批不派发，历史只追加观察和调用失败说明，原文仅保留在诊断日志中。快速档超限后由深度档重新决策，深度档也超限则报告原因，等待用户继续。

两档均可用 `right_click 编号` 或 `right_click_xy x y` 右击当轮控件或截图像素。明确的 `click 编号 button=right` 与 `click_xy x y button=right` 对应同一操作，回执保留原请求。普通 `click` 不依据笔记推断鼠标按键。

## 桌面助手

桌面助手每次启动时默认使用前台操作，启用全局键鼠。关麦并结束当前任务后，点底栏「前台」并选择「后台操作」，即可关闭全局键鼠，定向操作应用。普通模型在前台使用 Serial P，在后台使用原版 ComputerUseAgent 和内置 MCP。实时模型同样支持前后台切换。两种模式各自保留对话和草稿。新建会话只重置当前模式，换模型会重置两侧会话。部分应用的控件只接受前台操作。后台支持 Chat Completions 和 Responses。打开「更多操作 → 设置 → 界面语言」切换中文或英文。拖动浮窗边缘的空白处可移动窗口。

添加模型时填写服务地址、模型名和相应的密钥。自动识别只在本地检查地址和模型名。前台和后台均支持 Chat Completions 和 Responses。界面提示截图复用和推理档位的支持情况。未知服务默认内联图片，沿用服务端推理设置。详见[模型服务与图片复用](PROVIDERS.md)。

可点「测试连接」使用生成的双色图片验证视觉与流式回复，并根据可用能力测试快慢档请求和文件引用。测试不采集桌面和麦克风，可能产生服务费用。点「保存并使用」开启会话。在底栏点击模型名可添加、编辑和选择默认模型。新增 Realtime 模型时，点「保存配置」，再从模型列表中选用。前台和后台都可使用实时模型。空闲并关麦后可直接切换执行方式，下一次任务按所选方式执行。

桌面助手与传统面板共用 `~/.computer-use/agent/config.yaml` 顶层的 `models`，只有旧版 `config.json` 时沿用该文件。新增密钥存入系统凭据库，两种入口共用条目的 `api_key_ref`，编辑或删除共享条目会同时影响两侧。

执行中可在浮窗里补充指令，面板显示当前阶段和耗时。回复开始后逐步显示正文，操作指令和后台复核内容不进入回复区。前台等待模型时可以编辑草稿。执行一批输入前，助手请求交还焦点。如果你正在打字，助手等输入空闲 900 毫秒后再接手，输入法组词期间会继续等待。实际输入期间浮窗允许鼠标点击到达下方应用。

macOS 可在半秒内连续按两次实体 Esc 停止任务，按键仍可能到达前台应用。打开 macOS 菜单栏「停止」或 Windows 托盘菜单，可以选「停止任务」「停止并退出」或「补充指令…」。macOS 按本次浮窗的进程号和窗口号从单次桌面截图、实时流与可见窗口目录中排除该窗口，浮窗下方的内容仍会发给模型。Windows 使用系统的窗口捕获保护。

桌面安装包内置约 240 MB 的 SenseVoice Small，首次听写可离线加载。也可在「更多操作 → 设置 → 语音识别」中[校验、直接使用或导入本地 SenseVoice Small](../../docs/realtime.md#本机听写模型)。文字入口可独立使用。

前台和后台都沿用普通模式的本机听写，稳定的分句会自动提交，助手可以边听边做。识别结果改写时，助手暂停尚未派发的操作，结合更正后的指令和已有操作回执继续。已派发的操作可能生效。发送、发布等难以撤回的步骤应等到终稿。

在「语音识别」中可录制 5 秒测试音频并在本机回放。手动开麦后，首句音量偏低时面板会尝试生成[轻声草稿](../../docs/realtime.md#轻声听写与麦克风测试macos-和-windows)。点「填入」可关麦并追加到输入框，核对后手动发送。

前台等待时显示「等待响应」。约 3 秒无新输出时分别提示连接、模型响应或输出较慢。传图失败可沿用内联图，浮窗同时提示。状态提示不会延迟执行。连续 35 秒没有推理或正文会提示超时。流式保活和空数据不延长等待，持续有输出的推理不限制总时长。未完成的回复不会派发动作，也不会自动重放。已派发的操作仍可能生效，请核对后再继续。

从源码启动需要 Python 3.11–3.13、Node.js 22.12+ 和平台构建环境。使用 `uv sync --python 3.12 --no-dev --extra desktop --extra agent`，随后执行 `uv run --no-sync computer-use-build` 和 `uv run --no-sync openjiuwen-cua --async-agent`。发行包的用户无需准备这些工具。详见[桌面出包](../../PACKAGING.md#桌面助手安装包)。

### 历史压缩

浮窗使用独立的 `async_agent.compact_wait_tokens`，单位是 token，默认 524288（512K）。需要调整时，在已有配置的 `async_agent` 内增加下面的字段并重启应用。保留顶层模型列表和已有的桌面偏好。

```yaml
async_agent:
  compact_wait_tokens: 524288
```

JSON 配置在同一节内使用 `"compact_wait_tokens": 524288`。命令行用 `--compact-wait-tokens 524288`，Python 用 `AsyncAgent(scope="desktop", compact_wait_tokens=524288)`。该值为正整数，独立于旧版 Agent 的 `context_window`。按模型实际上下文容量设置，给单次输出留出余量。估算包含待发送的新观察。默认在 262,144 token（256K）时后台启动摘要。前台可继续操作，摘要完成后在下一轮应用。到 524,288 token（512K）时若摘要仍未完成，前台才等待。调高等待阈值不会推迟启动。小上下文模型若将等待阈值设为 256K 或更低，仍在该阈值的 90% 启动，以留出异步处理时间。

### 浮窗运行日志

浮窗将摘要、请求与输出、截图和 SDK 回执分别保存到本机。日志未加密，可能包含屏幕中的敏感信息。通过「更多操作 → 运行日志」查看空间、清理到期记录或导出。默认只导出摘要，完整导出需要再次确认。详见[浮窗运行日志](DIAGNOSTICS.md)。

## 安装与运行

需要 Python 3.11 以上。按[项目说明](../../README_CN.md)准备 SDK。在仓库根目录执行以下命令。Windows 更新代码后请重新构建驱动和截图程序。

```sh
uv sync --python 3.12 --no-dev
uv run --no-sync computer-use-build
# 仅 macOS 检查辅助功能与屏幕录制权限
uv run --no-sync computer-use-permissions
```

用环境变量 `DEEPSEEK_API_KEY` 提供 DeepSeek 密钥，百炼使用 `DASHSCOPE_API_KEY`。命令行仅从 `CUA_CUSTOM_API_KEY` 读取自定义密钥。无需认证的本地服务可留空。请只使用可信服务，远程连接建议使用 HTTPS。

首次使用截图时直接内联，并在服务支持时异步上传。后续请求优先复用有效引用，上传失败继续内联。可用 `CUA_SCREEN_IMAGES=inline` 关闭文件上传。各家保留期限、清理和推理映射见[服务清单](PROVIDERS.md)。

```sh
# macOS 可从 SDK 窗口目录选择一个应用和精确标题
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --app '应用名' --title '窗口标题'

# 主显示器、前台输入、跨应用切换
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop

# 百炼单次任务
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop --provider bailian --task '描述当前前台窗口的可见内容。'

# 自定义服务，请替换为实际服务地址和模型 ID
uv run --no-sync --with 'httpx>=0.27,<1' python -m computer_use_agent.async_agent --desktop --base-url http://localhost:8000/v1 --model my-vision-model
```

默认进入交互式会话。运行中输入文本或 `/ask 问题`，后续决策会读到新消息。任务结束后发送新消息可沿用上下文。`/stop` 停止当前任务，`/new` 在空闲时清空历史，`/quit` 停止并退出。已交给操作系统的输入可能继续完成。

Windows 使用 `--desktop`，在已解锁的交互桌面上运行。请将目标窗口放在主显示器，截图只覆盖该屏。键盘输入作用于当前焦点，复杂文本可能使用系统剪贴板。普通应用可用开始菜单中的确切名称打开，`list_windows` 查询已运行应用的可见窗口。Windows 的窗口切换、访问和输入限制仍然生效。切换失败会停止本批后续输入。

**使用范围和数据**　请先用临时文稿在可监督的环境中试用。桌面模式使用全局输入，窗口或焦点变化可能使操作影响其他文稿。避免同时操作同一桌面。任务、对话历史、设备反馈、AX 树或 SDK 返回的变化及截图会发给所选模型服务。`--log-dir 目录` 可选，开启后会将含截图的完整请求、公开答复、设备回执与时序保存在本机各轮的 `session.json.gz`。日志可能包含敏感内容，请勿提交。

## Python 调用

```python
import asyncio

from computer_use_agent.async_agent import AsyncAgent


async def main():
    agent = AsyncAgent(scope="desktop")
    try:
        result = await agent.run("说明当前前台窗口中可见的内容。")
        return result["answer"]
    finally:
        await agent.aclose()


if __name__ == "__main__":
    asyncio.run(main())
```

在 Python 中，自定义服务可用 `AsyncAgent(scope="desktop", base_url="http://localhost:8000/v1", model="my-vision-model")`。如需认证，显式传入 `api_key`。

复用同一实例可继续对话。可选 `scope="window", app=应用名, title=精确标题`、`provider="bailian"`、`api_key=密钥` 和 `log_dir=目录`。用 `asyncio.create_task(agent.run(goal))` 启动，`agent.accepting` 为真时可调用 `agent.send(text)` 或 `agent.send(text, question=True)`。`agent.stop()` 后等待该任务结束。空闲时 `agent.reset()` 新建会话。`reported` 表示模型交付了答复，任务结果仍要查看实际界面或产物。

## 执行流程

1. [观察和输入](device.py)使用同一个同步 `Runtime`，用工作线程避免阻塞事件循环。决策接收当前截图和前台无障碍树。Windows 使用精简的 UIA 树，部分离屏分支、重复容器文本和详细排版可能省略。macOS 全局桌面直接使用 SDK 返回的树。附属菜单读取失败时保留主窗口控件。整树缺失时保留 SDK 缺失报告和当前截图，显式标记缺失，不沿用旧编号。macOS 连报告都缺失时返回观察错误。批内输入沿用同一决策帧，默认间隔 20 毫秒。失败时记录实际请求、错误和未发送的后续操作，不能确定效果的输入不自动重放。`issued` 统计进入 SDK 且未明确报告无效果的输入请求，实际结果以观察为准。
2. [前台循环](react.py)从 High 起步，可以直接回答或操作。`fact` 记录已确认的信息，之后每行一条操作。收到完整、正常结束的回复后才派发。操作后默认回到 Fast。Fast 单独写 `think 具体问题` 时，保留问题和交回回执，本轮不派发动作。High 需要在操作后继续判断时，首行写 `fact HIGH 笔记`，执行本批后由 High 读取新观察。`done` 返回用户答复。
3. [后台复核](progress.py)从连续第二轮 Fast 开始，最多一个任务在途，两次启动至少间隔三秒。复核只能提出建议，前台在下一个决策边界读取已完成的结果。收到 `HELP` 或连续两批出错时升至 High。用户新消息使前台重新深入判断。
4. [连续历史](history.py)只追加公开回复、真实反馈和新观察，切档不改写旧消息。按服务端用量校正估算，根据[历史压缩](#历史压缩)的阈值异步摘要已完成的旧前缀，失败保留原历史。后台调用没有设备操作权。
5. 窗口目录和前台统一使用带应用与标题的 `Wn` 引用。控件激活和坐标点击分别处理，反馈区分派发与已确认效果。桌面模式支持整栏替换，macOS 桌面还支持按原文选择。普通批次完成后重新观察。无参 `wait` 按已有界面信息选择加载保护，只采样截图确认稳定。无变化时普通原生操作和局部输入等 440 毫秒，网页、打开应用或缺少界面信息时等 900 毫秒。稳定采样共用 1000 毫秒上限，已消耗的时间计入其中。显式毫秒等待保持原义。可无歧义纠正的输出按规范写入公开历史，原始输出保留在可选归档中。

## 其他入口

完整 `live` 安装下，`openjiuwen-cua` 沿用已有的传统模型或受限操作配置，无此配置时默认进入桌面助手。可显式选择 `--async-agent` 使用全局键鼠。桌面助手和 `openjiuwen-cua --legacy` 均可[配置实时模型](../../docs/realtime.md#在悬浮窗中配置模型)。已有实时模型时可加 `--realtime` 直接进入实时模式。

## 离线验证

以下测试使用模拟传输和设备，包含从公开 Agent 入口经过实时接口到 SDK 调用边界的验证。运行时无需密钥，不会实际操作桌面。

```sh
uv run --no-sync --with 'httpx>=0.27,<1' python -m unittest discover -s computer_use_agent/async_agent/tests
uv run --no-sync python -m unittest discover -s computer_use_engine/realtime_interface/tests
```

### Windows 实机验收

构建驱动后，在空闲桌面运行下列命令。脚本用本机 .NET Framework 的 C# 编译器创建两个临时窗体，由本地模拟模型读取实际观察并发出指令。它会实际移动鼠标、点击、输入和切换前台，运行期间请勿操作桌面。脚本核对窗体事件和前台进程，结束后关闭这两个窗体。无需密钥，截图和指令留在本机。

```powershell
uv run --no-sync --with 'httpx>=0.27,<1' python tests/manual/windows_async_agent.py
```
