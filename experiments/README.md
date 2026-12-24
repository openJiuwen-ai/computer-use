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

- 通过 SDK 读取完整文本快照。收到事件立即重读，可用 `event_delay_ms` 延迟刷新。
- macOS 通过 `nativeAppChangeEvents` 跟踪应用级 AX 通知，首次读取后建立基线。
- Windows UIA 和 Linux AT-SPI 通过 `nativeReadEvents` 跟踪窗口级变化。
  SDK 使用本次读树的窗口绑定和变更令牌发起 `readChange`，无需额外读取目录。
  一次读取涉及多个窗口时只等待最后一个提供令牌的窗口。
  Linux 按已保留的对象引用筛选事件，未收录的对象变化由定时读取兜底。
- 驱动没有声明事件能力、缺少有效令牌或通知不可用时，按 `refresh` 秒定时读取。
  等待预算不足时，旧快照不再被判定为新鲜，本轮转为定时刷新。
  默认间隔为 5 秒，从上一次读取结束算起。阻塞中的读取会推迟后续刷新。
- `latest(max_age=1)` 按采集起点过滤。`wait(after=version, timeout=2)` 等待后续版本。
  `wait` 超时抛出 `TimeoutError`，观察器正常关闭时返回 `None`。新版本代表重新采样，慢消费者可能跳过中间变化。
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
