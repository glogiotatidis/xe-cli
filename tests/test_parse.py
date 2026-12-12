"""Pure parser tests; no network."""

from __future__ import annotations

import pytest

from xe_cli import parse


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56 €", 1234.56),
        ("0,5", 0.5),
        ("12.50", 12.5),
        (3, 3.0),
        (2.75, 2.75),
        ("", None),
        (None, None),
        ("n/a", None),
    ],
)
def test_money(raw, expected):
    assert parse.money(raw) == expected


def test_clean_collapses_whitespace_and_entities():
    assert parse.clean("  a\n\t b  ") == "a b"
    assert parse.clean("   ") is None
    assert parse.clean(None) is None


def test_absolute_keeps_http_and_joins_relative():
    assert parse.absolute("https://cdn.example/x") == "https://cdn.example/x"
    assert parse.absolute("/p/1") == "https://www.xe.gr/p/1"


def test_normalize_search_drops_duplicates_and_incomplete_rows():
    payload = {
        "results": [
            {"id": 1, "name": " One ", "price": "1,50 €", "url": "/p/1"},
            {"id": 1, "name": "Duplicate"},
            {"id": 2, "name": ""},
            {"id": 3, "name": "Three", "price": 4, "available": True},
        ]
    }
    results = parse.normalize_search(payload)
    assert [row["id"] for row in results] == ["1", "3"]
    assert results[0]["name"] == "One"
    assert results[0]["price"] == 1.5
    assert results[0]["url"] == "https://www.xe.gr/p/1"
    assert results[1]["price"] == 4.0
