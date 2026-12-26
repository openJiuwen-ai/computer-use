---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_cua-0489"]
sources: ["cua_issues:issues/CUA-0489/verified-method-cost.md"]
---

# [macOS] TextEdit 批量经验每行从文首寻址，节省模型轮次却增加底层操作和墙钟 · 后续记录

CUA-0489 的后续记录。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08。样本 os-omni-macos-2026-12-07，使用 os-omni-macos-2026-12-03 第 42 题原始 app.ini 和原始逐行操作。正式 #42 的原始文件和完整编辑计划在真实 TextEdit 对照：267→116 次 SDK 操作，单次墙钟 189.30→85.47 秒。两份落盘文件逐字相同，最终插入点均为 375，撤销一次及重做的文本也相同。

原包版本 54be91f09ba8ad976a417ef358233bcb75b2c8c62172149b830bb11e7ae0ef13。替代实现读取同一文稿的当前位置，选择较短的定位路线，每次修改前校验 UTF-16 选区起点，发生换行差异时重新定位。两版都按原方法约定在新增末行后不再补换行符；与官方示例原件仅此一处末尾换行差别。耗时各测一轮，不能推出延迟分位数。动作计数随 Compile 作者验证返回，版本 fec3d0a16a9f7acb27851d64e7514e0f96a3a252。旧目录保留原样，修正补丁可应用到该确切原包。

两组文件、光标、撤销与动作计数 · 发布方法修正补丁

来源 `cua_issues:issues/CUA-0489/verified-method-cost.md`。

[原记录 · \[macOS\] TextEdit 批量经验每行从文首寻址，节省模型轮次却增加底层操作和墙钟](I_20261208_cua-0489.md) · [同月目录](INDEX.md)
