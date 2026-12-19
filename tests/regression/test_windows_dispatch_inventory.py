# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the Windows review surface independent of the driver's current offers."""

import ast
import runpy
from pathlib import Path


def public_calls(path):
    stubs = ast.parse(path.read_text(encoding="utf-8"))
    for owner in stubs.body:
        if not isinstance(owner, ast.ClassDef):
            continue
        for member in owner.body:
            if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)) or member.name.startswith("_"):
                continue
            args = member.args
            names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs if a.arg not in ("cls", "self")]
            yield f"{owner.name}.{member.name}({','.join(names)})"


def test_each_public_call_has_a_windows_target_mechanism_stage_and_regression_reference():
    tests = Path(__file__).parent
    matrix = tests / "windows_fixtures/dispatch_matrix.md"
    declared = set()
    for row in matrix.read_text(encoding="utf-8").splitlines():
        if not row.startswith("| ") or row.startswith(("| Signature ", "| --- ")):
            continue
        signature, target, mechanism, stages, check = (item.strip() for item in row[1:-1].split("|"))
        assert target and mechanism and signature not in declared, row
        declared.add(signature)
        assert stages and set(stages.split()) <= {"discover", "bind", "read", "prepare", "send", "observe", "cleanup"}
        reference = Path(check)
        assert (tests / reference.parent / f"test_{reference.name}.py").is_file(), row
    assert declared == set(public_calls(tests.parents[1] / "computer_use_engine/__init__.pyi"))


def test_review_lists_new_decisions_by_file_and_line_without_copying_source():
    review = runpy.run_path(str(Path(__file__).parents[1] / "windows_dispatch_review.py"))
    patch = """diff --git a/gate.py b/gate.py
--- a/gate.py
+++ b/gate.py
@@ -18 +18,2 @@
-    raise Exception()
+    value = 1
+    if candidates:
@@ -36,0 +38 @@
+        return sensitive_detail
diff --git a/Driver.cs b/Driver.cs
+++ b/Driver.cs
@@ -22,0 +23,2 @@
+if (!p.Supported)
+    throw new Failure("sensitive_detail");
diff --git a/help.md b/help.md
+++ b/help.md
@@ -0,0 +1 @@
+An early return
"""
    summary = "\n".join(review["report"](patch))
    assert "gate.py · lines 19, 38" in summary
    assert "Driver.cs · lines 23, 24" in summary
    assert "sensitive_detail" not in summary and "help.md" not in summary
    assert "Advisory matches across 2 files" in summary
