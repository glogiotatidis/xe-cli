"""Pure parser tests against trimmed real xe.gr payloads; no network."""

from __future__ import annotations

from pathlib import Path

import pytest

from xe_cli import parse

FIXTURES = Path(__file__).parent / "fixtures"


def _payload(name: str):
    return parse.extract_embedded((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56 €", 1234.56),
        ("87.700 €", 87700.0),
        ("24.000 €", 24000.0),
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


def test_clean_collapses_whitespace():
    assert parse.clean("  a\n\t b  ") == "a b"
    assert parse.clean("   ") is None
    assert parse.clean(None) is None


def test_extract_embedded_missing_or_broken():
    assert parse.extract_embedded("<html>no data</html>") is None
    assert parse.extract_embedded('<div data-json-data="{broken"></div>') is None


def test_automoto_results_shape():
    payload = _payload("automoto_results.html")
    results = parse.normalize_search(payload)
    assert len(results) == 2
    first = results[0]
    assert first["id"] == "330eb8f5-0da8-4653-8541-5f7bd39d300f"
    assert first["title"] == "Lexus RX"
    assert first["price"] == 87700.0
    assert first["price_text"] == "87.700 €"
    assert first["url"].startswith("https://www.xe.gr/automoto/d/aytokinhta/")
    assert first["address"] == "Καματερό, Αθήνα - Δυτικά Προάστια"
    assert first["details"]["registration_year"] == 2023
    assert first["details"]["mileage_km"] == "19.800 χλμ"
    # PII present in the raw payload must not survive normalization.
    assert "owner_email" not in first and "owner_email" not in first["details"]
    total, pages, page = parse.pagination(payload)
    assert total == 3050 and pages == 85 and page == 1


def test_property_results_shape():
    payload = _payload("property_results.html")
    results = parse.normalize_search(payload)
    assert len(results) == 1
    row = results[0]
    assert row["title"] == "Διαμέρισμα 125 τ.μ."
    assert row["price"] == 2590.0
    assert row["details"]["bedrooms"] == 3
    assert row["details"]["bathrooms"] == 2
    assert row["details"]["construction_year"] == 2008
    assert row["details"]["area"] == "125 τ.μ."
    assert row["details"]["transaction_type"] == "RENT"
    assert row["url"].startswith("https://www.xe.gr/property/d/")


def test_detail_shape():
    payload = _payload("automoto_detail.html")
    listing = parse.normalize_detail(payload)
    assert listing is not None
    assert listing["title"] == "Lexus RX"
    assert listing["price"] == 87700.0
    assert listing["locality"] == "Καματερό"
    assert listing["postal_code"] == "134 51"
    assert listing["description"].startswith("LEXUS RX")
    assert "<p>" not in listing["description"]
    assert listing["images"] and listing["images"][0].startswith("https://")
    assert listing["characteristics"][0] == {"label": "Μάρκα", "value": "Lexus"}
    assert listing["details"]["manufacturer"] == "Lexus"


def test_normalize_drops_duplicates_and_incomplete_rows():
    results = parse.normalize_search(
        {
            "results": [
                {"id": "1", "title": " One ", "price": "1,50 €", "url": "/d/1"},
                {"id": "1", "title": "Duplicate"},
                {"id": "2", "title": ""},
                {"id": "3", "title": "Three", "price": 4},
                "not-a-dict",
            ]
        }
    )
    assert [row["id"] for row in results] == ["1", "3"]
    assert results[0]["price"] == 1.5
    assert results[0]["url"] == "https://www.xe.gr/d/1"
    assert results[0]["details"] == {}


def test_professionals_tiles_shape():
    page = (FIXTURES / "professionals_results.html").read_text(encoding="utf-8")
    results = parse.normalize_professionals(page)
    assert len(results) == 2
    first = results[0]
    assert first["id"] == "e5ef6b23-6b30-40a9-8321-05e8d7d4047a"
    assert first["title"] == "EVRESIS"
    assert first["item_type"] == "professional"
    assert first["price"] is None and first["price_text"] is None
    assert first["url"] == (
        "https://www.xe.gr/professionals/results/"
        "e5ef6b23-6b30-40a9-8321-05e8d7d4047a"
    )
    assert first["address"] == "Αθήνα (Ομόνοια)"
    assert first["details"]["specialties"] == ["Γηροκόμοι"]
    assert first["details"]["bio"].startswith("Η φροντίδα ενός ηλικιωμένου")
    assert parse.professionals_total(page) == 483


def test_professional_detail_shape():
    page = (FIXTURES / "professionals_detail.html").read_text(encoding="utf-8")
    url = "https://www.xe.gr/professionals/results/e5ef6b23-6b30-40a9-8321-05e8d7d4047a"
    listing = parse.normalize_professional_detail(page, url)
    assert listing is not None
    assert listing["id"] == "e5ef6b23-6b30-40a9-8321-05e8d7d4047a"
    assert listing["title"] == "EVRESIS"
    assert listing["item_type"] == "professional"
    assert listing["description"]
    assert listing["details"]["specialties"] == ["Γηροκόμοι"]


def test_property_detail_shape():
    listing = parse.normalize_detail(_payload("property_detail.html"))
    assert listing is not None
    assert listing["title"] == "Διαμέρισμα 125 τ.μ."
    assert listing["price"] == 2590.0
    assert listing["item_type"] == "residence"
    assert listing["address"] == "Ελληνικό (Άνω Ελληνικό)"
    assert listing["details"]["bedrooms"] == 3
    assert listing["details"]["bathrooms"] == 2
    assert listing["details"]["construction_year"] == 2008
    assert listing["details"]["area"] == "125 τ.μ."
    assert listing["details"]["transaction_type"] == "RENT"
    assert listing["url"].startswith("https://www.xe.gr/property/d/")


def test_moto_result_shape():
    results = parse.normalize_search(
        {
            "results": [
                {
                    "id": "m1",
                    "title": "Yamaha Tracer",
                    "item_type": "moto",
                    "price": "5.990 €",
                    "url": "https://www.xe.gr/automoto/d/mhchanes/m1/yamaha-tracer",
                    "mileage_km": "10.000 χλμ",
                    "registration_year": 2020,
                }
            ]
        }
    )
    assert len(results) == 1
    assert results[0]["item_type"] == "moto"
    assert results[0]["price"] == 5990.0
    assert results[0]["details"]["registration_year"] == 2020


def test_first_place_id_from_autocomplete_payload():
    payload = [
        {
            "main_text": "104 31",
            "secondary_text": "Αθήνα, Ελλάδα",
            "place_id": "ChIJxQHS_i-9oRQRkAdtIDC9ABw",
            "name": "104 31, Αθήνα, Ελλάδα",
        }
    ]
    assert parse.first_place_id(payload) == "ChIJxQHS_i-9oRQRkAdtIDC9ABw"
    assert parse.first_place_id([]) is None
    assert parse.first_place_id([{"name": "no id"}]) is None
    assert parse.first_place_id({"place_id": "x"}) is None
    assert parse.first_place_id(None) is None


def test_missing_payloads_are_empty_not_errors():
    assert parse.normalize_search(None) == []
    assert parse.normalize_search({"results": None}) == []
    assert parse.normalize_detail({}) is None
    assert parse.normalize_detail({"result": None}) is None
    assert parse.pagination(None) == (None, None, None)
    assert parse.normalize_professionals("") == []
    assert parse.normalize_professional_detail("", "https://www.xe.gr/x") is None
