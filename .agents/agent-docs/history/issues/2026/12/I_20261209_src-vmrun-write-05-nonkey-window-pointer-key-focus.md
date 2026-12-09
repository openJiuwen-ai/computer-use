---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-05-nonkey-window-pointer-key-focus.md"]
---

# VMRUN-WRITE-05：合法前台非 key 窗口的坐标点击被键盘焦点门槛阻挡

原始问题快照 `VMRUN-WRITE-05-nonkey-window-pointer-key-focus`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并完成最终组合包实机复验。归属：项目执行问题。负责人：[本机路径]。修复集成 b98b9001；最终运行包源码 7e854e21、驱动 bdb6459c…。

在 worker-02 的普通 AppKit 测试应用中，同一应用拥有主窗口 749 和可见、非模态的标准窗口 750。后者合法声明 canBecomeKey=false，按钮允许首次鼠标输入。模型依据该窗口独立截图，首次调用 Window.click(at=(150,130))。运行包源码 8137d9cf，驱动 SHA-256 593b887c3795eda0a8ea1775dd00d6748a32666af463fb791d10b0258e53cae3，桌面为 exclusive。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-05-nonkey-window-pointer-key-focus.md`。

[同月目录](INDEX.md)
