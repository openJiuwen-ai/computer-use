# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Replay mono 16 kHz PCM WAV through normal Mac dictation. Emit one JSON record per file."""

import argparse
import base64
import json
import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def sample(path):
    with wave.open(str(path), "rb") as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (16000, 1, 2):
            raise ValueError(f"{path} 需要 16 kHz 单声道 16 位 PCM WAV")
        pcm = audio.readframes(audio.getnframes())
    # Estimate acoustic boundaries independently of the panel's changing endpoint logic.
    signal = np.frombuffer(pcm, "<i2").astype(np.float64) / 32768
    frames = np.pad(signal, (0, -len(signal) % 160)).reshape(-1, 160)
    active = np.flatnonzero(np.sqrt(np.mean(frames**2, axis=1)) >= 0.01)
    return {
        "file": path.name,
        "onsetMs": int(active[0]) * 10 if active.size else None,
        "endMs": (int(active[-1]) + 1) * 10 if active.size else None,
        "pcm": base64.b64encode(pcm + bytes(48000)).decode("ascii"),
    }


def replay(files):
    here = Path(__file__).resolve().parent
    cli = here.parents[2] / "computer_use_agent" / "cli"
    desktop = cli / "desktop"
    sources = ["Microphone", "ForegroundTracker", "VoiceCapture", "LocalDictation", "VoiceActivity"]
    with TemporaryDirectory() as build:
        swift = [cli / "panel" / f"{name}.swift" for name in sources] + [here / "MacReplay.swift"]
        swiftc = ["xcrun", "swiftc", "-swift-version", "5", "-module-cache-path", Path(build) / "modules"]
        subprocess.run([*swiftc, *swift, "-o", Path(build) / "Replay"], check=True)
        tsc = desktop / "node_modules" / ".bin" / "tsc"
        subprocess.run([tsc, "--outDir", build], cwd=desktop, check=True, stdout=sys.stderr)
        command = ["node", here / "mac_replay.cjs", build, sys.executable]
        with subprocess.Popen(command, stdin=subprocess.PIPE, text=True) as node, node.stdin as stream:
            for path in files:
                stream.write(json.dumps(sample(path)) + "\n")
        if node.returncode:
            raise SystemExit(node.returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, nargs="+")
    replay(parser.parse_args().wav)
