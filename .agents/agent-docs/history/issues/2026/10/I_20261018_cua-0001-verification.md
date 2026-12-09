---
topics: ["input-routing"]
relations:
  verifies: ["I_20261017_cua-0001"]
sources: ["cua_issues:issues/CUA-0001/verification.md"]
---

# [macOS] 飞书搜索 contenteditable 输入区的元素全文替换被选区确认拒绝 · 复验

CUA-0001 的复验。编目日期 2026-10-18 采用来源登记日期。

A 与 B 独立，B 第二次正式释放 GUI 后，以安装 MCP 新worker84332／driver84333 实测；进程链、lsof加载路径与冻结文件哈希均确认 final driver SHA-256 a8fb902896c6ab29f79790608b050f3fa71e483928bd85ad0e84ad12262bf51a。editable安装，源码ec98eb20加handoff-v2冻结差异。首候选35013的失败原件与上节不覆盖。

显式选择飞书主窗与搜索浮层0，原editor264；每轮从已确认的可见空编辑状态重新普通插入旧样本，再各执行一次 replace=True ASCII、中文、空串，逐动作项目read与Codex独立完整AX／原图核对。三轮均有稳定“回车查看答案”样本状态；未提交或发送消息。

1 · CUA-GA-20261017 · CUA-REPLACE，通过 · GA验收一，通过 · 可见空，通过

来源 `cua_issues:issues/CUA-0001/verification.md`。

[复验对象 · \[macOS\] 飞书搜索 contenteditable 输入区的元素全文替换被选区确认拒绝](I_20261017_cua-0001.md) · [同月目录](INDEX.md)
