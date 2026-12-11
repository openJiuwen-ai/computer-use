---
topics: ["target-binding", "verification"]
sources: ["cua-docs:ga-retained-element-text-chain-20261102.zh-CN.md"]
---

# 阶段 2：原元素替换与 Return 的验收准备

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

日期：2026-11-02。依据当前工作区源码及本轮实际日志；本文不是阶段 2 完成声明。

在 tests/manual/row_identity_workflow.py 增加独立的 replacement_return_case：观察并保留一个原始 Element，替换全文，再直接对同一 Element 发送 Return。两条命令之间不重新定位、调用 focus 或读取。后端返回的后续观察不影响原 Element 引用。

## 验证及边界

根代理随后以默认不授权全局输入运行修正后的完整链，结果为通过：

证据：[本机路径]。

原件涉及 当前完整链、首次运行暴露的是验收判据错误、可复用近邻与限制、本轮实际结果。

原件 `cua-docs:ga-retained-element-text-chain-20261102.zh-CN.md`。 内容摘要 `346600a32c386286`。

[同月目录](INDEX.md)
