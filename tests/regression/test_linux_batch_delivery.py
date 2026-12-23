# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An action receipt alone cannot prove delivery of its post-write observation."""

import hashlib

import pytest
from manual.linux_batch import check_delivery


@pytest.mark.parametrize(
    "fault", ["wrong_owner", "different_text", "duplicate_block", "missing_receipt", "no_dispatch"]
)
def test_batch_check_rejects_unowned_or_mismatched_delivery(fault):
    text = "Committed tracking code"
    receipts = [{"number": 1}, {"number": 2, "deliveredBlocks": [1]}]
    progress = {"receiptCount": 2, "receipts": receipts}
    block = {"index": 1, "capturedAfterAction": 2, "sha256": hashlib.sha256(text.encode()).hexdigest()}
    actions = [{"status": "verified"}, {"status": "dispatched"}]
    meta = {"receipts": actions, "progress": progress, "observationBlocks": [block]}
    reply = {"content": [{"text": text}, {"text": text}], "_meta": {"computer-use": meta}}
    check_delivery(reply, 2, "Committed")
    if fault == "wrong_owner":
        block["capturedAfterAction"] = 1
    elif fault == "different_text":
        reply["content"][1]["text"] = "Committed wrong value"
    elif fault == "duplicate_block":
        receipts[0]["deliveredBlocks"] = [1]
    elif fault == "missing_receipt":
        actions.pop()
    else:
        actions[1]["status"] = "unknown"
    with pytest.raises(AssertionError):
        check_delivery(reply, 2, "Committed")
