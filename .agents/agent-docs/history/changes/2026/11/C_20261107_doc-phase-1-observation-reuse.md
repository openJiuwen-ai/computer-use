---
topics: ["window-observation"]
sources: ["cua-docs:engineering-latency-optimization-20261107/phase-1-observation-reuse.zh-CN.md"]
---

# 阶段 1 复用最近观察完成名称定位

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。实施状态：待实施。前置：阶段 0 基线；约束：总设计；验收用例统一登记于验收矩阵。

本阶段让 app.element("名称") 优先使用最近返回的观察，使已看到的对象无需再做一次现场扫描。只接通已有事实与原名称／路径匹配逻辑；不修改匹配算法、范围判断、写入分发、系统输入事件或写后观察。最近观察优先是用户已明确接受的定位合同，并非允许其他鲜读或执行检查使用旧状态。

## 机制与选择

源码定位以 multi-window-popup-ga/computer-use@68b58dc 为研究基线。实施者先依阶段 0 核对实际目标分支及驱动版本；不把另一工作树的行为直接当作当前分支事实。

computer_use_engine/client/computer.py 的 App.element、_init_.pyi · 同步入口、参数及返回 Element · 增加名称／path 的 fresh 参数并贯通内部请求，保留公开同步行为

## 验证及边界

核心收益是减少不必要工作：已经观察到、在允许范围内唯一匹配的名称，定位阶段不发送原生查询；随后执行仍走原写入主干。缓存不适用时进入原现场查找，不引入新的操作拒绝，也不要求模型先判断缓存状态。

观察所属的名称／路径事实索引、来源和生命周期管理。

原件 `cua-docs:engineering-latency-optimization-20261107/phase-1-observation-reuse.zh-CN.md`。 内容摘要 `1e934ff791edf75f`。

[同月目录](INDEX.md)
