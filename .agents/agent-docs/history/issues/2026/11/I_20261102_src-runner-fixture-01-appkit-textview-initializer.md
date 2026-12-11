---
topics: ["input-routing", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-FIXTURE-01-appkit-textview-initializer.md"]
---

# RUNNER-FIXTURE-01：粘贴消费者夹具在文本视图构造阶段崩溃

原始问题快照 `RUNNER-FIXTURE-01-appkit-textview-initializer`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

归属：测试工具问题。状态：启动与文本系统缺陷均已修复并集成，普通输入/Copy/Cmd-V及消费链正控通过；参见2026-11-02结果。

FG01首次受控启动，子进程76822以-5退出，stdout为空且没有READY。原stderr明确为ConsumerTextView未实现init(frame:textContainer:)。SDK／Host／操作桥均未启动，paste/core0，未发信号，子进程已回收，BG停止。不能把这次记为SDK粘贴失败。


## 定位或复核

显式建立 text storage／layout manager／text container 后，普通输入、Context Copy、Cmd-V 正控通过；原初始化修复与文本系统修复均已合入（当前2d08ba01包含相关四提交）。原夹具阴性不作为SDK消费失败证据。SDK后台paste机制及四项首效验证另见 WRITE-TIER-APP-02。

bd8dc40f／637e5b2e经同一真实入口启动，PID77012的精确进程身份与新A/B窗口对应，两编辑器经普通SDK读取均为真实可编辑文本区／空值。没有再出现原构造fatal；该实际机制绿与此前11项辅助静态回归、编译签名分开记录。FG02随后未发paste，因前台设置探索不足收尾，属另一协调问题，不影响两View已初始化事实。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-FIXTURE-01-appkit-textview-initializer.md`。

[同月目录](INDEX.md)
