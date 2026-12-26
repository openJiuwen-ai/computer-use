# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import hashlib
import runpy
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, call
from urllib.error import HTTPError

import pytest

_GENERATOR = Path(__file__).resolve().parents[2] / "computer_use_engine/interaction/read/accessibility/build_unicode.py"


@pytest.fixture
def unicode_input(tmp_path, monkeypatch):
    fetch, pause = Mock(), Mock()
    monkeypatch.setenv("CARGO_HOME", str(tmp_path))
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    monkeypatch.setattr("time.sleep", pause)
    generator = runpy.run_path(str(_GENERATOR))
    generator["_INPUTS"]["LICENSE"] = ("LICENSE", hashlib.sha256(b"verified").hexdigest())
    return generator["unicode_notice"], fetch, pause


def test_unicode_download_recovers_from_busy_origin_and_reuses_verified_cache(unicode_input):
    read, fetch, pause = unicode_input
    busy = HTTPError("https://example.invalid/data", 503, "Backend.max_conn reached", {}, None)
    fetch.side_effect = [busy, BytesIO(b"verified")]
    assert read() == "verified"
    assert read() == "verified"
    assert busy.closed
    assert fetch.call_count == 2
    assert fetch.call_args_list[0] == fetch.call_args_list[1]
    pause.assert_called_once_with(1)


@pytest.mark.parametrize("status,attempts", [(404, 1), (503, 3)])
def test_unicode_download_preserves_http_errors_and_bounds_retries(unicode_input, status, attempts):
    read, fetch, pause = unicode_input
    errors = [HTTPError("https://example.invalid/data", status, "HTTP failure", {}, None) for _ in range(attempts)]
    fetch.side_effect = errors
    with pytest.raises(HTTPError) as caught:
        read()
    assert caught.value is errors[-1]
    caught.value.close()
    assert fetch.call_count == attempts
    expected = [call(1), call(2)] if attempts == 3 else []
    assert pause.call_args_list == expected


def test_unicode_download_does_not_retry_or_cache_a_checksum_mismatch(unicode_input):
    read, fetch, pause = unicode_input
    fetch.side_effect = [BytesIO(b"corrupt"), BytesIO(b"verified")]
    with pytest.raises(ValueError, match="Unexpected SHA-256"):
        read()
    pause.assert_not_called()
    assert read() == "verified"
    assert fetch.call_count == 2


def test_unicode_build_tables_preserve_python_and_regex_classification():
    generator = runpy.run_path(str(_GENERATOR))
    python_data = """0000;<control>;Cc;0;BN
0020;SPACE;Zs;0;WS
0030;DIGIT ZERO;Nd;0;EN
0041;LATIN CAPITAL LETTER A;Lu;0;L
00AD;SOFT HYPHEN;Cf;0;BN
0301;COMBINING ACUTE ACCENT;Mn;230;NSM
05D0;HEBREW LETTER ALEF;Lo;0;R
4E00;<CJK Ideograph, First>;Lo;0;L
4E02;<CJK Ideograph, Last>;Lo;0;L"""
    regex_data = python_data + "\n1C89;CYRILLIC CAPITAL LETTER TJE;Lu;0;L"
    tables = generator["character_tables"](python_data, "4E00..4E02;W # Lo", regex_data)

    def contains(table, point):
        return any(start <= point < stop for start, stop in tables[table])

    assert contains("NON_PRINTABLE", 0)
    assert not contains("NON_PRINTABLE", ord(" "))
    assert tables["RTL_RANGES"] == [(0x05D0, 0x05D1)]
    assert tables["DECIMAL_DIGIT"] == [(ord("0"), ord("1"))]
    assert tables["ALPHABETIC"] == [(0x05D0, 0x05D1), (0x4E00, 0x4E03)]
    assert tables["ZERO"] == [(0x00AD, 0x00AE), (0x0301, 0x0302)]
    assert contains("WIDE", 0x4E01)
    assert not contains("WIDE", ord("A"))
    # A character assigned after Unicode 14 is still unassigned and wide
    # for the Python predicates, while the regex predicate treats it as a letter.
    assert contains("CATEGORY_C", 0x1C89)
    assert contains("WIDE", 0x1C89)
    assert contains("LETTER_OR_NUMBER", 0x1C89)
