# MCP 执行进度与中断恢复

一次 `computer_use` 调用可以包含多次输入。**先按执行标识核对已收到的回执，再判断尚未完成的步骤。** 后一步的拒绝、写后读取失败、脚本异常或请求取消都可能发生在输入已经生效之后。缺少回执时，先保留“可能已执行”的判断，禁止自动重放整个脚本。

## 读取本次结果

JSON-RPC 工具结果的 `_meta["computer-use"]` 保存结构化证据。使用 Python MCP 客户端时可读 `result.meta["computer-use"]`。字段按实际可用性出现，旧宿主或在脚本获准执行前就被拒绝的请求可能没有 `progress`。

| 字段 | 可以据此判断的事实 |
|---|---|
| `scriptDispatched` | 明确在分配执行号前拒绝脚本时为 `false`。缺少此字段时需核对 `progress` 和回执，不能推断已发送或已操作应用 |
| `progress` | 同一连接中这次脚本的身份、完成状态、已收到的步骤和回执摘要 |
| `receipts` | 工作进程返回的动作回执，包含原目标、动作、状态和简述。有证据时检查 `observed_control`、`impact` 与 `scope_cleanup` |
| `failure` | 未捕获的 SDK 错误，仅描述失败操作的 `code`、`target`、`effect` 及可用的影响、清理和相关回执。脚本自身的异常不构成一次 SDK 写入 |
| `failure.inputRefusal` | 有依据时，`outsideCapture` 表示点位超出捕获范围，`outsideViewport` 表示目标仍在视口之外，`notDispatched` 表示本步请求的输入未派发。此前的操作和本步准备仍可能生效 |
| `observationBlocks` | 已交付的观察文本块在 `result.content` 中从零开始的 `index` 和原文 `sha256`。有明确关联时还含 `capturedAfterAction` |
| `terminalDiagnostic` | 结果空间不足时的终止诊断。客户端应检查此字段，避免因正文装满而漏报错误，已经显示的诊断无需重复添加 |
| `terminalSuffixChars` | 正文已包含脚本终止或中途重置的诊断时，可用此字段从最后一个文本块末尾按 Unicode 码点截取诊断。未提供边界时，窗口正文和打印内容不能当作错误依据 |
| `captureNotices` | 宿主给出的历史视图或延后读取入口的编号列表。成功时依次对应正文最后几个独立文本块，失败时依次对应 `terminalDiagnostic` 或末尾文本块的最后几行 |
| `captureFloor` | 进入下一次脚本后还可能保留的最小自动观察编号。更早的编号已到期，实际可用入口以宿主交付的指引为准 |

`progress.sessionId` 标识当前 MCP 执行会话，`executionId` 标识本次脚本。两者合用来查找记录。执行号无需连续。工作进程重启或重置后 `workerGeneration` 会变化，先前保存的 Python 对象、元素编号和截图引用不再可用。

| `progress.completion` | 含义 |
|---|---|
| `running` | 服务器已受理，可能仍在启动工作进程。可继续查询 |
| `not_started` | 已受理的脚本在发送给工作进程前中断 |
| `finished` | 服务器收到工作进程的终态。仍须检查 `isError`、`stopReason`、每步结果与实际界面 |
| `unknown` | 脚本已发出，服务器未收到可靠终态。已收到的进度只能证明已知部分 |

**用户按 Esc 停止时，`stopReason` 为 `user_stopped`。** 立即停止后续桌面操作，包括为核验结果而追加的界面读取。等用户重新授权后再继续。普通 RPC 取消也可能只返回协议错误，调用方应从同一连接查回进度，无须再次执行脚本。

**调用方取消脚本时，终态与回复能否交付分开记录。** 处于 SDK 写入中的请求被取消时，服务器按原执行号通知工作进程停止，并在现有清理时限内接收已发生的步骤、回执与清理结果。如果 Esc 已发出停止通知，紧接着到达的调用取消仍会等待同一次写入报告清理进度。若服务器在此期间收到工作进程终态，进度同时标有 `completion="finished"` 和 `replyInterrupted=true`。该终态可能是脚本错误。未收到可信终态时仍为 `unknown`。两者都不表示相应操作可以重做，未确认交付的观察也不会写入 `deliveredBlocks`。

macOS 驱动声明 `nativeCancelledExecuteReply` 时，SDK 给在途的 `execute` 发送取消并立即关闭写端，让阻塞在同步检查中的原生任务也能在下一次派发前停止。SDK 暂时保留读端接收这次请求的结果，随后丢弃旧连接。输入取消后即使拿到结果也不会继续脚本。超时、断开或不完整的响应只能证明通信已结束，原生命令的 `completion` 仍为 `unknown`。没有对应请求的普通断开不会获得额外派发权限。

## 区分步骤、回执与界面

- `stepCount` 和 `steps` 记录实际到达 SDK 写入边界的步骤。每步有 `number`、`operationId`、`completion` 及可用的 `sourceId`，结尾可有 `outcome`、`failure` 和 `observationStatus`。查询、参数检查和 Python 异常均不能凭空增加写入。脚本捕获 SDK 异常后，原步骤的失败事实仍在。
- `receiptCount` 和 `receipts` 统计服务器收到的动作回执。回执的 `number` 对应本次正文中动作旁的 `#n`，`step` 在可关联时指向原步骤号。被拒的写入可以有步骤而没有回执，两组序号可以不同。用 `dispatchCount` 和可选的 `verifiedCount` 分别看已派发和 SDK 已验证的数量。业务结果仍须按任务目标核验。
- 并发写入的回执可以乱序到达。写入步骤和回执各保留最近 8 条。写入尚未结束时，即使后发的 8 步都已完成，取消仍会给原操作留出清理时间。反过来，回执先滑出记录、原生请求仍在步骤中时，`steps[].receiptNumber` 可以指出已收到的回执号。这项关联只说明已有回执，不能据此推断输入成功。
- 例如第一步已经派发，第二步报 `effect=none`，只能说明第二步的效果范围。先前回执仍有效。对于 `possible`、`partial` 或中断留下的 `unknown`，先核对原目标上的实际变化。清理失败也不会撤销已派发的操作。
- `steps[].nativeRequest` 可保留原生执行请求的 `traceId`、完成状态及已知的 `dispatch`、`cleanup`。错误回包的 `effect` 只适用于这个原生请求，不能覆盖同一步中较早的准备或先前的动作回执。请求可能用于准备，不能把一次原生返回直接计为用户所要求的输入。
- macOS 写入中途断开时，同一请求的实时派发记录或原生终态中的 `impact.effects` 都可以为 `nativeRequest.inputEventPosted=true` 提供依据。原生请求整体的派发结果仍可能是 `unknown`。它只证明输入阶段至少一次键盘或鼠标事件派发调用已返回。即使 `dispatchCount=0` 也可能已经按下按键或鼠标。修饰键、主键、配对释放及应用处理结果仍需分别核实。缺少该字段不能推断没有输入。只有准备性悬停时，查看下面的准备记录。
- 分步拖动结束或移动失败后，`nativeRequest.mouseReleasePosted=true` 表示本次清理中的鼠标释放已经发出。应用是否接受投放、清理是否完成仍需独立证据。若移动步骤已收到原生 `dispatch="partial"`，后续释放的 `verified` 回执只适用于释放步骤。恢复提示会按步骤号列出仍无对应动作回执的部分派发。
- 失败或中断的写入步骤可带 `processPreparation`。例如 `{"mouse": "invoked"}` 表示准备阶段已向目标进程发送鼠标事件。它不能证明目标应用已收到该事件，也不能据此推断随后发出了按键。`possible` 保留不确定性。这里仅按设备归纳定向鼠标和键盘准备，字段缺失时不推断是否执行过准备。
- `progress.receipts[].deliveredBlocks` 指向本次最终 `content` 中与该回执明确关联的观察文本或图像，序号从零开始，包含文本和图片在内的所有块参与编号。图像自身的 `_meta["computer-use"].capturedAfterAction` 对应回执号。此关联描述交付顺序与归属，不能单独确认因果或业务效果。
- 工具脚本内相容的写后观察会自动合并。执行中尚未采集的步骤报告 `observationStatus="not_requested"`，完成采集后按原操作号更新。未单独观察的旧步骤保留原状态。完成观察与交付内容分别记录。
- 回执关联要求同一次执行、同一来源和同一个原回执对象。显式读取确实满足待完成观察时，交付块可以归入该动作。独立刷新、重印的旧图片和未交付的内容不会归入它。后续操作在派发前失败也不改变已完成动作的归属。

## 不改变执行状态地查询

资源 `computer-use://execution/progress` 可从 `resources/list` 发现。支持 `resources/read` 的客户端可以在执行中、取消后或工作进程重启后读取。查询由服务器直接回答，不调用桌面 SDK，不启动或重置工作进程，不消费记录。

下面的 `client` 是已经初始化且仍保持原连接的 Python MCP `ClientSession`。传入从工具结果或上次查询保存的 `progress` 即可精确查询。

```python
import json
from urllib.parse import urlencode

from pydantic import AnyUrl


async def read_execution(client, progress=None):
    uri = "computer-use://execution/progress"
    if progress is not None:
        uri += "?" + urlencode({
            "sessionId": progress["sessionId"],
            "executionId": progress["executionId"],
        })
    reply = await client.read_resource(AnyUrl(uri))
    return json.loads(reply.contents[0].text)
```

- 不传参数时，`progress` 指向当前脚本或最近一次终态。如果另一条已保留的执行最近出现 `unknown`、`replyInterrupted` 或用户停止，还会返回 `interruptedProgress`。一次成功的探测不会立刻覆盖这条中断记录。根据执行标识判断它是否与本次任务有关。
- 精确查询必须同时给出两个参数。记录已经过期、连接不匹配或尚无记录时返回 `{"progress": null}`，不以其他执行代替。缺参、参数重复或执行号格式错误会导致资源请求失败。
- 已经失败的写入步骤移出明细前，如果有原生派发或输入事件证据且缺少对应的动作回执，`omittedStepPosts` 会保留相应的派发标记。标记只说明本次执行中更早的步骤，不能据此推断目标或完成状态。仍在执行中的步骤可能随后收到动作回执，不计入这组标记。
- 每个连接保存当前执行及最近 16 条终态，每条最多保留最后 8 个步骤和最后 8 份回执，累计数量覆盖本次已接收的全部记录。进度摘要不含脚本、原生命令参数、截图或日志路径。目标名称、控件标识和回执简述仍可能包含敏感信息。
- 这些记录仅保留在当前服务器连接的内存中。关闭 stdio 连接、服务器进程退出后，新连接无法查回记录。需要跨连接恢复的宿主应按自身的数据保留要求保存已收到的证据。进度资源不提供历史截图或可重新绑定的元素。
- 无法读取资源时，可在确需重置的情况下调用 `computer_use_reset`。回复会携带可用的 `progress` 和 `interruptedProgress` 并提示中断情况。**重置会清空 Python 变量与旧引用**，可能终止当前脚本，无法回滚已发生的输入。

## 交付预算与参考客户端

单次返回的内容块预算为 8 MiB、128 块、256 KiB UTF-8 文本，按内容块核算。发布时为后续回执等内容预留空间。若错误正文无法追加，服务端会尝试合入末尾文本块或带标记地缩短显式打印内容，必要时保留 `terminalDiagnostic`。程序应同时检查元数据和正文。

树或图像暂时放不下时，按正文给出的真实变量名通过 `captured_observation_1.read_details()` 分页，或用 `print_image(captured_image_1)` 取回原帧。只有回复明确给出入口时才可使用。它们属于该工作进程，图像续取共享 32 MiB 保留预算，旧条目可能被淘汰。续取不会获取新界面。

`route_task` 联合执行和确认读取，按同一 `sessionId`、`workerGeneration` 和保留下界汇总这些入口。宿主保留最近 128 个自动观察，重置后可能重用变量名。入口超过四条时，路由展示最早和最晚各两条及中间省略数。原始工具回复仍保留实际内容。旧视图只能读历史证据，不能用其中的旧元素编号继续操作。

脚本中先前的步骤可能已发出输入事件或派发原生请求，但尚无对应的动作回执。后一步的拒绝或读取失败只说明这一步的结果。此时 `route_task` 会保留效果未知并提示先观察。其他脚本的恢复记录只说明原执行的情况，不能替代本次任务的验收。见[跨步骤验证](../../tests/regression/agent/test_routed_diagnostics.py)。

脚本也可能自己捕获断连异常，打印处理结果并正常结束。此时即使工具成功、`completion` 为 `finished`，仍要比对原生事件与回执。[参考客户端](../../computer_use_agent/outcome.py)为没有对应回执的派发保留一次提示，提醒模型先查看接收方，再决定下一步。原始回复和脚本成功状态保持不变。仅有定位准备不会被写成输入已发出。下一次独立调用不沿用这条提示。见[异常由脚本处理的对照](../../tests/regression/agent/test_client_interruption.py)。

参考客户端的 `McpConnection` 记录当前脚本发往原连接的 JSON-RPC 请求号。本地等待超时或任务取消时，客户端尽力向该请求发送 `notifications/cancelled`。通知无需下一次脚本来触发，也没有停止确认。发送受阻时仍保留恢复路径。

下一次普通调用前，客户端在原连接上等待恢复重置。自动重置通过请求元数据 `computer-use-recover-request` 指定原请求号。服务端仅对匹配的执行进行恢复，遇到另一条已获准执行的脚本时保留其状态。服务端核对记录的 `sessionId` 和 `executionId` 后才附上 `progressRequestId`。请求号只用于关联，同一数字在另一条连接上没有关联意义。

原请求的 `unknown` 记录或已完成但回复丢失的 `finished` 记录会单独附在下一条结果的 `interruptedProgress` 中。旧宿主缺少请求号时只沿用 `unknown` 提示。丢失回复中的内容块索引不会挂到新观察。新调用只执行自己收到的脚本。`ComputerUseToolkit` 的 `ToolOutput.data` 提供原始 `mcp_result`、可用的 `execution_progress` 和 `interrupted_progress`。模型可见文本会提示中断、已知派发数量和仅适用于末步的拒绝，避免误读为整段脚本都未生效。

**清理超时也能取回原回执。** 如果本次调用在自动重置时就失败，本次脚本尚未发送。此时先看 `interrupted_progress` 中的原执行号、派发和确认数。清理可能还在继续，不能据此重放。后续自动清理仍核对原请求号，已经交付的旧回执不会再次附在新脚本上。显式重置也会把匹配的旧进度与清理错误分开交付。见[丢回复后清理超时的回归](../../tests/regression/agent/test_client_interruption.py)。

**按下 Esc 后停止当前桌面任务。** 参考客户端在同一轮收到本次执行的 `user_stopped`，或者按同一连接和原请求号追回本轮停止证据后，拒绝后续操作脚本。读取进度、必要的清理和显式重置仍然可用。普通界面文字不触发该行为。新用户请求开启新的活动范围，不继承上轮的停止状态。见[停止与重置回归](../../tests/unit_tests/agent/test_turn_stop.py)。

**区分未发出和丢答。** 例如清理失败时，等待清理的那段新脚本未发出。若还没有分配执行号，当前请求没有 `progress`。已经保留执行号但执行进程没启动时，查该执行的 `completion=not_started`。回复丢失时可核对[路由结果与本次派发](route-output-linux-click.md)，检查原请求的执行号与进度。见[执行前拒绝回归](../../tests/regression/compatibility/test_mcp_unsent_script.py)。

**连续中断时逐条核对。** 客户端可能已经取回上一次进度，下一次回复又在送达前中断。对同一连接，客户端将尚未交付的恢复记录附在随后收到的一次结果中。它与服务器端的进度查询分别计数。

| 返回元数据 | 参考客户端 `ToolOutput.data` | 含义 |
|---|---|---|
| `progress` | `execution_progress` | 当前脚本，若本次只取回旧记录则可能没有新脚本 |
| `interruptedProgress` | `interrupted_progress` | 刚取回的最近一条旧记录 |
| `earlierInterruptedProgress` | `earlier_interrupted_progress` | 更早的旧记录，由早到晚，和上一项合计最多 16 条 |
| `omittedInterruptions` | `omitted_interruptions` | 超出的条数 `count`、已知下界 `dispatchCount` 与 `verifiedCount`。省略的记录含用户停止时保留 `userStopped`。无对应动作回执的已知派发还可保留 `inputEventPosted`、`mouseReleasePosted`、`partialDispatch` 和 `requestDispatched` |

`omittedStepPosts` 和 `omittedInterruptions` 只保留有证据的派发标记。`partialDispatch` 表示至少一项原生请求报告了部分派发。`requestDispatched` 表示原生 `execute` 命令报告了 `dispatched`，这条命令可能只负责准备，无法单独证明主键已经按下、目标收到输入或操作已经完成。`inputEventPosted` 和 `mouseReleasePosted` 需要各自的事件记录。标记可能来自不同操作，不增加动作回执计数。

例如连续三次回复丢失，下一次仅查询界面。三条旧记录的执行号各自独立，前两条在列表中，第三条在单条记录中。本次界面不能补作那三次操作的写后观察。断开连接后，客户端没有办法从新会话恢复旧记录。

若停止通知在新一轮才送达，客户端会核对原连接、请求、会话和所属的用户轮次。确认所有停止都来自已结束轮次时，恢复提示说明用户曾停止旧请求、禁止重放旧动作。当前用户发起的新任务仍能继续。只要有一项停止属于本轮或无法确认归属，即使仅剩省略摘要，也沿用停止提示。本轮执行自身的停止始终有效。

参考客户端裁剪工具历史时校验观察块的索引和原文摘要，保留同一错误回复内的回执、打印内容和诊断。缺少应用或窗口身份的局部元素树可以按预算截短，不跨调用合并。旧宿主未提供 `observationBlocks` 时，只能按原有应用或窗口标题与树格式识别，不能提供同等的来源保证。

## 验证范围

以下测试覆盖 SDK 合成输入、真实 stdio 往返以及参考客户端收到的文本与历史。在项目测试环境中可运行以下命令。

```sh
uv run pytest tests/regression/compatibility/test_mcp_execution_progress.py \
  tests/regression/compatibility/test_mcp_action_receipts.py \
  tests/regression/compatibility/test_mcp_popup_delivery.py \
  tests/regression/compatibility/test_mcp_output_preparation_budget.py \
  tests/regression/compatibility/test_mcp_worker_failures.py \
  tests/regression/agent/test_agent.py \
  tests/regression/agent/test_client_interruption.py \
  tests/unit_tests/agent/test_tree_boundaries.py \
  tests/unit_tests/agent/test_error_observation_history.py \
  tests/unit_tests/agent/test_outcome.py
```

在 macOS、Python 3.11.16、MCP 1.30.0 和 openJiuwen 0.1.19.post3 下，已验证启动前中断、派发后清理失败、取消后先探测再查询、工作进程断连、迟到回复、用户停止、记录淘汰、跨连接隔离、满额输出及错误历史保留。另用合成的 0、1、3、10 份回执前缀各重复三次取消，再探测、按原标识查询并连续重置两次。该组验证未向真实桌面发送输入。它不能证明某个应用已完成业务动作、进程中断后没有额外效果或其他平台的原生取消行为。

相关实现见 [进度记录](../../interface_adapter/mcp/progress.py)、[执行会话](../../interface_adapter/mcp/session.py)、[资源读取](../../interface_adapter/mcp/preview/resources.py)、[结果转换](../../computer_use_agent/toolkit.py) 与 [历史裁剪](../../computer_use_agent/history.py)。
