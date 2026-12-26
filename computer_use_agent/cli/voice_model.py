# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Install pinned Zipformer assets separately from the SDK and Electron cache."""

import argparse
import hashlib
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

MODEL = "sherpa-onnx-streaming-zipformer-zh-int8-2025-06-30"
REVISION = "a65c41b60ff6b0a4da38b0e64eabf038861c2318"
BASE_URL = f"https://huggingface.co/csukuangfj/{MODEL}/resolve/{REVISION}"
MODEL_DIR = Path.home() / ".computer-use" / "voice" / MODEL / REVISION
HASHES = {
    "tokens.txt": "6193c7ea1c96d0d9a1e9652789b40d13a8a913b434a5451e93158f5a09fd6652",
    "decoder.onnx": "06522ad63cec0fdf6809f4e1db9bb4f7d710c34582e3b35db62ac60eccafac7e",
    "joiner.int8.onnx": "b34584dc6f561089e1d747fedebb3765f2caa72c927ef54d7ca55e5ae40a814b",
    "encoder.int8.onnx": "5ac51e27981bb4dab01bb9be4958453ba50c3b61c063ddda0eab23fd3671aa4f",
}


def _matches(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def installed_model() -> Path:
    """The runtime only reads local files, even if preparation failed."""
    for name, digest in HASHES.items():
        if not _matches(MODEL_DIR / name, digest):
            raise ValueError("请运行 jiuwen-cua-voice 准备或修复中文模型。")
    return MODEL_DIR


def prepare(source: Path | None = None) -> Path:
    missing = [name for name, digest in HASHES.items() if not _matches(MODEL_DIR / name, digest)]
    if not missing:
        return MODEL_DIR
    MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=MODEL_DIR.parent) as folder:
        stage = Path(folder)
        for name in missing:
            if source is not None:
                shutil.copyfile(source / name, stage / name)
            else:
                sys.stderr.write(f"正在下载 {name}…\n")
                with (
                    urlopen(f"{BASE_URL}/{name}?download=true", timeout=60) as response,
                    (stage / name).open("wb") as out,
                ):
                    shutil.copyfileobj(response, out)
            if not _matches(stage / name, HASHES[name]):
                raise ValueError(f"{name} 校验失败，请核对模型版本或重新下载。")
        MODEL_DIR.mkdir(exist_ok=True)
        for name in missing:
            (stage / name).replace(MODEL_DIR / name)
    return installed_model()


def main() -> int:
    parser = argparse.ArgumentParser(description="为 macOS 和 Windows 悬浮窗准备离线中文听写模型。")
    parser.add_argument("--import-dir", type=Path, help=f"离线导入 {MODEL} 解压后的目录")
    args = parser.parse_args()
    try:
        path = prepare(args.import_dir)
    except (OSError, ValueError) as error:
        sys.stderr.write(f"中文模型准备失败：{error}。可使用 --import-dir 从本地导入。\n")
        return 1
    sys.stdout.write(f"中文听写模型已就绪：{path}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
