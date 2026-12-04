# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import sys
from types import SimpleNamespace

from computer_use_native_tools.evaluation.provenance import digest, read_engine_snapshot


def test_read_engine_provenance_identifies_the_imported_binary(tmp_path, monkeypatch):
    module_name = "computer_use.interaction.read.accessibility._ax_read"
    monkeypatch.delitem(sys.modules, module_name, raising=False)
    assert read_engine_snapshot() is None
    binary = tmp_path / "loaded-read-engine.so"
    binary.write_bytes(b"imported engine")
    monkeypatch.setitem(sys.modules, module_name, SimpleNamespace(__file__=str(binary)))
    assert read_engine_snapshot() == {"module": str(binary), "sha256": digest(b"imported engine")}
