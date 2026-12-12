"""Pure normalization of www.xe.gr payloads.

Functions here take decoded JSON or text and return plain Python values. They do
not perform I/O, read the clock, or raise on a missing field.
"""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urljoin

BASE_URL = "https://www.xe.gr"


def clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def money(value: Any) -> Optional[float]:
    """Parse a number or a locale money string ('1.234,56 €') into a float."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = (clean(value) or "").replace("€", "").replace("\xa0", "")
    text = re.sub(r"[^\d,.\-]", "", text)
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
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


def normalize_search(payload: Any) -> list[dict[str, Any]]:
    """Normalize a search payload into the public result shape.

    TODO(site): replace the envelope and field names with the captured ones.
    """
    if isinstance(payload, dict):
        rows = (
            payload.get("results")
            or payload.get("items")
            or payload.get("data")
            or []
        )
        if isinstance(rows, dict):
            rows = rows.get("results") or rows.get("items") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        identifier = row.get("id") or row.get("sku") or row.get("product_id")
        name = clean(row.get("name") or row.get("title"))
        if identifier is None or not name:
            continue
        key = str(identifier)
        if key in seen:
            continue
        seen.add(key)
        results.append(
            {
                "id": key,
                "name": name,
                "price": money(row.get("price")),
                "unit": clean(row.get("unit")),
                "available": row.get("available"),
                "url": absolute(row.get("url")),
            }
        )
    return results
