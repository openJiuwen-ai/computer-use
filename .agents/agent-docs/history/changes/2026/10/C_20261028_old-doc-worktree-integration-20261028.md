---
topics: ["verification", "architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/worktree-integration-20261028.zh-CN.md", "document-revision:e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38"]
---

# 工作树 1528 合回 main：保留未提交重构的整合验证

研发或验收记录。日期 2026-10-28 采用来源标明的日期。

日期：2026-10-28。目标：将工作树的可达提交合回主目录 [本机路径] 的 main，同时整合主目录已有的未提交重构，解决冲突并验证。合并阶段将原有重构及连接调整保留为未提交；随后按用户要求进入提交发布阶段，见文末补记。

主目录起点：916bed700ff9cec7a72447d269525627b9ad0d59。

## 验证及边界

主分支快进到上述工作树提交，随后写回已经验证的整合文件；合并阶段将主目录原有重构及连接修改保留在工作区。原始改动另保留一份具名 stash 和安全 Git 引用。被忽略的本地配置、运行资料及构建目录不纳入提交，也不按工作树覆盖。

本轮验证的是合并兼容性。没有新做应用端的鼠标键盘实验，不因此改变历史应用故障或整体 GA 判定。长期工作期间使用临时防休眠断言，完成后只释放本轮创建的断言。

原件涉及 来源与保全、关键整合点、验证结果、保留的历史快照失配、写回与边界、提交发布补记。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/worktree-integration-20261028.zh-CN.md`。 版本 `e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38`。 内容摘要 `68fac05fd2357358`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38/docs/archive/acceptance/2026-10/release/worktree-integration-20261028.zh-CN.md)

[同月目录](INDEX.md)
