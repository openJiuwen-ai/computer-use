# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Decode the signed macOS helper's 16 kHz mono PCM. Swift owns capture and endpointing."""

import base64
import json
import sys

from .zipformer import Decoder, load_recognizer


def recognize(messages, decoder):
    phrase = None
    for message in messages:
        key = message["phrase"]
        if message.get("cancel"):
            if key == phrase:
                decoder.reset()
                phrase = None
            continue
        final = message.get("final", False)
        if final and key != phrase:
            continue
        if key != phrase:
            if phrase is not None:
                decoder.reset()
            phrase = key
        audio = base64.b64decode(message.get("pcm", ""), validate=True)
        text = decoder.feed(audio, final=final)
        # Equal hypotheses from distinct decoder steps confirm stable clauses and rewrites.
        if final or text:
            yield {"phrase": key, "text": text, "final": final}
        if final:
            phrase = None


def _send(output, frame):
    output.write(json.dumps(frame, ensure_ascii=False) + "\n")
    output.flush()


def main():
    try:
        model = load_recognizer()
        decoder = Decoder(model, 16000)
    except (ImportError, OSError):
        _send(sys.stdout, {"error": "请安装 macOS 面板的 live 依赖并检查模型目录权限。"})
        return
    except (ValueError, RuntimeError):
        _send(sys.stdout, {"error": "请运行 jiuwen-cua-voice 准备或修复中文模型。"})
        return
    _send(sys.stdout, {"ready": True})
    for result in recognize(map(json.loads, sys.stdin), decoder):
        _send(sys.stdout, result)


if __name__ == "__main__":
    main()
