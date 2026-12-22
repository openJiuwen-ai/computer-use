# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Paid DashScope Realtime smoke test. Use --text for a synthetic animation and silent PCM.

Set DASHSCOPE_WORKSPACE_ID and DASHSCOPE_API_KEY in the environment.
For the two-image audio test, record the following words in a WAV file.
"Look at the two pictures. Please use the report colors tool to report the color
of each circle in order. Then tell me the result."
"""

import argparse
import asyncio
import io
import json
import os
import wave
from time import monotonic

from PIL import Image, ImageDraw


def circle(color):
    image = Image.new("RGB", (512, 384), "white")
    ImageDraw.Draw(image).ellipse((128, 64, 384, 320), fill=color)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG")
    return buffer.getvalue()


async def stream_input(session, wav):
    frames = {2: circle("red"), 32: circle("blue")}
    loop = asyncio.get_running_loop()
    start = loop.time()
    for chunk, offset in enumerate(range(0, wav.getnframes(), 1600), start=1):
        count = min(1600, wav.getnframes() - offset)
        pcm = wav.readframes(count)
        if len(pcm) != 2 * count:
            raise ValueError("Truncated WAV")
        await session.push_audio(pcm)
        if chunk in frames:
            await session.push_frame(frames[chunk])
        await asyncio.sleep(max(0, start + (offset + count) / 16000 - loop.time()))
    await session.commit()


async def check(wav):
    from computer_use_agent.cli.live import terminal_message
    from computer_use_agent.realtime import DashScopeRealtime, ToolSpec, run_response

    tool = ToolSpec(
        "report_colors",
        "Report colors of the two circles, in order of arrival.",
        {
            "type": "object",
            "properties": {"first": {"type": "string"}, "second": {"type": "string"}},
            "required": ["first", "second"],
        },
    )
    output = []
    reported = False

    async def execute(call):
        nonlocal reported
        if call.name != tool.name or call.arguments != {"first": "red", "second": "blue"}:
            raise AssertionError("Expected report_colors with red followed by blue")
        reported = True
        output.clear()
        return json.dumps({"receipt": "OK-47"})

    async with DashScopeRealtime(
        workspace_id=os.environ["DASHSCOPE_WORKSPACE_ID"],
        api_key=os.environ["DASHSCOPE_API_KEY"],
        instructions=(
            "Call report_colors exactly once with the two English color names in order, then output only the receipt."
        ),
        tools=(tool,),
    ) as session:
        await stream_input(session, wav)
        await run_response(session, on_text=output.append, execute=execute, max_calls=1)
    if not reported or "".join(output).strip() != "OK-47":
        raise AssertionError("Missing tool call or incorrect receipt")
    terminal_message("PASS  Two ordered frames, one verified tool call, receipt OK-47")


async def check_text():
    from computer_use_agent.cli.live import terminal_message
    from computer_use_agent.realtime import DashScopeRealtime, ToolSpec, run_response
    from computer_use_agent.realtime.dashscope_realtime import SILENT_CHUNK
    from computer_use_agent.realtime.vision import ActionVision, Frame, FrameSampler

    class Circles:
        def __init__(self):
            self.index = 0
            self.frames = [circle(color) for color in ("red", "purple", "green")]
            self.sampled = [asyncio.Event() for _ in self.frames]

        async def capture(self):
            frame = Frame(self.frames[self.index], monotonic(), (512, 384), (512, 384), 0, 0)
            self.sampled[self.index].set()
            return frame

    source = Circles()
    vision = ActionVision(FrameSampler(source, fps=1.0))
    first = await vision.sampler.sample(force=True)
    tool = ToolSpec("advance", "Run the animation once.", {"type": "object", "properties": {}})
    output = []

    async def execute(call):
        if call.name != tool.name or call.arguments:
            raise AssertionError("Expected one advance call without arguments")
        output.clear()
        source.index = 1
        await asyncio.wait_for(source.sampled[1].wait(), timeout=10)
        source.index = 2
        return json.dumps({"completed": True})

    async with DashScopeRealtime(
        workspace_id=os.environ["DASHSCOPE_WORKSPACE_ID"],
        api_key=os.environ["DASHSCOPE_API_KEY"],
        instructions=(
            "Observe the circle, then call advance exactly once. Watch the circle during and after the animation. "
            "Reply only with a JSON object containing three keys initial, middle, final. "
            "Each value must be the single English color name seen at that stage."
        ),
        tools=(tool,),
    ) as session:
        await session.push_audio(SILENT_CHUNK)
        await session.push_frame(first.jpeg)
        vision.submitted(first)
        await session.commit()
        await run_response(session, on_text=output.append, execute=execute, max_calls=1, vision=vision)
    if not all(event.is_set() for event in source.sampled):
        raise AssertionError("Missing tool call or animation frame")
    if json.loads("".join(output).lower()) != {"initial": "red", "middle": "purple", "final": "green"}:
        raise AssertionError("Unexpected initial, intermediate or final circle color")
    terminal_message("PASS  Text task, one tool call, all three ordered frame colors verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--text", action="store_true", help="Check synthetic frames during and after a local tool call")
    mode.add_argument("wav", nargs="?", help="16 kHz mono PCM16 WAV, at least 3.2 seconds")
    args = parser.parse_args()
    if args.text:
        asyncio.run(check_text())
        return
    with wave.open(args.wav, "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (16000, 1, 2, "NONE"):
            parser.error("Expected 16 kHz mono PCM16 WAV")
        if wav.getnframes() < 51200:
            parser.error("Record at least 3.2 seconds of audio")
        asyncio.run(check(wav))


if __name__ == "__main__":
    main()
