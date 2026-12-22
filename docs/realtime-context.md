# 实时多模态上下文接入

[独立 Agent](deepagent.md) · `experimental`

公共入口是 `computer_use_agent.realtime_context`。采集端写事件，模型与执行器按自己的进度读取快照。核心库可直接跑下列样例，无需启动桌面、网络或推理服务。传给现有 `create_agent` 时需要安装项目的 agent 依赖。已在 openJiuwen 0.1.20 上验证窗口处理接口。

## 1. 回放一段输入

下面是完整的离线例子。实际接入时换成采集模块提供的 PNG、JPEG 或 WebP。编码字节在发布后必须保持不变。所有时间用 `now_ms()` 所在的单调时钟，其他进程的采集端要先换算到同一时间轴。

```python
from io import BytesIO
from PIL import Image
from computer_use_agent.realtime_context import (
    Budget, Config, Control, Frame, Pointer, ReferenceMarker, Scope, Speech,
    now_ms, open_session,
)


def png(color):
    buf = BytesIO()
    Image.new("RGB", (320, 200), color).save(buf, format="PNG")
    return buf.getvalue()


scope = Scope("laptop", "board", 1)
session = open_session("demo", scope=scope, config=Config(frames=12))
for event in [
    Frame(scope, 180, "F1", png("white")),
    Pointer(scope, 180, 80, 60, "user"),
    Frame(scope, 460, "F2", png("lightgrey")),
    Pointer(scope, 460, 240, 140, "user"),
    Speech(scope, 720, "utterance-1", 1, "打开这张卡", (0, 540),
           focus=(150, 210), final=True),
]:
    result = session.publish(event)
    assert result.accepted, result.reason

first = session.snapshot()
assert [i.frame.frame_id for i in first.images] == ["F1", "F2"]
marker = ReferenceMarker()
parts = first.content(marker=marker)
session.publish(Frame(scope, 910, "F3", png("skyblue")))
latest = session.snapshot(since=first.cut)
assert [i.frame.frame_id for i in latest.images] == ["F1", "F3"]
assert session.is_current(first.basis)
session.publish(Control(scope, 950, "pause"))
session.publish(Control(scope, 960, "resume"))
assert not session.is_current(first.basis)
session.close()
```

## 2. 对接生产者

| 输入 | 约定 |
|---|---|
| `Scope(source, window, generation)` | 一次会话绑定一个窗口实例。重建、换窗或换桌面时关闭旧会话并新建，禁止把旧坐标直接移到新窗口 |
| `Frame` 与 `Pointer` | 使用原图左上角为原点的像素坐标。裁剪、移动或缩放后先换算坐标，给对应帧与指针传入相同的 `mapping` 版本。只用 `actor="user"` 配对 |
| `Speech` | `at_ms` 是该转写事件时间，`span` 是原话的起止时间，`focus` 是可选指代词区间。按片段传入递增的 `revision`。时钟不可比时设 `aligned=False`。草稿不会被当作定稿发给模型 |
| `Text`、`Goal`、`Control` | 新文字或新定稿会使旧请求失效。Agent 确认语义目标后写入递增的 `Goal.version`。`pause` 和 `stop` 锁定暂停状态，只有 `resume` 可恢复。控制事件不会自动中断已发出的脚本 |
| `Observation` 与 `Receipt` | 前者是附带 `frame_id` 或 `call_id` 的观察。后者记录工具阶段与效果。确认实际业务结果后，按同一 `call_id` 发布 `Receipt(scope, now_ms(), call_id, "returned", "confirmed")`。只有证明确实没有输入才使用 `none` |

检查每次 `publish` 的 `accepted` 和 `reason`。同一事件重试复用 `event_id`，去重仅保证在保留窗口内有效。图片、事件和未决回执有独立上限。不能因为回执丢失自动重放点击。达到 `pending_limit` 应先核实未决操作。

## 3. 读取与订阅

```python
async def listen(session, handle, cursor=0):
    kinds = {"speech.final", "text", "control", "goal", "receipt", "observation"}
    async for notice in session.subscribe(after=cursor, kinds=kinds):
        if notice.upto <= cursor:
            continue
        view = session.snapshot(since=cursor, budget=Budget(images=1))
        await handle(view, resync=view.gap)
        cursor = view.cut
```

快照固定 `cut` 之前的状态，`changes` 只返回增量。画面变化只记 ID，图像数据由 `images` 提供。两个消费者各自保存游标，订阅允许合并通知。`gap` 表示旧事件已淘汰，应从状态重新同步。进程重启后不能沿用旧游标。

`snapshot().content()` 输出普通多模态请求内容块，默认使用原图。传入 `marker=ReferenceMarker()` 时用 Pillow 在副本上标记指向位置，画面足够大时在上方附局部放大图。复用同一个 marker 只保留上次标记图，逐次检查字节预算，任务结束后释放它。读完即释放调用方持有的快照。会话上限不包括调用方持有的快照、编码副本或模型历史。

## 4. 接入现有 Agent

```python
from computer_use_agent import create_agent

async def ask(model, session, query):
    async with create_agent(model, realtime=session) as agent:
        return await agent.invoke({"query": query})
```

`realtime` 由宿主创建和关闭。每个 Agent 同时运行一个任务轮次，不同实例可共享一个会话。默认使用两张图、合计最多 8 MiB 编码图像，可在 `open_session(..., budget=Budget(...))` 调整。`on_event` 的 `realtime_request` 提供请求编号、事件序号和入选帧 ID，只代表请求构造，不能据此推断服务端消费。

窗口范围只限制注入的事件。宿主仍需独立约束工具可访问的应用和窗口。执行前用 `is_current` 复核意图，实际输入仍受 SDK 的窗口、控件、图像交付及权限校验。遇到用户停止，应同步通知现有取消通道。仅更新会话无法撤回已派发的操作。

使用 `create_agent(..., tools=[...], include_desktop_tools=False)` 可以只公开宿主工具。自定义工具的授权、意图复核和回执仍由宿主负责。

不传 `realtime` 即沿用原流程。评估时分别核对出站图片、工具回执和最终应用状态，可运行 `python -m pytest -o addopts= tests/unit_tests/test_realtime_context.py tests/unit_tests/agent/test_realtime_adapter.py` 复查离线契约与请求适配。

## 5. 指代实验

用户说「这款」时指向一副耳机，等模型收到请求时，指针可能已经移到旁边。用同一组页面帧、指针事件和语音词段分别构造两次请求。一次只给最新画面和指针，另一次保留指代发生时的位置。在线模型调用受限的 Mac 计算器按键工具，核对输入回执和独立读回的三副总价。

在 Apple 中国官网与[京东选购指南](https://dir.jd.com/guide/jd-geo-guide-lan-ya-er-ji-ting-ge-zhui-ju-300-500-yuan-v1)各测三组。按场景最终验收结果统计，两页只看最新帧各通过 1/3，按指代时间对齐各通过 3/3。京东 OPPO → 华为一组采用逐键补测，其余场景均为首次结果。

![Apple 中国官网与京东选购指南的六组实测，京东反向组采用逐键补测](assets/realtime-context-results.png)

**首轮记录与补测说明**

京东首轮 P0 的商品指代正确 3/3，计入计算器回执和最终显示后通过 2/3。OPPO → 华为一组选择了 359 元，但整批按键回执缺失，独立截图只显示 `359×`，原因尚未确定。实验宿主增加逐键记录后，沿用相同的模型、指令和输入补测，7 次按键均有回执，计算器显示 1,077 元。补测不增加场景数。

商品页面为实际截图，指针位置与语音词段时间由脚本给定。实验只检验上下文选择对指代的影响，未验证真人语音采集、转写或模型推理中途接收新帧。
