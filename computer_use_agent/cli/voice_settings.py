# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local SenseVoice settings for the desktop panel. File I/O runs off the Agent's event loop."""

from pathlib import Path

from computer_use_agent.voice import model

from . import config
from .model_store import ModelStore
from .models import ModelCatalog, SelectionError


def _selection(store, event):
    op = event.get("op")
    if op == "status":
        return store.asr_model_dir
    source = event.get("source")
    if op not in ("check", "save", "import") or source not in ("local", "default"):
        raise SelectionError("请选择听写模型来源。")
    if source == "default" and op != "import":
        return None
    directory = event.get("directory")
    if not isinstance(directory, str) or "\0" in directory or not Path(directory).is_absolute():
        raise SelectionError("请选择本地 SenseVoice Small 模型目录。")
    return directory


def _apply(store, event, result):
    op = event.get("op")
    directory = _selection(store, event)
    local = directory is not None
    result["source"] = "local" if local else "default"
    if local and not directory:
        result.update(success=op == "status", text="请检查配置中的 asr.model_dir。")
        return
    if local:
        root = Path(directory)
        state, text = model.sensevoice_status(root)
    else:
        root, state, text = model.default_sensevoice()
        if root == model.BUNDLED_SENSEVOICE:
            result["bundled"] = True
        if state in ("missing", "invalid"):
            text += "普通模式将自动下载听写模型。"
    if state == "unavailable":
        state = "invalid"
    result.update(directory=str(root), state=state, text=text)
    if op == "status" or op == "check":
        result["success"] = op == "status" or state == "ready"
        return
    if local and state != "ready":
        return
    if op == "import":
        store.check_snapshot()
        cache = model.import_sensevoice(root)
        store.set_asr_model_dir(None)
        result.update(source="default", directory=str(cache), text="已导入并使用默认缓存。")
    else:
        store.set_asr_model_dir(directory)
        result["text"] = "已切换到本地模型。" if local else f"已恢复默认模型。{text}"
    result["success"] = True


class VoiceSettings:
    """Keep the same file snapshot across edits, including a standalone realtime launch."""

    def __init__(self, store):
        self.store = store

    def handle(self, event):
        result = {
            "type": "voice_settings",
            "request": event.get("request"),
            "op": event.get("op"),
            "source": "local" if event.get("source") == "local" else "default",
            "directory": "",
            "state": "invalid",
            "success": False,
        }
        try:
            if self.store is None:
                self.store = ModelStore(config.config_path(), ModelCatalog.parse(config.read()))
            _apply(self.store, event, result)
        except (SelectionError, model.LocalModelError) as error:
            result["text"] = str(error)
        except (OSError, TypeError, ValueError, RuntimeError):
            result["text"] = "无法处理听写模型，请检查配置、文件权限和磁盘空间。"
        return result
