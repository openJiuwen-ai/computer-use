"""Versioned, additive coordination guidance. Never replace the core projection."""

import json
from dataclasses import dataclass, replace

from . import BRIEF, CHAT_END, END_HINT, END_STOP, HISTORY_IMAGES
from .common import pack
from .coordination import HYBRID
from .fast_chat import MODES

SCOPE_TEXT = (
    "你当前的改动权限仅限用户已指定、明确任选或可由当前观察直接照录的内容。这些直接发命令，输入文字前先定位并聚焦输入处。需要收集资料时，你当前唯一的工作是导航。只用功能明确的浏览控件。不要点击任何待考察的对象，名称相符也不能试点。没有明确读取路径或要综合决定时用 help sync。",
    "以用户要求为上限，只做 assignment 已交给你的本段工作。先核对当前是否已到交回点。取证已足、本段需交回给 Main 决定下一步，就单独回复 help next 且不附加其他文字。仍需取证就沿明确的浏览路径连续读取，保持对象不变。已有明确执行委托就按指定对象、顺序和原文直接操作，核对现场即可，不重新求解。",
)


FACT_STAGE = "按需写简短 fact 后必须换行，在同一回复中给出实际命令或交回指令。禁止只写 fact。"


def stage_request(messages, prompts):
    """Append only a present-tense cue. Keep the original assignment and evidence."""
    *prior, last = messages
    content = last["content"]
    v = json.loads(content[0]["text"] if isinstance(content, list) else content)
    unassigned, assigned = prompts
    scope = assigned if v["assignment"] else unassigned
    v["本次输出"] = scope + "已完成用 finish 加依据，有问题用 help 加问题。" + FACT_STAGE
    text = pack(v)
    if isinstance(content, list):
        return [*prior, dict(last, content=[dict(content[0], text=text), *content[1:]])]
    return [*prior, dict(last, content=text)]


@dataclass(frozen=True)
class Guidance:
    name: str
    main: str = ""
    fast: str = ""
    stage: tuple[str, str] | None = None
    reuse_derived: bool = False

    def apply(self, d):
        appendix = {"main": self.main, "fast": self.fast}.get(d.actor)
        if not appendix:
            return d
        system, *rest = d.messages
        messages = [dict(system, content=system["content"] + "\n" + appendix), *rest]
        if self.stage and d.actor == "fast":
            messages = stage_request(messages, self.stage)
        return replace(d, messages=messages)


CORE = Guidance("facts-1")
BOUNDARY = """用 delegate 尽早交付现在能做的一整段，简短写出范围、要保持的状态和可观察的交回点。能开始取证就先委托，分析放到执行期间。需要综合判断时，由你选择具体对象、顺序或精确正文。资料尚缺时只委托连续取证，取齐交回。执行期间用 get_progress，结合新证据核对。收到交回后直接落实判断或交付下一段，合并已确定的连续操作。"""
READY = Guidance(
    "ready-1",
    BOUNDARY
    + "Fast 取证期间，已有足够依据就用 update_assignment 交付具体决定。Fast 用 help next 表示愿意接收当前现场的下一段。",
    "已知目标、明确可任选的操作和只读取证都可以直接连续做。需要综合判断才能确定改动时，先停在改动前。"
    "到达取证交回点且只需要 Main 决定下一段时，单独输出 help next，等待当前现场的决定。"
    "有新情况需要说明就用 help 加具体问题，阶段已完成且无需接续时用 finish。收到具体决定后核对现场再落实。",
)

SCOPE2 = replace(READY, name="scope-2", stage=SCOPE_TEXT)
LINK = replace(SCOPE2, name="link-1", reuse_derived=True)

# Older guidance is retained for replay of archived conversations.
BASELINE = LINK

# The Fast wire format is independent of the High / Fast coordination policy.
INTENT = "若本批有设备命令，首行先写 intent 加空格，用一句短话说明本批要做什么"
INTENT_TAIL = "随后按需写 fact，再逐行给命令。只交回或求助时沿用原协议。"
INTENT_CUES = {
    "chat-intent": INTENT + "。" + INTENT_TAIL,
    "chat-boundary": INTENT + "、做到哪里就结束本批并重新观察。" + INTENT_TAIL,
    "chat-fact-intent": (
        "若本批有设备命令，先按需写 fact，再写一行 intent 加空格，说明本轮要做的事即可。"
        "随后逐行给命令。只交回或求助时沿用原协议。"
    ),
}


BRIEF_CUE = (
    "有操作时，第一行直接用自然语言写出你观察到的界面情况和本轮要执行的操作，不加标签。"
    "从第二行开始，每行一条操作命令。只交回或求助时直接写 finish 或 help。"
    "使用纯文本，不要调用工具，不要输出标记或 JSON。"
)
FACT_CUE = (
    "有设备命令时，首行写 fact 加空格，简记当前观察中决定本批目标的事实和必要中间值。"
    "不写操作计划。从第二行开始，每行一条操作命令。只交回或求助时直接写 finish 或 help。"
    "使用纯文本，不要调用工具，不要输出标记或 JSON。"
)
OPTIONAL_FACT = "fact 加最新事实。这只是可选的短记录，禁止作为末行。已有观察不必逐条复述。"


def _first_line_messages(messages, *, fact):
    """Remove optional-fact guidance only in the current system and stage prompts."""
    system, *history, last = messages
    body = system["content"].replace(HYBRID, "")
    if fact:
        body = body.replace(OPTIONAL_FACT, "有设备命令时，先写一行 fact 加最新事实，再逐行发命令。")
        instruction = FACT_CUE + END_HINT
    else:
        body = (
            body.replace(OPTIONAL_FACT, "")
            .replace("历史 fact 是操作者当时的判断", "历史首行描述是操作者当时的观察和计划")
            .replace("输出协议。每行必须", "输出协议。有操作时先写一行现场观察和本轮操作说明。其余每行必须")
        )
        instruction = BRIEF_CUE
    image, state, cue = last["content"]
    data = json.loads(state["text"])
    if "本次输出" in data:
        data["本次输出"] = data["本次输出"].removesuffix(FACT_STAGE).replace("这些直接发命令", "这些可以直接执行")
    content = [image, dict(state, text=pack(data)), dict(cue, text=instruction)]
    return [dict(system, content=body), *history, dict(last, content=content)]


def brief_messages(messages):
    return _first_line_messages(messages, fact=False)


def chat_mode(protocol):
    return "chat-images" if protocol in INTENT_CUES or protocol in HISTORY_IMAGES else protocol


FAST_FORMATS = (
    *HISTORY_IMAGES,
    "chat-text",
    "image-first",
    "lines",
    "plain-fact",
    "mapped-batch",
    *INTENT_CUES,
)
PLAIN = "仅输出纯文本命令流，每行一条，直接以命令词开头。不要调用工具，不要输出标记或 JSON。"
MAPPING = "若执行需要先判断对应关系或得到中间值，先用一行 fact 写出依据，再换行给命令。已明确时可直接给命令。"


MATCH = "需要从观察推断操作参数时，先写一行 fact，按操作顺序列出目标和实际参数的对应，再换行发命令。其余直接发命令。"
BATCH = "一批只发当前已确定的连续操作。下一步依赖操作结果时，在最后一个确定的操作行结束本次输出。交回和完成依据另起一次回复。"


def fast_output(d, protocol):
    if protocol not in FAST_FORMATS:
        raise ValueError("Unknown Fast output protocol")
    if protocol == "lines" or d.actor != "fast" or not getattr(d.frame, "image", ""):
        return d
    *prior, last = d.messages
    text, picture = last["content"]
    if protocol == "image-first" or chat_mode(protocol) in MODES:
        cue = PLAIN
        if protocol == CHAT_END:
            cue += END_HINT
        elif protocol in INTENT_CUES:
            cue += INTENT_CUES[protocol]
        parts = [picture, text, {"type": "text", "text": cue}]
    else:
        hint = MAPPING if protocol == "plain-fact" else MATCH + BATCH
        parts = [text, {"type": "text", "text": PLAIN + hint}, picture]
    messages = [*prior, dict(last, content=parts)]
    if protocol == CHAT_END and d.version >= 8:
        messages = _first_line_messages(messages, fact=True)
    elif protocol == BRIEF:
        messages = brief_messages(messages)
    return replace(
        d,
        messages=messages,
        stop=(END_STOP,) if protocol == CHAT_END else (),
    )
