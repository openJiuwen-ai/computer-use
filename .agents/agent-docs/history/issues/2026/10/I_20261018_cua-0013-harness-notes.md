---
topics: ["target-binding", "input-routing"]
relations:
  follows: ["I_20261018_cua-0013"]
sources: ["cua_issues:windows/issues/CUA-0013/harness-notes.md"]
---

# [Windows] 匿名布局仅声明 ScrollIntoView 时被当作交互边界，后续语义路径找不到已显示按钮 · 后续记录

CUA-0013 的后续记录。编目日期 2026-10-18 采用来源登记日期。

真实计算器的裸根窗口前缀路径省略有标识的 NavView，不符合逐级路径合同；随后补齐 NavView 仍失败才发现匿名 ScrollItem 布局机制。两者没有混为同一根因，也未放宽具名容器边界。

早期 023 在只读计算器后因 reset 清除了 p 而 NameError，未发送本条脚本的点击。024 先重读确认 0，再取得原失败。原始请求和响应保留本机 direct-ga-20261018-162112/observations。

新增查询测试的首版 fixture 省略协议必需的 action description，两条测试报 ValueError；补齐测试数据后 21 项通过。未修改产品协议校验。

来源 `cua_issues:windows/issues/CUA-0013/harness-notes.md`。

[原记录 · \[Windows\] 匿名布局仅声明 ScrollIntoView 时被当作交互边界，后续语义路径找不到已显示…](I_20261018_cua-0013.md) · [同月目录](INDEX.md)
