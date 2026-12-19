---
topics: ["input-routing"]
relations:
  follows: ["I_20261019_cua-0016"]
sources: ["cua_issues:issues/CUA-0016/diagnosis.md"]
---

# [macOS] 同花顺全景看盘Element单击已派发但未切换，后继Codex坐标点击切换 · 定位

CUA-0016 的定位。编目日期 2026-10-19 采用来源登记日期。

exec411 begin1001为左count1，node=t1007。两次inputContext1002/1004均identity/withinScope yes、无blocker，pointerHit恰为t1007（原public985），AXUnknown、Help/ID全景看盘、完整actions空。actuator=null，无controlPart依赖选择，本次不经过CUA14新cell分支。

13主窗capture981原行与16后验均1728×1084、toNative=[1,0,0,1,0,33]。Codex17图3456×2168，18坐标[736,100]缩为项目图(368,50)，换为screen(368,83)，位于可见“全景看盘”标签。旧Element geometryCurrent=yes且hittest=self证明该次原生选点命中自身，但requestedFields无AXPosition/AXSize，未记录数值frame/visible中点/event point，不能反算为(368,50)或证明不同点。

NativeElementPointerUnit源码选AX hint frame与窗口交集中点并要求精确self hit；NativePointerUnit瞬时冻结HID或window-directed posting，command.foreground=false不等于实测后台route。旧slice无动作内CGID/PID、事件回调或真实key/firstMouse事实。约623ms prepare与648ms body都是整条时长，不是点位/首击或输入到达证据。

来源 `cua_issues:issues/CUA-0016/diagnosis.md`。

[原记录 · \[macOS\] 同花顺全景看盘Element单击已派发但未切换，后继Codex坐标点击切换](I_20261019_cua-0016.md) · [同月目录](INDEX.md)
