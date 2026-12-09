---
topics: ["window-observation"]
relations:
  follows: ["I_20261018_cua-0007"]
sources: ["cua_issues:issues/CUA-0007/diagnosis.md"]
---

# [macOS] QQ 登录页菜单声明的原生取消不收起菜单，显式 Escape 可恢复 · 定位

CUA-0007 的定位。编目日期 2026-10-18 采用来源登记日期。

本轮 A 实际探索，B 离线复核。具体控件是QQ登录HTML页里的菜单161（项目本轮引用），不是应用菜单栏133。菜单声明的AXCancel动作列表complete。

项目正式MCP执行122／native_action565，目标node=t166、scope6、rootWindow3，preparation为空。系统调用返回派发成功、confirmation unavailable，明确应用效果未确认；完整后读仍有菜单。Codex第一次旧14索引拒绝后重新读取，当前19的原生取消同样没有撤下菜单，截图及树均保留三项。两套工具的引用不混用，旧索引错误不计成功或失败对照。

独立的项目执行123／key_sequence588是明确Escape，不是自动重放。后读菜单消失，更多选项按钮恢复焦点。由此分开记录“原生请求已发”“菜单关闭未完成”“键盘恢复生效”。没有观察到数据修改或工具错误声称verified。

来源 `cua_issues:issues/CUA-0007/diagnosis.md`。

[原记录 · \[macOS\] QQ 登录页菜单声明的原生取消不收起菜单，显式 Escape 可恢复](I_20261018_cua-0007.md) · [同月目录](INDEX.md)
