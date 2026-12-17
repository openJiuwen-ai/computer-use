# <img src="docs/assets/readme/logo.webp" width="46" height="46" alt=""> openJiuwen Computer&nbsp;Use

让 Agent 用 Python 操作 **macOS、Windows 和 Linux** 上的桌面软件。它可以按名称找到控件，在画布上选点，再读回窗口核对结果。

简体中文 · [English](README.md)　｜　[快速开始](#快速开始) · [介绍](#介绍) · [三种接入方式](#三种接入方式) · [评测结果](#评测结果)

## 快速开始

在要操作的电脑上登录并解锁桌面，把这句话发给能安装软件、配置 MCP 的 Agent。

```text
请为当前 Agent 安装
openjiuwen-computeruse[mcp]==0.1.0b1
并通过 stdio 接入 computer-use-mcp，再用
computer_use 列出本机正在运行的应用。
```

看到自己已经打开的应用名称，就完成了第一次桌面观察。[手动配置 MCP](#mcp) · [平台与权限](#平台与权限)

## 介绍

模型决定下一步做什么，Computer Use 把这一步落实到具体窗口。Agent 可以从同一次观察中取得控件和截图，用元素编号或图像坐标确定目标，操作后再检查界面发生了什么变化。

[选一篇笔记，查看无障碍树](#如何读取电脑界面) · [比较一段 Python 的三次运行](#程序化调用)

想亲手改笔记、看无障碍树随输入更新，或改几行 Python 再运行，可以下载演示文件，用浏览器打开。无需安装 SDK。[交互演示（单个 HTML 文件）](docs/demos/computer-use.html) · [离线 ZIP](docs/demos/computer-use.zip)

### 如何读取电脑界面

`app.read(view="both")` 同时返回窗口截图和无障碍树。树给出控件的角色、名称和值，引擎利用控件边界、包含关系和行列对齐来压缩树。遇到画面里的文字，还可以通过 OCR 取得它在截图中的位置。

**选一篇备忘录**，展开看 Agent 在这个窗口里读到的标题和正文。

<details>
<summary>早班交接</summary>

```text
31 text field 笔记标题, Value: 早班交接
32 text area 笔记正文, Value: "今天的拣货单已放在打印机旁。\n交班前再核对一次箱数。"
```

交接事项分两行，树中的 `\n` 保留了正文的换行。

</details>

<details>
<summary>补给清单</summary>

```text
31 text field 笔记标题, Value: 补给清单
32 text area 笔记正文, Value: 咖啡豆、便签和备用电池。
```

在这篇笔记末尾加上「黑笔」后，再读同一个编辑区，编号仍是 `32`。

```text
32 text area 笔记正文, Value: 咖啡豆、便签、备用电池和黑笔。
```

<p><picture>
  <source media="(max-width: 650px)" srcset="docs/assets/readme/notes-zh-mobile.webp">
  <img src="docs/assets/readme/notes-zh.webp" alt="备忘录的文件夹、笔记列表和正文，以及同一窗口的无障碍树。正文编辑区和树中编号 32 的条目同时高亮。">
</picture></p>

</details>

### 如何操作

**你要点哪个目标？** 展开一个目标，看 SDK 怎样定位这次点击。

<details>
<summary>工具栏里的「导出」按钮</summary>

按钮在无障碍树中有名字，可以直接按名称操作。

```python
app.element("导出").click()
```

</details>

<details>
<summary>四键键盘电路板右下角的安装孔 H2</summary>

如果编辑器只把画布暴露为一个控件，就在窗口截图里定位安装孔。这张示意画布为 840 × 410 像素，H2 的中心在 `(694, 300)`。

<img src="docs/assets/readme/macropad-h2.webp" width="630" alt="四键键盘的电路板示意图。水平、垂直两条准线在右下角安装孔 H2 相交。">

```python
app.read(window=window_ref, view="both")
point = app.point((694, 300), window=window_ref)
app.click(at=point)
```

这里的 `app` 与 `window_ref` 来自已选定的应用和窗口。坐标从**这张截图**的左上角量起，SDK 将选点映射回原窗口。点击回执记录输入派发情况，再次读取窗口可以核对选中状态。[窗口定位与输入接口](docs/mcp.md#python-sdk)

</details>

<p><picture>
  <source media="(max-width: 540px)" srcset="docs/assets/readme/desktop-actions-mobile.webp">
  <img src="docs/assets/readme/desktop-actions.webp" alt="折纸指针、玻璃窗口和坐标底板的分解图。SDK 先读取窗口，再从截图建立定位点，最后点击。">
</picture></p>

### 程序化调用

一次 `computer_use` MCP 调用可以执行整段 Python。下面的程序同步导出设置，读到值相同就执行 `continue`，最后读回整个窗口。这里的 `app` 已绑定「导出设置」，字段编号来自该窗口的观察。

```python
target = {531: "release", 532: "png", 533: 1440}

for ref, value in target.items():
    field = app.element(ref)
    text = str(value)
    if field.read_text().text == text:
        continue
    field.type_text(text, replace=True)

print(app.read(view="tree").text)
```

起始设置为 `draft / png / 1080`。**每轮会写几个字段？** 选一轮看运行记录。

<details>
<summary>第一次同步</summary>

**4 次读取，2 次写入。** 文件名前缀 `531` 从 `draft` 变为 `release`，长边 `533` 从 `1080` 变为 `1440`。格式 `532` 已是 `png`，循环直接跳过。第 4 次读取是最后的整窗读回。

</details>

<details>
<summary>保持目标不变，再运行一次</summary>

**4 次读取，0 次写入。** 三个字段都执行了 `continue`，循环结束后仍会打印窗口。

```text
0 window 导出设置
	531 text field 文件名前缀, Value: release
	532 text field 格式, Value: png
	533 text field 长边 (px), Value: 1440
```

</details>

<details>
<summary>接着把目标长边改成 1080 × 2</summary>

**4 次读取，1 次写入。** 把代码中的 `533: 1440` 改为 `533: 1080 * 2`。Python 先算出 `2160`，只有长边需要更新。下面是最后一次读回的节选。

```text
533 text field 长边 (px), Value: 2160
```

</details>

[看前两轮的单步动图](docs/assets/readme/program-zh.gif) · [下载可编辑 Python 的演示（HTML）](docs/demos/computer-use.html)

如果用户已明确要覆盖同一窗口中的两个值，且两项互不影响，可以让 SDK 合并适用的写后观察。每次输入立即执行，各自返回回执。

```python
with app.batch() as group:
    app.element(531).type_text("release", replace=True)
    app.element(532).type_text("png", replace=True)

last = group.last_result
print(last.status, last.observation_status)
```

上例直接使用同一窗口已交付的控件编号。也可以在块外取得两个 `Element` 再操作。下一步依赖实际结果时，先显式读取。块内访问 `group.last_result` 也会完成待执行的读取。后续失败不会撤销已完成的输入。遇到可能已派发的动作，先核对原目标，再决定是否重试。参见[一次调用中的多步操作与延迟结果](docs/mcp.md#多步操作与延迟结果)。

可以用 `control.state_in(observation)` 查看上次观察到的勾选状态，无需重新查询。
如果应用会给出本单特有的凭证，`status.read(until_text=expected, timeout_ms=1800)` 可以在原控件内等待，
只返回最后一次观察。若应用会更换提示文字控件，优先绑定包含它的稳定状态区。
仍需核对内容，等待结束时可能还是旧值。

### 每天早班的拣货单

仓库每天都要在桌面进销存里筛出待发货订单、按货位排序、核对库存并出单。第二天换了订单，同样的步骤可以复用，缺货的那一行则需要单独判断。

<details>
<summary>第二天换了一批订单，筛单规则相同</summary>

**Compile** 可以把验证过的筛单、排序步骤保存为带参数的方法。下一班传入新的日期，整批订单复用同一流程，减少逐步规划和模型调用。源码 SDK 中的 `computer.document("compile")` 提供方法编写与验证指南。[流程编译设计](https://gitcode.com/openJiuwen/computer-use/issues/4)

</details>

<details>
<summary>三行订单里，有一行库存不足</summary>

放映示例把缺货行标为待复核，其余两行继续出单。**Decisions** 提案描述了如何把这一处判断交给决策模型，然后继续处理同一批订单。[任务委托设计](https://gitcode.com/openJiuwen/computer-use/issues/5)

</details>

**桌面操作实录** · 视频待补充。

## 三种接入方式

| 你手上已有的能力 | 选择 | 第一项可以验证的结果 |
| --- | --- | --- |
| Agent 支持 MCP 工具 | [Computer Use 引擎 · MCP](#mcp) | 让现有 Agent 列出本机应用 |
| 希望直接下达自然语言任务 | [Computer Use DeepAgent](#computer-use-deepagent) | 让自带的 Agent 读出计算器的显示值 |
| Agent 已经能执行 Python | [Python SDK](#python-sdk) | 在原有代码执行器里读取桌面 |

### MCP

在目标电脑的 Python 虚拟环境中安装服务。[PyPI 测试版](https://pypi.org/project/openjiuwen-computeruse/0.1.0b1/)

```sh
python -m pip install "openjiuwen-computeruse[mcp]==0.1.0b1"
```

使用 `mcpServers` 格式的客户端可采用下面的配置。把 `command` 换成已安装程序的绝对路径。macOS 和 Linux 可用 `command -v computer-use-mcp` 查询，Windows PowerShell 可用 `(Get-Command computer-use-mcp).Source`。

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use-mcp",
      "args": [],
      "env": { "PYTHONSAFEPATH": "1" }
    }
  }
}
```

重新连接客户端后，让 Agent 用 `computer_use` 列出正在运行的应用。工具接受 Python 代码，变量可在同一会话的多次调用间保留。[MCP 客户端配置指南](docs/mcp.md#3-接入自己的-agent)

### Computer Use DeepAgent

```sh
python -m pip install "openjiuwen-computeruse[agent]==0.1.0b1"
computer-use-agent --init-config
```

在命令生成的配置文件中填入模型提供方、API 地址、密钥和模型名称，选择支持工具调用和图片输入的模型。打开计算器后，试一个能当场核对的任务。

```sh
computer-use-agent "读取已打开的计算器窗口，告诉我当前显示的数值。"
```

在 openJiuwen 应用中也可以通过 `invoke()`、`stream()` 或 `Runner` 提交任务。[DeepAgent 接入指南](docs/deepagent.md)

### Python SDK

将 SDK 装入 Agent 已有的 Python 环境，让代码执行器在目标电脑已登录的图形桌面会话中运行。

```sh
python -m pip install "openjiuwen-computeruse==0.1.0b1"
```

```python
from computer_use import Computer

with Computer() as computer:
    for app in computer.list_apps():
        if app.is_running:
            print(app.display_name)
```

[SDK 接口与参数](computer_use_engine/__init__.pyi) · [窗口定向拖动与视觉反馈](docs/mcp.md#拖动与视觉反馈)

### 平台与权限

SDK 和 MCP 支持标准 CPython 3.11–3.15，DeepAgent 支持 3.11–3.13。在安装环境中运行 `computer-use-permissions` 可检查桌面访问条件。

<details>
<summary>查看 macOS、Windows 和 Linux 的运行条件</summary>

| 平台 | 运行条件 |
| --- | --- |
| macOS | macOS 14+，Apple 芯片或 Intel。在「隐私与安全性」为 **Jiuwen CUA** 启用辅助功能，截图还需要屏幕录制权限。`computer-use-permissions --request` 可打开授权引导。 |
| Windows | Windows 10 1903+ 或 Windows 11，x64，安装 .NET Framework 4.8 或 4.8.1。 |
| Linux | 基于 glibc 的 x86_64 或 ARM64 桌面，需系统 Python 3.11+、PyGObject、AT-SPI 2、会话 D-Bus、X11 与 xkbcommon 库。截图和模拟输入使用 X11。Wayland 下可读取无障碍树并执行应用提供的无障碍动作。 |

按平台、架构和 glibc 版本选择 wheel。Debian 13 的 AT-SPI 已验证，Debian 12 自带版本在枚举应用时可能超时。[依赖与源码构建](docs/build-from-source.md)

</details>

<details>
<summary>项目结构、开发与贡献</summary>

| 组件 | 在一次操作中的职责 |
| --- | --- |
| [DeepAgent](computer_use_agent/agent.py) · [工具集](computer_use_agent/toolkit.py) · [CLI](computer_use_agent/cli/main.py) | 管理模型调用、会话和任务规划。 |
| [MCP 服务](interface_adapter/mcp/server.py) | 在 stdio 工具中运行 Python 并保留会话变量，兼容的宿主还可以[显示窗口预览](docs/mcp.md#在-mcp-apps-宿主中显示窗口预览)。 |
| [Python 引擎](computer_use_engine/) | 维护目标、观察、输入与回执。每次工具执行的 JSONL 日志位于 `~/.computer-use/logs`。 |
| [平台驱动](os_adapter/) · [环境准备](scripts/native.py) | 把 SDK 调用落实到各平台的原生窗口和输入机制。 |

欢迎提交 Issue 和 Pull Request。原生驱动变更请附本机构建说明。引擎层应独立于 Agent 框架，新增行为请附单元测试或可复现的探针脚本。[开发与打包](PACKAGING.md)

</details>

## 评测结果

### OS-Omni v1

项目使用 **Jiuwen CUA + DeepSeek V4.1 Flash**，在三个桌面平台各测试 48 项任务，共完成 **98 / 144 项（68.1%）**。下图每格代表一项任务，深色表示已完成。

<img src="docs/assets/readme/os-omni-tasks.webp" width="620" alt="macOS 完成 31/48 项，Windows 完成 25/48 项，Linux 完成 42/48 项。">

| 平台 | 完成 / 总数 | 完成率 |
| --- | ---: | ---: |
| macOS | 31 / 48 | 64.6% |
| Windows | 25 / 48 | 52.1% |
| Linux | 42 / 48 | 87.5% |

项目在 macOS 上允许使用无障碍树和终端，31 个通过项中有 1 项通过直接写入应用数据库完成。OS-Omni 官方模型成绩采用截图协议。[OS-Omni 任务与评测协议](https://os-copilot.github.io/OS-Omni-Home/)

### OSWorld v1.0 · OSWorld-Verified

论文报告 **93.5%**。被评测的是由 **openJiuwen agent-core 与 Claude Opus 5** 组成的完整 Agent 系统。它在 Ubuntu 上运行 361 项任务，每项最多 100 次 GUI 操作。评测器允许部分得分，合计 **337.71 / 361 分**。[论文实验设置与结果](https://arxiv.org/html/2611.36988#S5)

---

[GitHub](https://github.com/openJiuwen-ai/computer-use) · [GitCode](https://gitcode.com/openJiuwen/computer-use) · [PyPI](https://pypi.org/project/openjiuwen-computeruse/) · [Apache 2.0 许可证](LICENSE) · [开源软件声明](OPEN_SOURCE_SOFTWARE_NOTICE.md)

本产品仅提供流程编排能力，AI 模型由用户自行接入。用户在具体业务场景中使用 AI 模型时，需自行承担欧盟 AI 法案等相关合规义务。
