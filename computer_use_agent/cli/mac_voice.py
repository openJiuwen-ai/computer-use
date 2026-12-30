# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Decode the signed macOS helper's 16 kHz mono PCM. Swift owns capture and endpointing."""

import base64
import json
import sys
from queue import Empty, Queue
from threading import Thread

from computer_use_agent.voice.model import LocalModelError

from .dictation import MODEL_ERROR, SELECTION_ERROR, Decoder, load_recognizer, send_event


def recognize(messages, decoder):
    phrase = None
    for message in messages:
        # An idle control pipe must not postpone a pending decision indefinitely.
        if message is None:
            if phrase is None or decoder.timeout is None:
                continue
            message = {"phrase": phrase}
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
        text = decoder.feed(audio, final=final, pause=message.get("pause", False))
        if decoder.turn_end:
            position, words = decoder.turn_end
            yield {"phrase": key, "turnEnd": words, "endSample": position}
        fields = {"phrase": key}
        if decoder.reset_hypothesis:
            fields["resetHypothesis"] = True
        if final and decoder.failed:
            yield {"phrase": key, "skipped": SELECTION_ERROR, "selectionFailed": True}
        elif text is not None:
            yield {**fields, "text": text, "final": final, "endSample": decoder.end_sample}
        elif decoder.progress_sample is not None:
            yield {**fields, "progress": True, "endSample": decoder.progress_sample}
        if final:
            phrase = None


def _messages(decoder):
    queue = Queue(maxsize=300)

    def read():
        try:
            for line in sys.stdin:
                queue.put(line)
        finally:
            queue.put(None)

    Thread(target=read, daemon=True).start()
    while True:
        try:
            line = queue.get(timeout=decoder.timeout)
        except Empty:
            yield None
            continue
        if line is None:
            return
        yield json.loads(line)


def main():
    try:
        model = load_recognizer()
        decoder = Decoder(model, 16000)
    except (ImportError, OSError):
        send_event({"error": "请安装 macOS 面板的 live 依赖并检查模型目录权限。"})
        return
    except LocalModelError as error:
        send_event({"error": str(error)})
        return
    except (ValueError, RuntimeError):
        send_event({"error": MODEL_ERROR})
        return
    send_event({"ready": True})
    for result in recognize(_messages(decoder), decoder):
        send_event(result)


if __name__ == "__main__":
    main()
