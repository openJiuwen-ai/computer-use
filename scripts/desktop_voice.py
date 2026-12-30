# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Stage a SenseVoice model and test it with the desktop installation's own decoder."""

import logging
import os
import runpy
import shutil
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory

_LOG = logging.getLogger(__name__)
_NOTICE = Path(__file__).resolve().parents[1] / "OPEN_SOURCE_SOFTWARE_NOTICE.md"
_CACHE_FILES = ("model.onnx", "tokens.txt")


class _InvalidModel(ValueError):
    """A failed decoder probe can be repaired by refreshing the official cache."""


def _download(voice, stage):
    _LOG.info("正在下载 SenseVoice Small 官方模型，解压后约 240 MB。")
    try:
        voice["download_sensevoice"](stage)
    except (OSError, HTTPException, EOFError, RuntimeError) as error:
        raise RuntimeError(
            "无法获取 SenseVoice Small 官方模型。请检查网络，或用 --sensevoice-dir 指定包含 "
            "model.int8.onnx 或 model.onnx 以及 tokens.txt 的离线目录。"
        ) from error


def _stage(voice, files, python):
    target = voice["BUNDLED_SENSEVOICE"]
    with TemporaryDirectory(dir=target.parent) as folder:
        stage = Path(folder) / target.name
        stage.mkdir()
        if files is None:
            _download(voice, stage)
        else:
            for path in files:
                shutil.copyfile(path, stage / path.name)
        # One installed filename prevents an older Windows installation from shadowing an upgrade.
        if (stage / "model.int8.onnx").is_file():
            (stage / "model.int8.onnx").rename(stage / "model.onnx")
        state, message = voice["sensevoice_status"](stage, python=python)
        if state == "unavailable":
            raise RuntimeError(message)
        if state != "ready":
            raise _InvalidModel(message)
        shutil.copyfile(_NOTICE, stage / _NOTICE.name)
        stage.rename(target)


def _cache_release(target, cache):
    # Each writer publishes complete files from the same release, including concurrent builds.
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        stage = Path(folder)
        for name in _CACHE_FILES:
            shutil.copyfile(target / name, stage / name)
        for path in stage.iterdir():
            path.replace(cache / path.name)


def bundle_sensevoice(cli: Path, source: Path | None, python: Path) -> None:
    voice = runpy.run_path(str(cli.parent / "voice" / "model.py"))
    if source is not None:
        _LOG.info("使用指定的 SenseVoice Small 模型目录 %s", source)
        _stage(voice, voice["sensevoice_paths"](source), python)
        return

    # Never pick up the builder's personal dictation model for redistribution.
    override = os.environ.get("CUA_SENSEVOICE_CACHE_DIR")
    base = Path(override).expanduser() if override else Path.home() / ".computer-use/build/voice"
    cache = base / voice["SENSEVOICE_NAME"]
    try:
        if cache.is_dir():
            _stage(voice, [cache / name for name in _CACHE_FILES], python)
            _LOG.info("已复用 SenseVoice Small 构建缓存 %s", cache)
            return
    except (FileNotFoundError, IsADirectoryError, PermissionError, _InvalidModel) as error:
        _LOG.warning("SenseVoice Small 构建缓存不可用，将重新下载。%s", error)

    _stage(voice, None, python)
    try:
        _cache_release(voice["BUNDLED_SENSEVOICE"], cache)
    except OSError as error:
        _LOG.warning("SenseVoice Small 已打包，无法写入构建缓存 %s。%s", cache, error)
    else:
        _LOG.info("已保存 SenseVoice Small 构建缓存 %s", cache)
