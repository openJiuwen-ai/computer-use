---
topics: ["project-evolution"]
relations:
  follows: ["I_20261019_cua-0015"]
sources: ["cua_issues:issues/CUA-0015/diagnosis.md"]
---

# [macOS] Finder自有文件夹行双击已派发但未进入，后续Codex双击可进入 · 定位

CUA-0015 的定位。编目日期 2026-10-23 采用来源登记日期。

exec384 begin403确认left/count2、原row native t303；inspect404精确hit t343。nodes405–409证t303→直接cell t337→AXStaticText t343（第二列日期，post全事实值今天02:58），名称cell另含可写textfield与disclosure。410选controlPart t343，完整成员/basis和pointerRoute yes；没有prepare_receiver。

08 capture command380保留原单行：根4/920×464，transform=[1,0,0,1,433,217]、ownerForeground=true点采样。缺请求时row的数值AX frame、最终坐标、实际global分支和逐事件送达日志，不能复算/确认为坐标错位，也不能把点采样当完整前台监控。Codex内部实际点与route未知，不能假定日期列与名称列的双击业务等价。

源码确实构造同组down/up(clickState1)及down/up(clickState2)，PairedInput配对release。已有构造测试与PointerProbe clickCounts回调可参考，但都不是本次Finder实际接收证明。两down真实间隔还含AX/live guard；body总2.26秒无法定位某段间隔，15/25/45ms设定也不是实际间隔。保持事件到达/次数时序、命中区域语义、窗口key/暖态三类假设，不替任何一类填confirmed。

来源 `cua_issues:issues/CUA-0015/diagnosis.md`。

[原记录 · \[macOS\] Finder自有文件夹行双击已派发但未进入，后续Codex双击可进入](I_20261019_cua-0015.md) · [同月目录](INDEX.md)
