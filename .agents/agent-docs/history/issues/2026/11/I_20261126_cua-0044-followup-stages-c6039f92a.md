---
topics: ["input-routing", "window-observation", "build-runtime"]
relations:
  follows: ["I_20261126_cua-0044-win-wheel-maxpath"]
sources: ["cua_issues:windows/issues/CUA-0044/issue.md#L36", "cua_issues:windows/issues/CUA-0044/issue.md#L40"]
---

# [Windows] Windows 从较深源码目录安装 wheel 超出 MAX_PATH · 调查与处置补记

原卡 `CUA-0044` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

dc3f34be 只打包 Windows 运行资产，缩短 Cargo 输出，声明隔离构建依赖。

原件 `cua_issues:windows/issues/CUA-0044/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

禁用长路径支持的测试 Python 安装成功，并读取真实 Windows AX。38 packaging tests 通过。

原件 `cua_issues:windows/issues/CUA-0044/issue.md#L40`。

[原记录 · \[Windows\] Windows 从较深源码目录安装 wheel 超出 MAX_PATH](I_20261126_cua-0044-win-wheel-maxpath.md) · [同月目录](INDEX.md)
