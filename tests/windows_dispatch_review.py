# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""List review locations in a patch. A match is never a runtime denial or a release verdict."""

import argparse
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOTS = ("computer_use_engine", "os_adapter/windows", "interface_adapter/mcp")
RULES = re.compile(
    r"\b(?:raise|throw|refuse|return|continue|break|filter|where|skip|exclude|empty)\b"
    r"|(?:admi(ssion|t)|capabilit|supported|eligible|precondition|readiness|candidates?|available|"
    r"retry|replan|budget|deadline|timeout|validat|protocol|cleanup|dispatch|revok|permission|terminal)",
    re.IGNORECASE,
)
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")


def additions(patch):
    filename, number = None, 0
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            filename = None
        elif line.startswith("+++ b/"):
            filename = line[6:]
        elif filename is not None and (match := HUNK.match(line)):
            number = int(match[1])
        elif filename is not None and line.startswith("+"):
            if filename.endswith((".py", ".pyi", ".cs", ".rs")) and RULES.search(line):
                yield filename, number
            number += 1
        elif line.startswith(" "):
            number += 1


def report(patch):
    grouped = defaultdict(list)
    for path, number in additions(patch):
        grouped[path].append(str(number))
    yield "## Windows dispatch review"
    yield ""
    yield "For each changed rejection or filter, document the route and stage, concrete conflict, behavior when"
    yield "evidence is missing, remaining alternatives and regression case. Check zero submissions separately from"
    yield "uncertain submissions and confirm that no directed command was promoted to global input."
    yield ""
    yield f"Advisory matches across {len(grouped)} files. Behavioral tests determine the CI result."
    for path, numbers in sorted(grouped.items()):
        clean = re.sub(r"[^a-zA-Z0-9./_-]", "_", path)
        yield f"- {clean} · lines {', '.join(numbers)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="HEAD", help="Compare the working tree against this revision")
    base = parser.parse_args().base
    if not re.fullmatch(r"HEAD(?:\^)?|[a-fA-F0-9]{40}", base):
        parser.error("expected HEAD, HEAD^, or a commit hash")
    patch = subprocess.check_output(
        ["git", "diff", "--no-ext-diff", "--no-color", "-U0", base, "--", *ROOTS],
        cwd=Path(__file__).resolve().parents[1], encoding="utf-8", errors="replace",
    )
    summary = "\n".join(report(patch)) + "\n"
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as output:
            output.write(summary)
    else:
        sys.stdout.write(summary)


if __name__ == "__main__":
    main()
