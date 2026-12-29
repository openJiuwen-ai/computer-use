"""Window handles published to one Serial turn. SDK connection IDs stay local."""

import json
import re

CONTROL = (
    'open "应用名" 打开应用。切换窗口写 open W编号，原样复制当前观察或 list_windows '
    "给出的完整 W 引用。查全部窗口时单独一行写 list_windows。"
)
_SINGLE = re.compile(r'Window (\d+)(.*), App: (".*")(?: \(window scope\))?; computer\.app\(\d+\)\.read\(window=\1\)\.')
_DETAIL = re.compile(r"Detailed observation: Window (\d+); window=\1")
_MEMBER = re.compile(r'\twindow=(\d+) (".*)')
_HEADING = re.compile(r"(Window|[\w -]+ source) (\d+):(.*); window=\2( .*)?")
_FOCUS = re.compile(
    r"(Reported AX focus in window |Reported input window: |Scope: Window |"
    r"(?:Menu|Popup|Content) for window=)([0-9]+)(.*)"
)


class UnknownWindow(ValueError):
    code = "unknown_reference"


class Windows:
    member = "\t{title} → open {handle}"

    def __init__(self, sequence):
        self.sequence = sequence
        self.handles = {}
        self.sources = {}

    def publish(self, owner, ref, call=-1):
        # int on the reader, "@window:N" on the writer. Neither title nor
        # equality of the numeric suffix proves cross-connection identity.
        key = owner, ref
        if key not in self.handles:
            handle = f"W{next(self.sequence)}"
            self.handles[key] = handle
            self.sources[handle] = owner, ref, call
        return self.handles[key]

    def directory(self, result, call=-1):
        return [
            dict(
                app, windows=[dict(w, ref=self.publish(app["appRef"], w["ref"], call)) for w in app.get("windows", [])]
            )
            for app in result
        ]

    def project(self, view, ui):
        if not ui.get("tree") or not getattr(view, "window_refs", ()):
            return ui
        refs = set(view.window_refs)
        lines = ui["tree"].split("\n")
        owner = ui.get("app", "")
        single = _SINGLE.fullmatch(lines[0])
        if single:
            ref = int(single[1])
            if ref in refs and json.loads(single[3]) == owner:
                lines[0] = f"Window {self.publish(owner, ref)}{single[2]}, App: {single[3]}"
        directory = True
        for i, line in enumerate(lines):
            if line.startswith(("Tree:", "AX:")):
                directory = False
            if directory:
                m = _MEMBER.fullmatch(line)
                if m and int(m[1]) in refs:
                    lines[i] = self.member.format(title=m[2], handle=self.publish(owner, int(m[1])))
                    continue
                m = _DETAIL.fullmatch(line)
                if m and int(m[1]) in refs:
                    lines[i] = f"Detailed observation: Window {self.publish(owner, int(m[1]))}"
                    continue
            m = _HEADING.fullmatch(line)
            if m and int(m[2]) in refs:
                lines[i] = f"{m[1]} {self.publish(owner, int(m[2]))}:{m[3]}{m[4] or ''}"
                continue
            m = _FOCUS.fullmatch(line)
            if m and int(m[2]) in refs:
                lines[i] = f"{m[1].removesuffix('window=')}{self.publish(owner, int(m[2]))}{m[3]}"
        return dict(ui, tree="\n".join(lines))

    def resolve(self, handle, view, call=0):
        owner, ref, issued = self.sources.get(handle, (None, None, -1))
        # A new directory result in this very batch wasn't in the deciding request.
        if isinstance(ref, str) and issued < call:
            return "open " + json.dumps(ref)
        if isinstance(ref, int) and ref in getattr(view, "window_refs", ()) and owner == view.state().get("app", ""):
            return f"open window={ref}"
        raise UnknownWindow(
            f"{handle} 未在当前窗口目录或本次查询中发布。请按最新观察或 list_windows 的完整 W 引用操作。"
        )
