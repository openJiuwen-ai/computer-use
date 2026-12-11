---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/atomic-operation-comparison-20261019.zh-CN.md", "document-revision:846112d45cb468c2492930554f4acbd9ce61360d"]
---

# 原子操作对照复核：CUA-0001—0016

研发或验收记录。日期 2026-10-19 采用来源标明的日期。

飞书替换、WPS元素Return、百度入口输入、Bili冷态插入／替换／清空、豆包指定元素输入、QQ音乐指定元素输入、同花顺元素点击，都没有可据此宣称的Codex对应原子操作成功。已有替代路线照实保留。

QQ音乐的Codex click(68)原件是元素点击，不是坐标点击。其单击与后续App输入必须分开；单击仍缺等价业务页初态，不能把整条“点后输入”算一次元素输入成功。

## 验证及边界

问题卡、diagnosis、verification与索引位于独立问题库 [本机路径] 至 CUA-0016。该绝对路径是本次审计环境，不是项目运行依赖；完整私人图像及原始轨迹继续只留本地。

关键调用原件（以下均相对项目根目录）：

原件涉及 对照标准、重新统计、逐项结果、对之前结论的修正、证据与待补范围。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/atomic-operation-comparison-20261019.zh-CN.md`。 版本 `846112d45cb468c2492930554f4acbd9ce61360d`。 内容摘要 `c19cb6c03feba90f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/846112d45cb468c2492930554f4acbd9ce61360d/docs/archive/acceptance/2026-10/release/atomic-operation-comparison-20261019.zh-CN.md)

[同月目录](INDEX.md)
