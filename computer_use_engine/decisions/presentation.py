# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Present bounded choices and changes against the last accepted text turn."""

import json


def same_json(left, right):
    """Compare JSON values while preserving the distinction between booleans and numbers."""
    if left is right:
        return True
    if isinstance(left, bool) or isinstance(right, bool):
        return False
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same_json(value, right[key]) for key, value in left.items())
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    return left == right


def state_update(context, previous):
    if previous is None:
        return {"state": dict(context)}
    changed = {
        key: value for key, value in context.items() if key not in previous or not same_json(previous[key], value)
    }
    removed = [key for key in previous if key not in context]
    update = {}
    if changed:
        update["set"] = changed
    if removed:
        update["remove"] = removed
    return update


def _rows(choices):
    return "\n".join(f"{key}\t{json.dumps(label, ensure_ascii=False)}" for key, label in choices.items())


def choice_page(question, previous=None):
    """Single questions are self-contained. Paired decisions refer to their last operation/target pages."""
    choices = question.choices
    name = question.node

    def complete_page():
        return f"{question.question}\n{name} page (complete)\nID\tDescription\n{_rows(choices)}"

    if previous is None or previous.node != name:
        return complete_page()
    before = previous.choices
    changes = []
    removed = [key for key in before if key not in choices]
    if removed:
        changes.append("Remove IDs: " + " ".join(removed))
    updates = {key: value for key, value in choices.items() if before.get(key) != value}
    if updates:
        changes.append("Add/update:\n" + _rows(updates))
    # Removing IDs and appending new ones preserves order except when the page was re-ranked.
    implied = [key for key in before if key in choices] + [key for key in choices if key not in before]
    if implied != list(choices):
        changes.append("Current order: " + " ".join(choices))
    opening = question.question + "\n" if question.question != previous.question else ""
    if not changes:
        return opening + f"{name} page unchanged."
    patch = opening + f"{name} page changes:\n" + "\n".join(changes)
    complete = complete_page()
    return patch if len(patch) < len(complete) else complete
