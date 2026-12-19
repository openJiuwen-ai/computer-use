---
topics: ["window-observation", "verification", "performance"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/windows-nonbudget-read-20261023.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 非预算原因读取缺失：修复与验收记录

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

日期：2026-10-23。本轮已完成最小原生场景、TextChild 精确正文范围、Outlook／腾讯会议三轮实机复核及完整回归；测试进程和临时保活已清理。验证范围为本机版本与所测页面，Provider限制、partial状态和full读取耗时见下文。

基线为 main 的 505c4a16c31957ad80dc5b467a0000540ac488e5，被测实现为该 HEAD 加当前未提交修改。使用仓库 editable SDK 与从当前源码构建的独立 Windows 驱动，不更新已安装插件、不重启 Codex。并行的输入派发工作也存在未提交修改；本记录只归因到下述读取机制，不能把整个 dirty 工作树的行为变化都归给本轮修复。

## 验证及边界

最终会话共保存24次截图。sdk-event-summary.json 中580个底层请求全部为ok：begin188、inspect164、finish188、capture24、execute16；汇总无pipeline error或local_error。sdk-end-manifest.json 确认SDK已关闭、源码未变、驱动与Interop哈希前后一致。底层请求成功不等同于业务效果成功，音频页签的Invoke差异已单独记录。

实际full读取仍有成本：Outlook第2／3轮整窗约13.906／16.406秒；腾讯常规页约3.7秒，音频页约5.6–6.2秒，视频页约4.2–4.7秒，背景页约18.4–19.9秒。full大树、正文及关系采集不能据此称为低延迟GA。原有预算／scope造成的partial继续显式返回；三轮完整正文校验也不意味着所有关联节点都已无损读取。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/windows-nonbudget-read-20261023.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `dd921e04b4ee5e68`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/read/windows-nonbudget-read-20261023.zh-CN.md)

[同月目录](INDEX.md)
