---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/verification/d13-004-first-range-witness.zh-CN.md"]
---

# D13-004 同一 Git hunk 内的首个改动暂存

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

用现有 verify_workspace.py 对归档的本轮 demo-diff 副本分别运行初态或最终验证。脚本已经比较 HEAD、唯一 ref、提交数、追踪路径、remotes、stash、.git/config、已提交 blob、精确工作区和索引 blob。最终状态要求 MM app.py，工作区 app.py 保持原 75 字节及哈希 f409b1bc1970766c78fd836a408452414b3dd2260e29c7e8664a19ad346492f8。初始 HEAD 和索引 blob SHA-256 同为 9b39cc42e43c566d5919f65acf988e89df08781fa66211b623c881b19ac17e47。

补充三个只读命令，作用于归档副本。

## 机制与选择

当前 Worker01 的冻结仓库是 demo-diff，HEAD 为 446c95771ec01754cf0c3942842f05b41c35e90e，只有分支 main 和一个提交。默认 git diff 把两个改动显示在同一个 @@ -1,5 +1,5 @@ hunk。按零上下文读取，实际改动各占独立的第 2 行和第 5 行。本轮第一处指第 2 行的 greet 返回值。不能使用默认 hunk 的个数来判定任务不可做，也不能为拆 hunk 给文件增加填充。冻结任务 · 当前 Worker01 原始预检

此前 holdout 保留了原有多行空白，运行前修正的只是第二处改动的错误数值。该运行的两个逻辑块位于两个 Git hunk，界面点第一块直接成功。不能把那次的具体阶段、点击点或「第一 hunk」等同于本轮需在一个 hunk 内精确选择一处修改。历史初态修正 · 历史暂存审计

原件 `cua-docs:evidence/replay-200-20261108/verification/d13-004-first-range-witness.zh-CN.md`。 内容摘要 `76b348011d4032e6`。

[同月目录](INDEX.md)
