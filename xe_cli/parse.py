"""Pure normalization of www.xe.gr payloads.

The automoto/property pages embed their data as HTML-escaped JSON in a
``data-json-data="..."`` attribute. Functions here take that decoded JSON (or the
raw HTML) and return plain Python values. No I/O, no clock, never raise on a
missing field. Seller e-mail / account ids in the raw payload are dropped.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Optional
from urllib.parse import urljoin

BASE_URL = "https://www.xe.gr"

_EMBEDDED_RE = re.compile(r'data-json-data="([^"]+)"')
_TAG_RE = re.compile(r"<[^>]+>")

# Site key -> public key, scalar details worth keeping per result/detail.
_DETAIL_FIELDS = {
    # automoto
    "mileage_km": "mileage_km",
    "registration_year": "registration_year",
    "horsepower": "horsepower",
    "engine_displacement_in_cc": "engine_displacement_in_cc",
    "electric_horsepower": "electric_horsepower",
    "electric_kw": "electric_kw",
    "transaction_name": "transaction_name",
    "manufacturer": "manufacturer",
    "model": "model",
    "door_number": "door_number",
    # property
    "bedrooms": "bedrooms",
    "bathrooms": "bathrooms",
    "construction_year": "construction_year",
    "size_with_square_meter": "area",
    "transaction_type": "transaction_type",
    "type": "property_type",
    "price_per_unit_area": "price_per_area",
}


def clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def money(value: Any) -> Optional[float]:
    """Parse a number or a Greek locale money string ('1.234,56 €') into a float."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = (clean(value) or "").replace("\u20ac", "").replace("\xa0", "")
    text = re.sub(r"[^\d,.\-]", "", text)
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
        # Greek thousands separator with no decimal part: "87.700" -> 87700.
        text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return None


def absolute(url: Any) -> Optional[str]:
    text = clean(url)
    if not text:
        return None
    if text.startswith(("http://", "https://")):
        return text
    return urljoin(BASE_URL + "/", text)


def text_from_html(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = html.unescape(_TAG_RE.sub(" ", value))
    return clean(text)


def extract_embedded(page: str) -> Optional[dict[str, Any]]:
    """Return the decoded data-json-data payload, or None if absent/broken."""
    match = _EMBEDDED_RE.search(page or "")
    if not match:
        return None
    try:
        payload = json.loads(html.unescape(match.group(1)))
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _details(row: dict[str, Any]) -> dict[str, Any]:
    details: dict[str, Any] = {}
    for site_key, public_key in _DETAIL_FIELDS.items():
        value = row.get(site_key)
        if value is None or value == "" or value == []:
            continue
        if isinstance(value, str):
            value = clean(value)
            if value is None:
                continue
        details[public_key] = value
    return details


def _base(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    identifier = row.get("id") or row.get("www_id")
    title = clean(row.get("title") or row.get("title_abbreviation"))
    if identifier is None or not title:
        return None
    price_text = clean(row.get("price")) if isinstance(row.get("price"), str) else None
    return {
        "id": str(identifier),
        "title": title,
        "item_type": clean(row.get("item_type")),
        "price": money(row.get("price")),
        "price_text": price_text,
        "url": absolute(row.get("url")),
        "address": clean(row.get("address")),
        "date": clean(row.get("date")),
        "is_commercial": bool(row["is_commercial"]) if "is_commercial" in row else None,
        "details": _details(row),
    }


def first_place_id(payload: Any) -> Optional[str]:
    """First place_id from a /services/places/autocomplete?query=… payload.

    Shape (replay-verified): [{"main_text": "104 31", "secondary_text":
    "Αθήνα, Ελλάδα", "place_id": "ChIJ…", "name": "104 31, Αθήνα, Ελλάδα"}].
    """
    if not isinstance(payload, list):
        return None
    for item in payload:
        if isinstance(item, dict):
            place_id = clean(item.get("place_id"))
            if place_id:
                return place_id
    return None


def normalize_search(payload: Any) -> list[dict[str, Any]]:
    """Normalize an embedded results payload into the public result shape."""
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        item = _base(row)
        if item is None or item["id"] in seen:
            continue
        seen.add(item["id"])
        results.append(item)
    return results


def pagination(payload: Any) -> tuple[Optional[int], Optional[int], Optional[int]]:
    """(total_results, total_pages, current_page) from selected_values."""
    if not isinstance(payload, dict):
        return None, None, None
    page = (payload.get("selected_values") or {}).get("pagination") or {}

    def _int(key: str) -> Optional[int]:
        value = page.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    return _int("total_results"), _int("total_pages"), _int("current_page")


def _image_url(item: Any) -> Optional[str]:
    if isinstance(item, str):
        return absolute(item)
    if not isinstance(item, dict):
        return None
    for key in ("fullscreen", "big", "large", "medium", "small", "url", "src"):
        value = item.get(key)
        if isinstance(value, str):
            return absolute(value)
        if isinstance(value, dict):
            for sub in ("jpeg", "webp", "url", "src"):
                if isinstance(value.get(sub), str):
                    return absolute(value[sub])
    return None


def _characteristics(row: dict[str, Any]) -> list[dict[str, str]]:
    items = row.get("characteristics_list")
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        label = clean(item.get("text") or item.get("label") or item.get("name"))
        value = clean(item.get("value"))
        if label and value:
            out.append({"label": label, "value": value})
    return out


_TILE_ANCHOR_RE = re.compile(r"<a\b[^>]*professional-tile\b[^>]*>", re.S)
_TILE_ID_RE = re.compile(r'data-testid="professional-tile-([0-9a-f-]{36})"')
_HREF_RE = re.compile(r'href="([^"]+)"')
_FIELD_RE = {
    key: re.compile(rf'data-testid="{re.escape(testid)}"[^>]*>\s*([^<]+)', re.S)
    for key, testid in [
        ("name", "professional-tile-name"),
        ("bio", "professional-tile-bio"),
        ("location", "professional-tile-location"),
        ("last_published", "professional-details-last-published"),
    ]
}
_CHIP_RE = re.compile(r'data-testid="professional-tile-chip-[^"]*"[^>]*>\s*([^<]+)')
_TOTAL_RE = re.compile(r'data-testid="subtitle"[^>]*>([\d.]+)\s+διαθέσιμ')
_UUID_RE = re.compile(r"([0-9a-f-]{36})")


def _field(chunk: str, key: str) -> Optional[str]:
    match = _FIELD_RE[key].search(chunk)
    return clean(match.group(1)) if match else None


def _specialties(chunk: str) -> list[str]:
    seen: list[str] = []
    for raw in _CHIP_RE.findall(chunk):
        value = clean(raw)
        if value and value not in seen:
            seen.append(value)
    return seen


def professionals_total(page: str) -> Optional[int]:
    match = _TOTAL_RE.search(page or "")
    if not match:
        return None
    try:
        return int(match.group(1).replace(".", ""))
    except ValueError:
        return None


def normalize_professionals(page: str) -> list[dict[str, Any]]:
    """Parse server-rendered professional tiles (no embedded JSON on this vertical)."""
    starts = [m.start() for m in _TILE_ANCHOR_RE.finditer(page or "")]
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(page)
        chunk = page[start:end]
        id_match = _TILE_ID_RE.search(chunk)
        href_match = _HREF_RE.search(chunk)
        name = _field(chunk, "name")
        if not id_match or not name or id_match.group(1) in seen:
            continue
        seen.add(id_match.group(1))
        details: dict[str, Any] = {}
        specialties = _specialties(chunk)
        if specialties:
            details["specialties"] = specialties
        bio = _field(chunk, "bio")
        if bio:
            details["bio"] = bio
        results.append(
            {
                "id": id_match.group(1),
                "title": name,
                "item_type": "professional",
                "price": None,
                "price_text": None,
                "url": absolute(href_match.group(1)) if href_match else None,
                "address": _field(chunk, "location"),
                "date": None,
                "is_commercial": None,
                "details": details,
            }
        )
    return results


def normalize_professional_detail(page: str, url: str) -> Optional[dict[str, Any]]:
    """Parse a /professionals/results/<uuid> detail page (SSR, trim contacts)."""
    id_match = _UUID_RE.search(url.rsplit("/", 1)[-1])
    heading = re.search(r"<h1[^>]*>\s*([^<]+)", page or "", re.S)
    name = clean(heading.group(1)) if heading else _field(page or "", "name")
    if not id_match or not name:
        return None
    bio_match = re.search(
        r'class="professional-details-bio"[^>]*>(.*?)</div>', page or "", re.S
    )
    details: dict[str, Any] = {}
    specialties = _specialties(page or "")
    if specialties:
        details["specialties"] = specialties
    location = _field(page or "", "location")
    return {
        "id": id_match.group(1),
        "title": name,
        "item_type": "professional",
        "price": None,
        "price_text": None,
        "url": absolute(url),
        "address": location,
        "date": None,
        "is_commercial": None,
        "details": details,
        "company_title": None,
        "locality": location,
        "region": None,
        "postal_code": None,
        "created": _field(page or "", "last_published"),
        "description": text_from_html(bio_match.group(1)) if bio_match else None,
        "images": [],
        "characteristics": [],
    }


def normalize_detail(payload: Any) -> Optional[dict[str, Any]]:
    """Normalize an embedded detail payload (its ``result`` object)."""
    row = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(row, dict):
        return None
    item = _base(row)
    if item is None:
        return None
    item["company_title"] = clean(row.get("company_title"))
    item["locality"] = clean(row.get("locality"))
    item["region"] = clean(row.get("region"))
    item["postal_code"] = clean(row.get("postal_code"))
    item["created"] = clean(row.get("creation_date"))
    item["description"] = text_from_html(row.get("publication_text"))
    gallery = row.get("image_gallery")
    item["images"] = [
        url
        for url in (_image_url(entry) for entry in gallery if isinstance(gallery, list))
        if url
    ] if isinstance(gallery, list) else []
    item["characteristics"] = _characteristics(row)
    return item
