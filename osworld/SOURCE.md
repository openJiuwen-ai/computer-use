# Source

`jiuwen/` and `tests/` are exported from the scored code:

- Repository: https://github.com/kwangyy/OSWorld (branch `verified-agent`)
- Commit: `e141f008bc99e194279707ca3f67901ca289ec38`
- Paths: `jiuwen/` and `tests/test_jiuwen_*.py`

Three kinds of files were left out or replaced. None of them is imported or read
by the code:

- Left out: `jiuwen/docs/analysis/`, `jiuwen/docs/exp2_2026-10-08/`,
  `jiuwen/docs/EXPERIMENTS.md`, `jiuwen/docs/EXPERIMENTS_ORCHESTRATION.md`,
  `jiuwen/docs/SHORTCUT_CORRECTIONS.md` (internal experiment notes) and
  `jiuwen/task_lists/` (internal task lists).
- Replaced with a pointer to `README.md`: `jiuwen/README.md` and
  `jiuwen/docs/JIUWEN_SETUP.md`, which described the fork's own layout.

One pin was changed so that the environment still installs:

- `jiuwen/requirements-cua.txt`: `cua-driver==0.28.2` became `cua-driver==0.28.3`.
  PyPI no longer serves 0.28.2. Neither agent-core nor `jiuwen/` imports
  `cua_driver`, so the agent does not load it.

The code was then edited to pass this repository's code check (CodeCheck, the
openJiuwen coding rules). The edits change style, not behavior: docstring and
line layout, `print` calls replaced, exits moved to the
entry points, helpers in place of long expressions, files closed with `with`,
and `pylint: disable-next` comments where the code reads a private member on
purpose. The agent's tests pass before and after.

To see every difference from the commit, from this folder (`computer-use/osworld`):

```bash
F=$(mktemp -d)/fork   # outside this working tree
git clone -b verified-agent https://github.com/kwangyy/OSWorld "$F"
git -C "$F" checkout e141f008
diff -r -x __pycache__ "$F/jiuwen" jiuwen
diff <(cd "$F" && ls tests/test_jiuwen_*.py) <(ls tests/test_jiuwen_*.py)
for f in tests/test_jiuwen_*.py; do cmp "$F/$f" "$f"; done
```

Apart from the files named above, the output shows only the code-check edits.
