# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Input shared by the ordinary Agent and Serial desktop turns, independent of MCP."""

from contextvars import ContextVar

turn_updates = ContextVar("computer_use_turn_updates", default=None)

SPEECH = """Speech: each numbered utterance replaces earlier versions of that utterance only.
Even 终稿 can contain homophones, misspellings, omissions or misplaced sentence breaks.
Use context and the current UI to silently correct clear transcription errors in speech only. Preserve typed input.
If ambiguity could change the action, target, amount or exact wording, ask before acting on it.
Apply later instructions to earlier goals, including cancellations. Keep unaffected goals.
While 未定稿, immediately do clear, authorized, reversible steps. Judge reversibility by actual effects.
Separate them from hard-to-undo steps (send, publish, delete, etc.) which MUST wait for 终稿.
End with WAIT alone only while awaiting 终稿. Never infer consent from finalization.
After corrections inspect actual effects. Repair only verified reversible changes you made, preserving user edits.
For irreversible or uncertain effects ask before remediation. Never repeat an effect.
On 识别失败 preserve progress, never use the failed text as final, ask only for missing input."""
