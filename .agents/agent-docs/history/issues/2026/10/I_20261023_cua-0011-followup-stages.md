---
topics: ["input-routing"]
relations:
  follows: ["I_20261019_cua-0011"]
sources: ["cua_issues:issues/CUA-0011/issue.md#L38"]
---

# [macOS] 淘宝欢迎层关闭的窗口坐标点击已派发但当次未生效 · 调查与处置补记

原卡 `CUA-0011` 中的调查与处置，按各段落注明的日期依据编入 2026-10-23。

## 2026-10-23 当前候选的场景恢复检查

原段落标明的日期。

A 使用冻结候选5db20de6…、真实源码MCP/SDK重新正常启动淘宝2.1.0。P129/P130为首页、2.3.0升级提示与登录表单多层覆盖，未出现原欢迎轮播；Codex getApp(com.taobao.desktop)截图报screen capture size invalid(0,0)，未取得该主窗原图。尚无原目标X的新对应单击，不把新升级/登录层X当作原case，也不清数据、登录、升级或重装强制恢复。

旧失败根因仍unknown，本轮当前没有足以采纳生产修改的机制证据；status继续diagnosing，不标fixed。后续安全dismiss新覆盖层的场景探索另记准备，若仍无旧层，初态缺失继续作为证据缺口。修复轮次总报告、A原件索引。

实际旧树明示HTML内容“更新日志”及dialog/index.html。A只读核对实际淘宝2.1.0 ASAR（SHA前缀b604eb7c…）及精确提取源：UpdateInfo组件为自动Swiper+关闭X；主进程notifyNewVersionIntroduction在ready/home-page-finished-load调用，已记录currentVersion则return，showDialog后立即记版本。当前没有普通菜单重开入口证据；没有读取实际store或远端配置，因此只说与同版本不再显示相容，不证明所有动态入口都不存在。未改userData/版本标志、未触发私有IPC、未操作UI。原件位于computer_use的a-taobao-entry/notes.zh-CN.md及manifest.json，本卡索引已引用；它只解释当前初态难恢复，不是原点击失败的根因或修复。

原件 `cua_issues:issues/CUA-0011/issue.md#L38`。

[原记录 · \[macOS\] 淘宝欢迎层关闭的窗口坐标点击已派发但当次未生效](I_20261019_cua-0011.md) · [同月目录](INDEX.md)
