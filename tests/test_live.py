"""Live smoke tests, one per vertical. Opt in with XE_LIVE=1.

    XE_LIVE=1 pytest -m live

Default terms are broad enough to always hit; override with XE_LIVE_TERM
(cars) / XE_LIVE_PROPERTY_TERM (property). Read-only, <=3 results per call.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("XE_LIVE") != "1", reason="set XE_LIVE=1"
    ),
]

CARS_TERM = os.environ.get("XE_LIVE_TERM") or "toyota"
PROPERTY_TERM = os.environ.get("XE_LIVE_PROPERTY_TERM") or "αθήνα"
MOTO_TERM = os.environ.get("XE_LIVE_MOTO_TERM") or "yamaha"
JOBS_URL = "https://www.xe.gr/εργασία/θέσεις-εργασίας?free_text=python"


def _run(*args: str) -> tuple[int, dict]:
    completed = subprocess.run(
        [sys.executable, "-m", "xe_cli", *args, "--json"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    return completed.returncode, json.loads(completed.stdout)


def _assert_search(document: dict, *, section: str) -> list[dict]:
    assert document["ok"] is True, document
    assert document["command"] == "search"
    assert document["section"] == section, document
    assert document["count"] == len(document["results"])
    assert 1 <= document["count"] <= 3
    assert document["total_results"] >= document["count"]
    assert len({row["id"] for row in document["results"]}) == document["count"]
    for row in document["results"]:
        assert row["id"]
        assert row["title"]
        assert row["url"].startswith("https://www.xe.gr/")
        assert row["price"] is None or isinstance(row["price"], (int, float))
    return document["results"]


def test_live_cars_search():
    code, document = _run("search", CARS_TERM, "--section", "automoto", "-n", "3")
    assert code == 0, document
    _assert_search(document, section="automoto")


def test_live_property_search_and_show():
    code, document = _run("search", PROPERTY_TERM, "--section", "property", "-n", "3")
    assert code == 0, document
    first = _assert_search(document, section="property")[0]
    code, detail = _run("show", first["url"])
    assert code == 0, detail
    assert detail["listing"]["id"] == first["id"]
    assert detail["listing"]["price"] == first["price"]


def test_live_motorcycles_search_and_show():
    code, document = _run("search", MOTO_TERM, "--section", "moto", "-n", "3")
    assert code == 0, document
    results = _assert_search(document, section="moto")
    assert any(row["item_type"] == "moto" for row in results)
    first = results[0]
    code, detail = _run("show", first["url"])
    assert code == 0, detail
    assert detail["listing"]["id"] == first["id"]
    assert detail["listing"]["item_type"] == "moto"


def test_live_show_detail_matches_search_result():
    code, document = _run("search", CARS_TERM, "--section", "automoto", "-n", "1")
    assert code == 0, document
    first = _assert_search(document, section="automoto")[0]
    code, detail = _run("show", first["url"])
    assert code == 0, detail
    listing = detail["listing"]
    assert listing["id"] == first["id"]
    assert listing["price"] == first["price"]
    assert listing["url"] == first["url"]


PROFESSIONALS_URL = "https://www.xe.gr/professionals/results"


def test_live_professionals_search_and_show():
    code, document = _run("search", "--url", PROFESSIONALS_URL, "-n", "3")
    assert code == 0, document
    results = _assert_search(document, section="professionals")
    assert all(row["item_type"] == "professional" for row in results)
    first = results[0]
    code, detail = _run("show", first["url"])
    assert code == 0, detail
    assert detail["listing"]["id"] == first["id"]
    assert detail["listing"]["title"] == first["title"]


def test_live_professionals_zipcode_search():
    # EVRESIS is listed in Αθήνα (Ομόνοια), within 5km of postal code 10431.
    code, document = _run(
        "search", "EVRESIS", "--section", "professionals",
        "--zipcode", "10431", "-n", "3",
    )
    assert code == 0, document
    results = _assert_search(document, section="professionals")
    assert document["geo_place_id"]
    assert any(row["title"] == "EVRESIS" for row in results)


def test_live_jobs_still_unsupported():
    # Sentinel: jobs loads via JavaScript (no embedded data). If this starts
    # succeeding, jobs support landed — remove this test and add a real one.
    code, document = _run("search", "--url", JOBS_URL, "-n", "3")
    assert code != 0, document
    assert document["ok"] is False
    assert document["error"]["code"] in ("parse_error", "upstream_status")
