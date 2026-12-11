---
topics: ["input-routing", "window-observation", "verification"]
sources: ["git:computer-use:a3f4eb8fc96e32d588f177f8446af49350c09fca"]
---

# SDK · feat(ax): 按几何布局压缩界面并修复读取与单元格点击回归

2026-11-26 的个人仓分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `computer_use_engine/interaction`、`tests/regression`、`os_adapter/macos`、`tests/native`、`tests/unit_tests`。

## feat(ax): 按几何布局压缩界面并修复读取与单元格点击回归

2026-11-26T11:05+08:00 · `a3f4eb8fc96e32d588f177f8446af49350c09fca`

结合原生元素身份、布局证据和可见范围组织模型观察，保留编号、绑定和详情。恢复读取预算检查、阶段时间戳与窗口外字段提示，避免冗余行查询超时造成重复输出。
修正 macOS 父子单元格定向点击和开发驱动选择，纳入相应回归。已验证 Python 完整回归 3141 项通过、4 项 Windows 专属跳过，Rust 255 项与 Swift 6 项通过。

源码或验证入口 `scripts/native.py`、`computer_use_engine/paths.py`、`os_adapter/macos/Package.swift`、`computer_use_engine/diagnostics.py` 等。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/a3f4eb8fc96e32d588f177f8446af49350c09fca)

[同月目录](INDEX.md)
