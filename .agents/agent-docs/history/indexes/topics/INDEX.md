# 按技术主题检索

先选一项主题词，再在仓库根目录检索记录页首的 `topics`。例如查找目标绑定问题与修订。

~~~sh
rg -l '^topics: .*target-binding' .agents/agent-docs/history -g 'I_*.md' -g 'B_*.md'
~~~

下表及主题分页保留 [2026-12-09 的编目范围](../../COVERAGE.md)。一条记录可属于多个主题。上面的检索也覆盖此后追加的记录。

| 历史分页 | 主题词 | 该批条数 |
| --- | --- | ---: |
| [操作回执与重复执行](action-receipts/INDEX.md) | `action-receipts` | 146 |
| [编码 Agent 文档设计](agent-documentation/INDEX.md) | `agent-documentation` | 6 |
| [MCP、工具与参考 Agent](agent-integration/INDEX.md) | `agent-integration` | 438 |
| [架构、契约与程序执行](architecture/INDEX.md) | `architecture` | 313 |
| [构建、权限、发布与驱动生命周期](build-runtime/INDEX.md) | `build-runtime` | 391 |
| [文档与使用说明](documentation/INDEX.md) | `documentation` | 150 |
| [后台活动、焦点与窗口层序](foreground/INDEX.md) | `foreground` | 441 |
| [点击、文字、拖动及滚动](input-routing/INDEX.md) | `input-routing` | 1139 |
| [延迟、预算与性能](performance/INDEX.md) | `performance` | 195 |
| [窗口预览与画中画](preview/INDEX.md) | `preview` | 89 |
| [其他项目演进](project-evolution/INDEX.md) | `project-evolution` | 1485 |
| [目标身份、接收者与误拒绝](target-binding/INDEX.md) | `target-binding` | 406 |
| [测试、任务验证与夹具](verification/INDEX.md) | `verification` | 846 |
| [窗口、无障碍树、图像与观察](window-observation/INDEX.md) | `window-observation` | 1658 |

[从现象定位](../../../project/troubleshooting/INDEX.md) · [按编号查后续](../sources/INDEX.md) · [返回检索](../INDEX.md)
