---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/APP-LAUNCH-01-exact-bundle-path-not-catalogued.md"]
---

# APP-LAUNCH-01：非标准安装目录中的确切应用路径未被匹配

原始问题快照 `APP-LAUNCH-01-exact-bundle-path-not-catalogued`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修复并验证。底层路径发现及公开实例选择均已修复，最终011826包真实首次原始路径启动成功。优先级：3（正确路径首次操作受阻，标准安装目录可继续）。

自有签名测试应用位于 [本机路径]，尚未运行。公开 computer.app(absolute_path).read(view="both", full=True) 返回 Application selector has no unique match；requested launch/core均0，effect=none。不能据此认定键盘输入失败。


## 定位或复核

011826/3197最终包，未预热，唯一公开App.read(original absolute path)成功返回图树。两次原有applications查询均带exactpath并指向同retainedinstallation；只有一次launch execute，完成后新PID34247、窗口1550与原始02bundle绑定。独立冻结oracle保20/GUARD/SIBLING、changes/submits/AXPress/mouseDown均0，原前台与旧应用数据保持。

Root验收。返回文本仍有一次多余“require explicit read”提示，单独记为READ-STARTUP-NOTICE-01，不因启动完成忽略。


来源 `cua_issues:historical/source-records/cua-dataset/APP-LAUNCH-01-exact-bundle-path-not-catalogued.md`。

[同月目录](INDEX.md)
