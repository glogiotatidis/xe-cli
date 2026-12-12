"""Live smoke test. Opt in with XE_LIVE=1 and a real search term.

    XE_LIVE=1 XE_LIVE_TERM="widget" pytest -m live
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

TERM = os.environ.get("XE_LIVE_TERM", "")

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("XE_LIVE") != "1" or not TERM,
        reason="set XE_LIVE=1 and XE_LIVE_TERM",
    ),
]


def test_search_schema():
    completed = subprocess.run(
        [sys.executable, "-m", "xe_cli", "search", TERM, "--json", "-n", "3"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    document = json.loads(completed.stdout)
    assert document["ok"] is True
    assert document["command"] == "search"
    assert document["count"] == len(document["results"])
    assert 1 <= document["count"] <= 3
    assert len({row["id"] for row in document["results"]}) == document["count"]
    for row in document["results"]:
        assert row["id"]
        assert row["title"]
        assert row["url"].startswith("http")
        assert row["price"] is None or isinstance(row["price"], (int, float))
