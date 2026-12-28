# macOS 前台优先使用聚焦启动应用

`Computer(input_mode="foreground")` 允许全局输入且驱动支持时，首次显式读取未运行的应用会优先通过聚焦启动。`computer.app(...)` 只绑定应用。已经运行的实例继续使用原窗口准备与读取流程。

```python
from computer_use import Computer

with Computer(input_mode="foreground") as computer:
    app = computer.app("com.apple.Dictionary")
    first = app.read(view="tree", full=True)
    print(first.text)
```

## 行为与边界

- 通过本机索引取得安装位置对应的本地化名称。按名称绑定时，SDK 只为已在应用目录中的安装位置补充匹配的别名。聚焦需要该名称在索引中唯一指向目标安装位置。
- 发送 `⌘Space` 后，等待聚焦自己的搜索框获得焦点。系统仍可能将前一个应用报告为前台。输入沿用全局键盘的按下和释放机制，不使用剪贴板。
- 按回车前检查当前查询、结果类别、被选中的应用名、安装位置和焦点。搜索结果中的网页、文件、帮助条目及同名歧义都不能直接触发回车。
- 快捷键已改绑、权限不足、聚焦已打开、应用未被索引或结果不匹配时，回车前可以改用 `NSWorkspace` 直接打开目标。回车派发后只等待该安装位置的进程注册。无法确认时保留不确定状态，避免重复派发。
- `Launch` 回执的 `Launched via Spotlight.` 表示从聚焦启动且确认了目标进程。若已尝试聚焦并改用原生启动，回执会写明原因。默认模式、`allow_global_input=False` 或旧驱动不会发出聚焦按键。`app.reopen()` 保留后台请求语义。
- 单独派发快捷键可用 `computer.press_key("cmd+space")` 或 `computer.press_key("cmd+空格")`。独立的全局按键进入系统当前焦点。需要自动核对搜索结果与启动状态时，使用上面的 `app.read()`。

## 本机实测

macOS 26.6.1、Apple M5 Pro、Python 3.11.16，源码为 `experimental` 的 `729b3099` 加工作树改动。使用 release 父进程驱动，构建摘要、每次启动与对照组见 [spotlight_results.json](spotlight_results.json)。应用在调用前均未运行。只退出本轮启动且已核对路径、进程编号和启动时间的应用。

| 应用 | 三轮使用的选择方式 | 聚焦启动 | 绑定到首次读取耗时范围，ms |
|---|---|---:|---:|
| 词典 | 应用编号、Bundle ID、目录显示名 | 3/3 | 699–848 |
| 时钟 | 目录显示名、本地化名称、绝对路径 | 3/3 | 759–877 |
| 字体册 | 绝对路径、应用编号、Bundle ID | 3/3 | 1655–1705 |
| 色彩同步实用工具 | Bundle ID、目录显示名、本地化名称 | 3/3 | 638–642 |
| Grapher | 本地化名称、绝对路径、应用编号 | 3/3 | 475–539 |
| 活动监视器 | 应用编号、Bundle ID、目录显示名 | 3/3 | 705–769 |
| 音频 MIDI 设置 | 目录显示名、本地化名称、绝对路径 | 3/3 | 948–995 |

共 21 次，聚焦启动 21 次，原生启动 0 次。21 次均返回非空内容，进程、窗口归属和前台状态均符合预期。每次只有一个启动执行请求，已启动实例的第二次读取没有再发起启动。聚焦路径记录了准备阶段和输入阶段的全局键盘事件，均未使用剪贴板。

计时从 `computer.app(selector)` 到首次 `app.read(view="tree", full=True).text` 返回，使用已连接的会话。跨应用合计中位数 759.40 ms，最近秩 P95 为 1668.58 ms。每个应用只有三轮，不能推断各自的 P95。聚焦新增了系统搜索和确认步骤，整次启动耗时仍高于 100 ms。早期[原生启动基线](APPLICATION_RESULTS.md)使用不同构建和样本。

前一轮同样的 21 次测试中有一次在输入后、回车前改用原生启动。该轮没有采集具体回退原因。新增测试覆盖结果刷新时短暂缺失焦点的情况，当前版本在原有时限内继续观察。禁用全局输入和默认模式各启动一次词典，均只记录原生启动。另用公开按键接口依次触发 `cmd+空格`、输入“时钟”，核对选中应用后按 `Return`，验证时钟的前台进程和窗口。

## 复测

使用[目录测试的构建步骤](APPLICATION_RESULTS.md#复现)准备驱动，并选择已被聚焦索引、尚未运行且有窗口的应用。此命令会占用全局键盘并将应用留在前台。附加 `--native` 可核验禁用全局输入的情形。

```bash
COMPUTER_USE_MACOS_DRIVER=parent .venv/bin/python tests/manual/macos_fast_foreground/spotlight.py com.apple.Dictionary
```
