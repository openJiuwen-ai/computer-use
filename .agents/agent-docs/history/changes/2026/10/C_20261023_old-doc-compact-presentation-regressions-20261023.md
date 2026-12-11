---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/compact-presentation-regressions-20261023.zh-CN.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# 紧凑展示：未展开菜单与布局选路回归修复

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

日期：2026-10-23。范围：公共 Python 的展示策略和布局选路；不修改原生游标保留、输入路线、公开 API 或元素身份合同。

菜单覆盖识别／告警展示。 4b8ae147 为避免零前缀占用原生续读缓存，停止给未展开关系返回 cursor；Python 归一化因此不再生成 nextChildOffset。unexpanded_menu 仍要求该字段为 0，导致默认菜单逐项打印 Children，再重复打印相同的关系告警。修复按菜单角色、无子项、零起止范围和正总数识别未展开状态，继续提供原元素读取入口；告警去重同时接受这一覆盖提示。未伪造原生 cursor，实际错误、其他关系缺口、缓存不足与非零前缀仍保留。

## 验证及边界

从 editable 环境以 uv run 启动独立进程，固定 shared、foreground assist 关闭。当前源码基线为 d001ca62068c1fe591561221188da47ec7d6f922 加本次未提交修复及当时其他工作区改动，实际模块为 [本机路径]。

只读观察现存计算器、Clash Verge 首页、VS Code 的代码／Markdown 预览窗口，均返回截图、未展开菜单汇总及可读元素入口，未出现旧式链或 Text parts。计算器截图仍为 128×37 = 4,736；按已观察编号读取“编辑”菜单，返回该元素原编号、菜单项与原生补充。没有打开菜单、点击、输入、激活或保存业务内容；连接和测试进程结束时清理。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/compact-presentation-regressions-20261023.zh-CN.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `dd7ebb2de9016b28`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/archive/acceptance/2026-10/read/compact-presentation-regressions-20261023.zh-CN.md)

[同月目录](INDEX.md)
