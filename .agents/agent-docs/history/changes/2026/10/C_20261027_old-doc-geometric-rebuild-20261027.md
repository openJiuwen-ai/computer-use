---
topics: ["window-observation", "build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/geometric-rebuild-20261027.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# Geometric 展示重建与十应用截图验收（2026-10-27）

研发或验收记录。日期 2026-10-27 采用来源文件或批次日期。

本轮完成公共 Python 展示改造，并重新读取4个系统应用和6个第三方应用，逐张对照截图与 full 无障碍树。分区、网格、表格和近重合控件组合得到改善；保留真实目标、原始状态及动作归属。当前效果仍有局部不足，未宣称所有界面已完全还原。

生产代码仅修改 src/interaction/read/presentation/。采集、三平台驱动、输入派发、原生对象及生命周期没有改动；898个受保护源码文件的前后哈希一致。实机与离线验收固定执行源码，全部读取没有点击、输入、滚动、启动或主动激活。期间使用 caffeinate -di 保持屏幕唤醒。

## 验证及边界

完整截图、树、原始节点、绑定及逐项人工审查保存在.artifacts/geometric-rebuild-20261027/，含私人工作内容，未复制进仓库文档。

十应用截图／完整树并排查看

原件涉及 范围与主流程、两种验收分开计算、逐应用结果、信息与操作引用、剩余限制、检查与源码版本。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/geometric-rebuild-20261027.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `744bde6852b2d02a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/archive/acceptance/2026-10/read/geometric-rebuild-20261027.zh-CN.md)

[同月目录](INDEX.md)
