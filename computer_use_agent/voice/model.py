# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Locate and verify local voice models, or prepare the default user cache."""

from __future__ import annotations

import hashlib
import logging
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory

_LOG = logging.getLogger(__name__)

VAD_SHA256 = "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"
VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
SENSEVOICE_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
# Only the desktop installers add this directory beside the installed module.
BUNDLED_SENSEVOICE = Path(__file__).with_name("sensevoice")
SENSEVOICE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2"
)
# Integrity checks apply only to new downloads from the published release and its mirror.
SENSEVOICE_FILES = (
    (
        "model.int8.onnx",
        (
            "https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/"
            "resolve/main/model.int8.onnx"
        ),
        "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51",
    ),
    (
        "tokens.txt",
        "https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/tokens.txt",
        "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc",
    ),
)
# GitHub release digest for the official archive. An empty value skips the archive and uses
# the per-file downloads, whose hashes are already pinned.
SENSEVOICE_SHA256 = "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e"

SPEAKER_FILES = (
    (
        "convtasnet_16k.onnx",
        "https://huggingface.co/welcomyou/convtasnet-libri2mix-16k-onnx/resolve/main/convtasnet_16k.onnx",
        "22185d8e13bf5251c0eeab09e52099ac76c063cd9a5e5df1f5c242f535f6f151",
    ),
    (
        "3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx",
        (
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
            "3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx"
        ),
        "e6af4d4c444f3dab01d991bb9b7d5af98eb979e329f6c8880a19d5553561ed25",
    ),
)


def voice_dir() -> Path:
    return Path.home() / ".computer-use" / "voice"


def _prepare_cache() -> Path:
    path = voice_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def speaker_models() -> tuple[Path | None, Path | None]:
    """Read the optional Conv-TasNet and CAM++ weights without triggering a download."""

    def checked(name: str, _url: str, digest: str) -> Path | None:
        try:
            path = voice_dir() / name
            return path if path.is_file() and _digest(path) == digest else None
        except OSError:
            return None

    return checked(*SPEAKER_FILES[0]), checked(*SPEAKER_FILES[1])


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


class LocalModelError(ValueError):
    """A configuration diagnostic safe to show in the panel and console."""


class _DecoderUnavailable(LocalModelError):
    """Downloading another model cannot repair the decoder environment."""


def sensevoice_paths(root: Path) -> tuple[Path, Path]:
    weights = root / "model.int8.onnx"
    if not weights.is_file() and (root / "model.onnx").is_file():
        weights = root / "model.onnx"
    return weights, root / "tokens.txt"


def _probe_sensevoice(weights: Path, tokens: Path, python: str | Path) -> bool:
    # sherpa-onnx can terminate its process on an incompatible graph or malformed token ID.
    try:
        result = subprocess.run(
            [python, "-IB", "-X", "utf8", Path(__file__).with_name("asr.py"), weights, tokens],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise LocalModelError("听写模型试加载超时，请检查模型并重试。") from exc
    if result.returncode == 2:
        raise _DecoderUnavailable("无法启动听写校验，请检查 sherpa-onnx 和 NumPy 是否已安装。")
    return result.returncode == 0


def sensevoice_status(root: Path, *, python: str | Path = sys.executable) -> tuple[str, str]:
    """Test the candidate in place without modifying it or comparing it with a published model."""
    try:
        weights, tokens = sensevoice_paths(root)
        missing = []
        if not weights.is_file():
            missing.append("model.int8.onnx 或 model.onnx")
        if not tokens.is_file():
            missing.append("tokens.txt")
        if missing:
            return "missing", f"缺少文件 {'、'.join(missing)}。"
        for path in (weights, tokens):
            with path.open("rb") as stream:
                if not stream.read(1):
                    return "invalid", f"{path.name} 是空文件。"
        if not _probe_sensevoice(weights, tokens, python):
            return "invalid", f"试解码校验失败，请检查 {weights.name} 与 tokens.txt 是否配套并兼容 SenseVoice Small。"
    except _DecoderUnavailable as error:
        return "unavailable", str(error)
    except LocalModelError as error:
        return "invalid", str(error)
    except OSError:
        return "invalid", "无法读取听写模型，请检查目录和文件权限。"
    return "ready", "SenseVoice Small 已通过试加载和解码校验。"


def _installed(root: Path) -> bool:
    return sensevoice_status(root)[0] == "ready"


def imported_sensevoice_dir() -> Path:
    # An automatic download must never replace a user's only copy of their model.
    return voice_dir() / "sensevoice-local"


def default_sensevoice() -> tuple[Path, str, str]:
    """Resolve imports before the read-only bundle. Repairs always target the user cache."""
    cache = voice_dir() / SENSEVOICE_NAME
    for root, prefix in ((imported_sensevoice_dir(), "已导入的 "), (cache, ""), (BUNDLED_SENSEVOICE, "内置 ")):
        state, message = sensevoice_status(root)
        if state == "ready":
            return root, state, prefix + message
        if state == "unavailable":
            return root, state, message
        if root == cache:
            repair = cache, state, message
    return repair


def _default_for_load() -> tuple[Path, bool]:
    root, state, message = default_sensevoice()
    if state == "unavailable":
        raise LocalModelError(message)
    return root, state == "ready"


def _inside(destination: Path, target: Path) -> bool:
    return target == destination or destination in target.parents


def _check_archive(bundle: tarfile.TarFile, destination: Path) -> None:
    for member in bundle.getmembers():
        target = (destination / member.name).resolve()
        if not _inside(destination, target):
            raise RuntimeError("模型压缩包包含不安全路径")
        if member.issym() or member.islnk():
            link = Path(member.linkname)
            linked = link if link.is_absolute() else target.parent / link
            if not _inside(destination, linked.resolve()):
                raise RuntimeError("模型压缩包包含不安全路径")


def _extract_archive(archive: Path, destination: Path) -> None:
    with tarfile.open(archive, "r:bz2") as bundle:
        _check_archive(bundle, destination)
        if hasattr(tarfile, "data_filter"):
            bundle.extractall(destination, filter="data")
        else:
            bundle.extractall(destination)


def _stage_weight(source: Path, stage: Path, name: str, digest: str) -> None:
    shutil.copyfile(source / name, stage / name)
    if _digest(stage / name) != digest:
        raise ValueError(f"{name} 校验失败，请核对模型版本。")


def _publish_sensevoice(root: Path, stage: Path) -> None:
    """Install the tested pair together, restoring previous files on a failed move."""
    root.mkdir(exist_ok=True)
    previous = stage / "previous"
    previous.mkdir()
    moved = []
    try:
        for name in ("model.int8.onnx", "model.onnx", "tokens.txt"):
            path = root / name
            if path.is_file():
                path.replace(previous / name)
        for path in sensevoice_paths(stage):
            target = root / path.name
            path.replace(target)
            moved.append(target)
    except OSError:
        for target in moved:
            target.unlink(missing_ok=True)
        for backup in previous.iterdir():
            backup.replace(root / backup.name)
        raise


def import_sensevoice(source: Path) -> Path:
    """Check the actual combination being installed, including a CLI repair of one file."""
    weights, tokens = sensevoice_paths(source)
    if not weights.exists() and not tokens.exists():
        raise ValueError("目录中未找到可导入的听写或选声模型。")
    root = imported_sensevoice_dir()
    fallback = root if root.is_dir() else voice_dir() / SENSEVOICE_NAME
    with TemporaryDirectory(dir=_prepare_cache()) as folder:
        stage = Path(folder)
        for supplied, cached in zip((weights, tokens), sensevoice_paths(fallback), strict=True):
            path = supplied if supplied.exists() else cached
            if not path.is_file():
                raise LocalModelError(f"缺少文件 {supplied.name}。")
            shutil.copyfile(path, stage / path.name)
        state, message = sensevoice_status(stage)
        if state != "ready":
            raise LocalModelError(message)
        _publish_sensevoice(root, stage)
    return root


def import_voice(source: Path) -> tuple[Path | None, list[Path]]:
    """Allow speaker-only installs. Validate all supplied weights before replacing any."""
    speakers = [(name, digest) for name, _, digest in SPEAKER_FILES if (source / name).exists()]
    if not speakers:
        return import_sensevoice(source), []
    root = _prepare_cache()
    with TemporaryDirectory(dir=root) as folder:
        stage = Path(folder)
        for name, digest in speakers:
            _stage_weight(source, stage, name, digest)
        dictation = None
        if any(path.exists() for path in sensevoice_paths(source)):
            dictation = import_sensevoice(source)
        for name, _ in speakers:
            (stage / name).replace(root / name)
    return dictation, [root / name for name, _ in speakers]


def prepare_speakers() -> list[Path]:
    """Explicit preparation only. Keep it outside the microphone startup path."""
    root = _prepare_cache()
    missing = [spec for spec, cached in zip(SPEAKER_FILES, speaker_models(), strict=True) if cached is None]
    paths = [root / name for name, _, _ in SPEAKER_FILES]
    if not missing:
        return paths
    with TemporaryDirectory(dir=root) as folder:
        stage = Path(folder)
        for name, url, digest in missing:
            ensure_file(stage / name, url, digest)
        for file in stage.iterdir():
            file.replace(root / file.name)
    return paths


def _local_sensevoice(directory: str | Path) -> tuple[Path, Path]:
    if not directory:
        raise LocalModelError("请将 asr.model_dir 设为本机 SenseVoice Small 模型目录。")
    root = Path(directory)
    state, message = sensevoice_status(root)
    if state == "ready":
        return sensevoice_paths(root)
    raise LocalModelError(f"请检查 asr.model_dir。{message}")


def download_sensevoice(stage: Path, progress=None) -> None:
    """Download a complete release into an empty staging area, never into an active model."""
    with TemporaryDirectory(dir=stage) as folder:
        destination = Path(folder).resolve()
        if SENSEVOICE_SHA256:
            try:
                archive = ensure_file(destination / "model.tar.bz2", SENSEVOICE_URL, SENSEVOICE_SHA256, progress)
                _extract_archive(archive, destination)
            except (OSError, tarfile.TarError, RuntimeError, HTTPException, EOFError):
                # The individual downloads below also repair an incomplete extraction.
                pass
        for name, url, digest in SENSEVOICE_FILES:
            staged = ensure_file(destination / SENSEVOICE_NAME / name, url, digest, progress)
            staged.replace(stage / name)


def ensure_sensevoice(progress=None, *, on_missing=None, model_dir: str | Path | None = None) -> tuple[Path, Path]:
    if model_dir is not None:
        return _local_sensevoice(model_dir)
    root, ready = _default_for_load()
    if not ready:
        if on_missing is not None:
            on_missing()
        with TemporaryDirectory(dir=_prepare_cache()) as folder:
            stage = Path(folder)
            download_sensevoice(stage, progress)
            # A slower download must not overwrite a compatible model imported in the meantime.
            root, ready = _default_for_load()
            if not ready:
                _publish_sensevoice(root, stage)
    return sensevoice_paths(root)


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
