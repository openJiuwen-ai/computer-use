---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/application-registration-acceptance.zh-CN.md", "document-revision:6ff3219dbd4ab23e7aa5c39919c44a960ad936d9"]
---

# 应用注册查询与进程身份（2026-09-27）

研发或验收记录。日期 2026-09-27 采用Git 提交日期。

跨应用验收期间，普通 AppKit 测试应用偶发收到“目标进程退出或改变”，实际上动作所用进程没有变化。失败边界的独立诊断显示：NSRunningApplication(processIdentifier:) 返回 nil，原对象 isTerminated=false，内核读取的 PID、出生时间（秒及微秒）、可执行路径与观察时完全相同。

AppKit 应用注册表与内核进程表不是同一数据源。Apple 的 NSRunningApplication.h 说明它提供应用信息、可变属性由主运行循环更新，并要求用对象相等性区分同一 PID 的不同生命周期。将一次注册元数据缺失直接判为进程死亡，会拒绝正常输入；只看 PID 或原对象未退出也不足以放行。

## 验证及边界

ApplicationRegistrationTests.swift 编译实际后端，只替换应用注册查询函数；内核身份查询仍走真实 syscall。确定性覆盖注册暂缺时放行、初始身份不明时拒绝、注册恢复后正常验证及冲突注册拒绝。已有 NativeProcessIdentityTests 覆盖 PID、出生时间、可执行文件改变及查询失败等身份边界。

真实 AppKit 多窗口链在修复后继续执行，随后独立暴露键盘窗口准备问题。后者另行修复和验收，不能用进程身份修复解释所有输入失败。

原件 `cua-programmatic-toolkit:docs/application-registration-acceptance.zh-CN.md`。 版本 `6ff3219dbd4ab23e7aa5c39919c44a960ad936d9`。 内容摘要 `aa2cffd18b14e620`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6ff3219dbd4ab23e7aa5c39919c44a960ad936d9/docs/application-registration-acceptance.zh-CN.md)

[同月目录](INDEX.md)
