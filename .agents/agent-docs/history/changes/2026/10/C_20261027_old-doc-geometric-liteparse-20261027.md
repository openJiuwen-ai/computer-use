---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/geometric-liteparse-20261027.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# LiteParse 思路的 Geometric 展示：2026-10-27 验收记录

研发或验收记录。日期 2026-10-27 采用来源文件或批次日期。

O1：完整单位与明确约束进入纯布局核心 · 检查输入／输出类型、来源哈希、native connection 计数；不得新增原生查询或输入 · 新版冻结回放来源稳定、无原生连接；布局输入和来源保持不变

O2：相同几何不依赖无约束节点枚举方式 · 逐行、逐列、逆序与置换输入，比较行／字段／区域成员和最终展示 · invariance-r5 通过；修复内部 unit 枚举改变 key／签名的问题，补真实 Native 入口三种枚举

## 机制与选择

tools/acceptance/geometric-invariance-audit.py 不连接桌面，显式经过 Compression、原子规划、GeometricLayout 和末端格式化，校验最终结构与文本，不仅比较内部候选数量。invariance-r2 的 12 场景通过：基础表单、逐列枚举、逆序、固定置换、平移、等比例缩放、小抖动、逻辑列表、重叠坐标的两窗口、缺少单个矩形、稀疏记录、稀疏记录逐列枚举。各场景原事实不变、引用唯一覆盖；表单成员和稀疏列槽位符合独立声明的预期。

最终 invariance-r5 增至 19 个场景，全通过。新增浮动成员及其逆序、完整视觉控件及其逆序，以及真实 Native 三行场景的逐行／逐列／逆序枚举。原 12 个场景和强断言继续保留；浮动行断言明确为 [0, None, 1, 2]，缺位行仍为 [0, 2]。真实 Native 场景经过 normalizeFacts → prepareSnapshot(public_api=True) → renderPreparedSnapshot，固定 DisplayReferences 以区分来源枚举变化和新会话重新编号。三个复选框分别和自己的 caption 组成完整单位，每行再与自己的按钮共享两个列槽，不能只用引用数量相等证明布局正确。

## 验证及边界

已读取八个应用的冻结截图。改造后须复核以下具体关系：

腾讯会议： 日期／时间位于“开始”字段；时长显示和选择按钮同属“时长”；日历三个选项位于添加日历之下；时长说明不能挂到下一字段；固定底部“预定”保留为独立操作。日期控件 AX 空值仍是采集缺口，布局不能补造截图上的日期。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/geometric-liteparse-20261027.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `4bf638b7c10b9cb8`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/archive/acceptance/2026-10/read/geometric-liteparse-20261027.zh-CN.md)

[同月目录](INDEX.md)
