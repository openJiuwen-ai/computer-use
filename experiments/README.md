<!-- SPDX-License-Identifier: Apache-2.0 -->

# macOS 后台 AX 观察实验

使用本分支的 SDK、macOS 驱动、Swift 工具链和辅助功能权限。在仓库根目录运行
`uv run python experiments/ax_feed.py Finder`。先打开一个 Finder 窗口，再切换文件夹。
命令行输出版本、触发原因、文本长度和读取毫秒数。按 Ctrl+C 停止。

在 experiments 目录的脚本里可以这样消费快照。

```python
from ax_feed import AXFeed

with AXFeed("Finder") as feed:
    first = feed.wait(timeout=15)
    if first is not None:
        for snapshot in feed.subscribe(after=first.version):
            print(snapshot.version, snapshot.reason, snapshot.events)
```

- 每个观察器使用独立 SDK 会话。操作前应在执行会话重新定位目标，不能跨会话复用元素编号。
- 首读后再建一次基线。收到通知后立即读取完整树。可用 `event_delay_ms=80` 对照测试。
  默认每 5 秒补读，读取阻塞时补读也会延后。关闭时等待正在执行的读取结束。
- `latest(max_age=1)` 按采集起点过滤，单位为秒。`wait(after=version, timeout=2)` 等待后续版本。
  新版本只代表重新采样。慢消费者跳过旧版本，短暂事件可能丢失。超时抛出 TimeoutError。
- Swift 探针按应用显示名定位唯一根进程，选择根进程及其后代中面积最大的可见普通窗口。
  窗口元数据用于选择所属应用和检测切换。SDK 仍按所属应用名读取，无法保证精确绑定某个窗口。
  窗口消失时发布空的 no_window 快照。多窗口、同名进程、AX 漏报与应用重启仍需验证。
- 这是进程内实验接口。现有 SDK 与 Agent 的默认读取流程保持原样。
  先前的订单压力测试曾出现整轮漏报，原因尚未确定。请勿将其用作可靠事件队列。

运行回归测试：`uv run pytest experiments/test_ax_feed.py tests/unit_tests/test_tree_freshness_watch.py`。
