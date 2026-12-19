---
topics: ["window-observation"]
sources: ["cua-docs:ga-observation-preparation-20261102.zh-CN.md"]
---

# D29 显式观察准备实施记录

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

日期：2026-11-02。所属主方案：阶段 1。此记录只描述 D29 的增量，不代表阶段 1 或 GA 已完成。

原公开 UI.read() 仅有 view/full/menu_path，读取没有显式置前准备入口。不能借用完整输入聚焦路线实现该功能：ForegroundAssist 还检查文档选择与输入接收者就绪，这些条件不属于观察。已存在的固定实例、原生目录身份、图像交付及坐标映射、默认只读路径和自动启动读取继续复用。

## 验证及边界

已运行：tests/unit_tests/test_observation_preparation.py、test_image_gesture_scope.py、test_image_write_membership.py，共 36 项通过。覆盖默认无准备且不增加目录查询、显式原窗准备后刷新、根结束时不抹除效果或生命周期信息、清理失败仍保留回执、无实例不猜选、拒绝元素／旧图／缺窗 wire 范围，以及图像手势的相邻有效／拒绝行为。新增文件 lint 通过。

本子任务未运行真实 UI；合并后的原生构建、真实前后台效果与弱 AX 完整链由主实施任务继续验证。其他平台未实现该显式准备能力，能力缺失不会隐式激活。已有默认观察不受该可选能力影响。

原件 `cua-docs:ga-observation-preparation-20261102.zh-CN.md`。 内容摘要 `199730fdb2d5a6bc`。

[同月目录](INDEX.md)
