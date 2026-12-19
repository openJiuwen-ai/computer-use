---
topics: ["target-binding", "build-runtime", "documentation"]
relations:
  verifies: ["I_20261207_2100_cua-0384-d01-054-document-witness"]
sources: ["cua_issues:issues/CUA-0384/verification.md"]
---

# [macOS] Chrome 权限弹窗元素误用自身窗口采样父文档证据 · 复验

CUA-0384 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，原 D01-054 权限弹窗链在 Chrome 158.0.8127.108 arm64 连续三次通过。父文档继续提供原文档身份。读取抽样时，同 WID 且同进程的新代理可提供证据；权限弹窗的不同 WID 不参与该文档身份判断。

每次均以独立临时浏览器配置、回环页面和虚拟麦克风请求真实权限。SDK 从包含主文档的读取结果取得「不允许」元素引用，原 Element.click() 一次派发。网页收到 NotAllowedError，同源权限持久状态为拒绝，用户前台保持不变。弹窗关闭后同按钮旧引用返回 stale_target，无输入。 第 1 次回执 · 第 2 次回执 · 第 3 次回执

实机加载工作树基线 9eec51b71c87460e759b7745235462c47ebe3c53 加当时改动，原生驱动 SHA-256 72e86101352bb08592f52650fa4a6fdf07bd798e01acc0a9e736b7cb07e8683a。实际执行禁用全局输入。原生回归另验证附属窗口不同 WID、同原窗口代理和旧弹窗关闭保护。 版本与证据清单

来源 `cua_issues:issues/CUA-0384/verification.md`。

[复验对象 · \[macOS\] Chrome 权限弹窗元素误用自身窗口采样父文档证据](I_20261207_2100_cua-0384-d01-054-document-witness.md) · [同月目录](INDEX.md)
