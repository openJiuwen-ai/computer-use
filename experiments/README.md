<!-- SPDX-License-Identifier: Apache-2.0 -->

# 后台语义观察实验

使用本分支的 SDK 和对应平台驱动，在仓库根目录执行
`uv run python -m experiments.observation_feed "应用名称"`。请替换为已运行应用的名称。
命令行记录版本、触发原因、文本长度和读取毫秒数。按 Ctrl+C 停止。

```python
from experiments.observation_feed import ObservationFeed

def observe(app_name):
    with ObservationFeed(app_name, refresh=1.0) as feed:
        for snapshot in feed.subscribe():
            print(snapshot.version, snapshot.reason, snapshot.events)
```

## 观察方式

- 通过 SDK 的树读取接口生成完整文本快照。驱动声明了 `nativeAppChangeEvents` 时，
  首读后建立事件基线，收到通知立即刷新。可设置 `event_delay_ms` 延迟刷新。
- 驱动没有声明事件能力、缺少有效令牌或通知不可用时，按 `refresh` 秒定时读取。
  默认间隔为 5 秒，从上一次读取结束算起。阻塞中的读取会推迟后续刷新。
- `latest(max_age=1)` 按采集起点过滤。`wait(after=version, timeout=2)` 等待后续版本。
  超时抛出 TimeoutError。新版本代表重新采样，慢消费者可能跳过中间变化。
- 每个观察器使用独立 SDK 会话。执行操作时需在执行会话重新定位目标。
  驱动返回的部分观察仍可能包含权限不足等提示，调用方应检查结果。

## 可选窗口适配器

默认跟随 SDK 选择的应用。可传入 `window_provider`，该工厂接收应用名，返回上下文管理器。
进入上下文后得到一个无参查询函数，返回空元组或依次包含应用名、进程 ID、窗口 ID、宽、高的元组。
窗口变化时丢弃旧窗口的在途结果，窗口消失时发布空的 `no_window` 快照。

macOS 源码环境可选用 `from os_adapter.macos.observation_windows import owners`，
并传入 `ObservationFeed(app_name, window_provider=owners)`。此适配器需要 Swift，
按根进程及其后代的最大可见普通窗口选择所属应用。SDK 按应用名读取，无法保证精确绑定同名窗口。

## 自动化测试

`uv run pytest experiments/test_observation_feed.py tests/unit_tests/test_tree_freshness_watch.py`
