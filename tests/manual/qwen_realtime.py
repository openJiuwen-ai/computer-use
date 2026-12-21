# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Paid DashScope Realtime smoke test. Sends a supplied WAV and two synthetic images.

Set DASHSCOPE_WORKSPACE_ID and DASHSCOPE_API_KEY in the environment. Record the following words.
"Look at the two pictures. Please use the report colors tool to report the color
of each circle in order. Then tell me the result."
"""

import argparse
import asyncio
import io
import json
import os
import sys
import wave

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
    sys.stdout.write("PASS  Two ordered frames, one verified tool call, receipt OK-47\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("wav", help="16 kHz mono PCM16 WAV, at least 3.2 seconds")
    args = parser.parse_args()
    with wave.open(args.wav, "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (16000, 1, 2, "NONE"):
            parser.error("Expected 16 kHz mono PCM16 WAV")
        if wav.getnframes() < 51200:
            parser.error("Record at least 3.2 seconds of audio")
        asyncio.run(check(wav))


if __name__ == "__main__":
    main()
