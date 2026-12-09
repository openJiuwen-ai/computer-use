# 文档维护工具

[history_index.py](history_index.py) 从历史记录生成按日期、类型、主题、旧编号和关联关系的目录。日常检索、追加记录和核对索引都可从仓库根目录执行。

~~~sh
uv run --script .agents/tools/history_index.py --find CUA-0415
uv run --script .agents/tools/history_index.py --write
uv run --script .agents/tools/history_index.py --check
~~~

[编号检索回归](test_history_lookup.py)用 `CUA-0415` 核对能否找到原始观察和后续修复。在仓库根目录执行 `python3 .agents/tools/test_history_lookup.py`。

[档案格式与维护时机](../agent-docs/project/development/history.md) · [返回 .agents](../INDEX.md)
