# 一次委托，模型和宿主分别调用什么

[回到整体方案](browser-unified-execution.md) · [查看业界调研](browser-industry-research.md)

## 主模型给目标，执行模型给动作

WorkSwarm 试点只改变了网页任务的执行者。用户仍然照常说“给小林选深蓝色礼盒，写上给小林，到结算预览就停”。主 Agent 一次给出任务与停止条件。

```json
{
  "name": "task_tool",
  "arguments": {
    "subagent_type": "cua_agent",
    "task_description": "在指定商品页选深蓝色礼盒，贺卡填“给小林”。核对颜色、寄语和含运费总价，预算 200 元。到结算预览就停，不提交。"
  }
}
```

第一次不传恢复编号。执行者交回做了什么、页面显示什么、在哪里停下。主 Agent 还要看任务是否超时，不能只看工具有没有返回成功。

## 执行模型怎样用一个工具选色

下面每行都是一次 `browser_action` 的参数。标识取自当前回执，不能跨页面照抄。

```jsonl
{"kind":"snapshot"}
{"kind":"type","targetId":"T","documentId":"D","target":{"by":"ref","snapshotId":"S","ref":"e3"},"text":"给小林"}
{"kind":"click","targetId":"T","documentId":"D","target":{"by":"intent","within":"礼盒颜色画布","query":"深蓝色"}}
```

第一行返回快照。T 是标签，D 是文档，S 是快照，e3 是本次快照里的贺卡输入框。第三行如果直接找到了选项并完成点击，接着读网页核对。只有返回 `needs_grounding` 和局部图时，才用这次的 `continuation` 和图内坐标补回原动作。

```json
{"kind":"continue","continuation":"K","x":135,"y":10}
```

坐标只对那一张图有效。看不清就放弃补点。提交前应在结算页独立核对颜色、寄语和总价，遵守用户要求停在预览。

## 读商品图、检查选图窗口各用什么

这两种请求互相独立。第一行读取网页里已显示的商品图。第二行检查本地选图窗口，须在 Mac 有窗直连会话中单独开启。它自己负责触发控件，只需给当前可见的选图入口，不要提前点同一个按钮。

```jsonl
{"kind":"inspectImage","target":{"by":"ref","snapshotId":"S","ref":"i1"}}
{"kind":"checkFileChooser","target":{"by":"ref","snapshotId":"S","ref":"e7"}}
```

`i1` 是图片，返回的裁图只供阅读。`e7` 是控件，SDK 核对空文件框和原窗口，触发后只取消对应系统面板，再检查页面没有选中文件。没有通用文件访问权限。

## 宿主怎样选择接入方式

- **自有任务循环**可以直接调用 Python 的 `BrowserSession.perform(action, timeout_ms=15000)`。一次请求一个动作，宿主持有同一个会话，管理权限和整项任务的总时限。
- **已有 MCP 客户端**可以运行 `python -m computer_use_mcp --browser-headless --browser-backend cdp`，调用同一个 `browser_action`。无头模式不操作桌面。
- **采用参考 Agent**时，用 `AgentConfig(browser=True, browser_backend="cdp")` 注册工具。Mac 的有窗选图检查另需 `browser_chooser_cancel=True` 和已授权驱动。

直连 CDP 安装 `.[cdp]` 并准备本机 Chrome。默认 Playwright 后端安装 `.[browser]`。使用 MCP 时把 `mcp` 加到所选依赖组。SDK 的浏览器模式可由其他宿主独立使用，不要求产品实现 JiuwenSwarm 的委托工具。

## 谁能指定已登录的页面

用户已同意在指定标签上继续操作，且本机 Chrome 允许连接时，受信宿主可用下面的 Python 接口读取原页。四个参数由宿主取得并传入，模型无须接触调试地址。这里的文档标识来自主框架的 `loaderId`，来源包含协议、主机和端口。

```python
from computer_use.browser import BrowserSession

def read_existing_page(endpoint, target_id, loader_id, origin):
    with BrowserSession(
        backend="cdp", endpoint=endpoint, target_id=target_id,
        expected_document=loader_id, expected_origin=origin,
    ) as session:
        return session.perform({"kind": "snapshot"})
```

同一会话可继续操作原文档。如果标签、文档或来源变化，宿主应停止并重新确认。退出会话会断开连接，保留原标签。需要通过 MCP 提供这项能力时，由宿主在进程内配置 `computer_use.browser.worker.BrowserWorker`，使用相同的四个连接参数。

## 收到什么结果必须停

| 回执 | 接下来的动作 |
|---|---|
| `notDispatched` | 没有派发输入。检查原因，只有证据足够时才重新定位 |
| `needs_grounding` | 模型在剩余时限内为当前图补一个点，沿用原动作号 |
| `dispatched` | 事件已发出。读回颜色、寄语、文件数等实际结果 |
| `writesBlocked=true` | 本会话限制写入。按 `uncertainActionId` 找到待核实动作，在授权范围内只读核对。换动作号、后端或会话不能当作重试许可 |

宿主仍需记录跨会话待核实的业务操作。无法确认时，把已做步骤、最后证据和待确认问题交回。

[完整动作字段](browser-agent-interface.md) · [直连 CDP 覆盖范围](browser-cdp-scope.md)
