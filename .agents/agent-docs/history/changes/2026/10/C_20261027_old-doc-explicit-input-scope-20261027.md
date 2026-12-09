---
topics: ["input-routing", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-explicit-input-scope-20261027.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 输入范围、Read 身份复用与 App pin 验收（2026-10-27）

研发或验收记录。日期 2026-10-27 采用来源文件或批次日期。

旧scope89bd r1是Root晚ack未消费的0输入编排失败；旧r2在T/within[A]输入合同阶段触发AppPin缺陷，0输入。旧combined r1的即时快照不完整而settled全文正确，原exit1评分保留，后继闭合审计指出它错误要求dispatched返回后的第一份快照立即全文；没有回写旧结果。

正式默认r1也因Root晚ack未消费而0requested／0execute，SDK31788／2516自然exit0，fixture25552精确forced/reap。独立default-r2只新增request保存时stdout ready JSON flush、有限Root等待45→60秒，原整体工作／清理预算及500ms效果合同保持。封存r2 README的命令路径笔误由旁注ERRATA说明，未覆盖冻结文件；Root实际执行正确r2包。

## 机制与选择

当前main的维护wrapper实际运行12项／0skip。命令、stdout／stderr、rsp、编译产物、fake-server wire与whole gate保留；前后908源／181生产／正式三binary完全一致，没有重复隔离新旧对照矩阵。

actual Store／Boundary · 原27断言＋终检44断言，含晚modal/store、入口错误优先级、合法重排、空范围、cycle128、取消／期限

## 验证及边界

原件只在本地；Git索引记录路径、大小、SHA，不表示截图、原始树或日志已上传。各失败／成功生命周期独立保留。

.artifacts/windows-write-ga-20261027/core-main-formal-build-r1/report.json：正式构建及默认三binary。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-explicit-input-scope-20261027.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `833cc791d6d9c254`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/control/windows-explicit-input-scope-20261027.zh-CN.md)

[同月目录](INDEX.md)
