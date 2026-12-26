# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Download pinned local voice models into the user cache."""

from __future__ import annotations

import hashlib
import logging
import sys
import tarfile
import urllib.request
from pathlib import Path

_LOG = logging.getLogger(__name__)

VAD_SHA256 = "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"
VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
SENSEVOICE_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
SENSEVOICE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2"
)
# Used when the official archive host cannot be reached. Hashes are the published file digests.
SENSEVOICE_FILES = (
    (
        "model.int8.onnx",
        "https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/"
        "resolve/main/model.int8.onnx",
        "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51",
    ),
    (
        "tokens.txt",
        "https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/tokens.txt",
        "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc",
    ),
)
# Filled after the archive hash is measured. An empty value skips the archive check and still
# requires the extracted model and tokens to be present.
SENSEVOICE_SHA256 = ""


def voice_dir() -> Path:
    path = Path.home() / ".computer-use" / "voice"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_file(path: Path, url: str, sha256: str, progress=None) -> Path:
    if path.is_file() and (not sha256 or _digest(path) == sha256):
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    with urllib.request.urlopen(url, timeout=30) as source, temporary.open("wb") as target:
        total = int(source.headers.get("Content-Length") or 0)
        done = 0
        if progress:
            progress(done, total)
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if sha256 and _digest(temporary) != sha256:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"模型校验失败：{path.name}")
    temporary.replace(path)
    return path


def _installed(root: Path) -> bool:
    expected = {name: digest for name, _, digest in SENSEVOICE_FILES}
    return all((root / name).is_file() and _digest(root / name) == digest for name, digest in expected.items())


def ensure_sensevoice(progress=None) -> tuple[Path, Path]:
    root = voice_dir() / SENSEVOICE_NAME
    model, tokens = root / "model.int8.onnx", root / "tokens.txt"
    if _installed(root):
        return model, tokens
    archive = voice_dir() / f"{SENSEVOICE_NAME}.tar.bz2"
    try:
        ensure_file(archive, SENSEVOICE_URL, SENSEVOICE_SHA256, progress)
        destination = voice_dir().resolve()
        with tarfile.open(archive, "r:bz2") as bundle:
            for member in bundle.getmembers():
                target = (destination / member.name).resolve()
                if destination not in target.parents and target != destination:
                    raise RuntimeError("模型压缩包包含不安全路径")
            bundle.extractall(destination)
    except (OSError, tarfile.TarError, RuntimeError):
        archive.unlink(missing_ok=True)
    if not _installed(root):
        for name, url, digest in SENSEVOICE_FILES:
            ensure_file(root / name, url, digest, progress)
    if not _installed(root):
        raise RuntimeError("本机识别模型不完整，请删除后重新下载。")
    return model, tokens


def prepare_voice_models(progress=None, *, dictation: bool = True) -> None:
    """Download the Windows speech models once. Later calls reuse the verified cache."""
    try:
        ensure_file(
            voice_dir() / "silero_vad.onnx",
            VAD_URL,
            VAD_SHA256,
            None if progress is None else lambda done, total: progress("人声检测模型", done, total),
        )
    except (OSError, RuntimeError):
        # Speech detection can fall back to the room-relative energy gate.
        pass
    if dictation:
        ensure_sensevoice(None if progress is None else lambda done, total: progress("听写模型", done, total))


def progress_text(label: str, done: int, total: int) -> str:
    if total > 0:
        return f"正在下载{label} {min(100, done * 100 // total)}%"
    return f"正在下载{label} {done // (1024 * 1024)} MB"


def main() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    _LOG.handlers.clear()
    _LOG.addHandler(handler)
    _LOG.setLevel(logging.INFO)
    _LOG.propagate = False

    def report(label: str, done: int, total: int) -> None:
        _LOG.info("%s", progress_text(label, done, total))

    _LOG.info("正在准备 Windows 本机语音模型。")
    prepare_voice_models(report)
    _LOG.info("模型已就绪：%s", voice_dir())


if __name__ == "__main__":
    main()
