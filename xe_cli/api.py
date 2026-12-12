"""The www.xe.gr API in one place.

If the site changes a payload, this file and parse.py are the only ones to touch.
"""

from __future__ import annotations

import os
import time
from typing import Any, Optional

from . import __version__, _http, parse, store

BASE_URL = os.environ.get("XE_BASE_URL", "https://www.xe.gr").rstrip("/")

# Keyword search is the `free_text` param on each vertical's results page;
# both server-render the embedded data-json-data payload (replay-verified).
SECTION_PATHS = {
    "automoto": "/automoto/aytokinhta",
    "moto": "/automoto/mhchanes",
    "property": "/property/results",
    # Professionals has no embedded JSON; tiles are server-rendered HTML.
    "professionals": "/professionals/results",
}
ALLOWED_HOSTS = {"www.xe.gr", "xe.gr"}


def section_of_url(url: str) -> Optional[str]:
    from urllib.parse import urlsplit

    path = urlsplit(url).path
    if path.startswith("/automoto/mhchanes"):
        return "moto"
    if path.startswith("/automoto/"):
        return "automoto"
    if path.startswith("/property/"):
        return "property"
    if path.startswith("/professionals/"):
        return "professionals"
    return None


def listing_url(target: str, base_url: str = BASE_URL) -> str:
    """Resolve a pasted listing URL/path to an absolute xe.gr URL (no query).

    Raises SiteError(invalid_url, exit 2) before any network call when the
    target cannot be a listing page (bare UUIDs 404 on the site).
    """
    from urllib.parse import urlsplit

    text = (target or "").strip()
    if not text:
        raise SiteError("listing URL must not be blank", code="invalid_url", exit_code=2)
    if text.startswith(("http://", "https://")):
        parts = urlsplit(text)
        if (parts.hostname or "").lower() not in ALLOWED_HOSTS:
            raise SiteError(
                f"listing URL must be on xe.gr, got host {parts.hostname!r}",
                code="invalid_url",
                exit_code=2,
            )
        path = parts.path
    elif text.startswith("/"):
        path = text.split("?", 1)[0].split("#", 1)[0]
    else:
        raise SiteError(
            "pass the full listing URL or site path from search output "
            "(a bare listing id does not resolve on xe.gr)",
            code="invalid_url",
            exit_code=2,
        )
    import re as _re

    is_professional = bool(
        _re.fullmatch(r"/professionals/results/[0-9a-f-]{36}/?", path)
    )
    if "/d/" not in path and not is_professional:
        raise SiteError(
            "URL does not look like a listing detail page (missing /d/)",
            code="invalid_url",
            exit_code=2,
        )
    from urllib.parse import quote

    return base_url.rstrip("/") + quote(path, safe="/%:@-._~!$&'()*+,;=")


class SiteError(RuntimeError):
    """A coded failure with a process exit status."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "api_error",
        exit_code: int = 1,
        details: Any = None,
        status: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code
        self.details = details
        self.status = status

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": str(self)}
        if self.details is not None:
            payload["details"] = self.details
        if self.status is not None:
            payload["status"] = self.status
        return payload


class AuthRequired(SiteError):
    def __init__(self, message: str = "login required") -> None:
        super().__init__(message, code="auth_required", exit_code=3)


class Client:
    def __init__(
        self,
        *,
        timeout: float = 30.0,
        retries: int = 2,
        verbose: bool = False,
    ) -> None:
        self.timeout = timeout
        self.retries = retries
        self.verbose = verbose
        self.session = _http.Session(timeout=timeout, cookies=store.load_cookies())

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        pass  # urllib keeps no connection pool; here for symmetry

    def _log(self, message: str) -> None:
        if self.verbose:
            import sys

            print(message, file=sys.stderr)

    def info(self) -> dict[str, Any]:
        return {
            "base_url": BASE_URL,
            "config_dir": str(store.config_dir()),
            "cookie_file": str(store.cookie_path()),
            "has_saved_cookies": bool(self.session.dump()),
            "version": __version__,
            "user_agent": _http.UA,
        }

    def _request(self, method: str, path: str, **kwargs: Any) -> _http.Response:
        url = path if path.startswith(("http://", "https://")) else BASE_URL + path
        last_error: Optional[BaseException] = None
        for attempt in range(self.retries + 1):
            self._log(f"{method} {url}")
            try:
                response = self.session.request(method, url, **kwargs)
            except _http.TransportError as exc:
                last_error = exc
            else:
                self._log(f"  -> {response.status}")
                if response.status < 500:
                    return response
                last_error = SiteError(
                    f"{path} returned HTTP {response.status}",
                    code="upstream_status",
                    exit_code=4,
                    status=response.status,
                )
            if attempt < self.retries:
                time.sleep(0.6 * (attempt + 1))
        raise SiteError(
            str(last_error) or f"cannot reach {BASE_URL}",
            code="network_error",
            exit_code=4,
        )

    def _embedded(self, response: _http.Response, *, what: str) -> dict[str, Any]:
        if response.status >= 400:
            raise SiteError(
                f"{what} returned HTTP {response.status}",
                code="upstream_status",
                exit_code=4,
                status=response.status,
            )
        payload = parse.extract_embedded(response.text)
        if payload is None:
            raise SiteError(
                f"{what} page had no embedded results data "
                "(jobs/marketplace pages load via JavaScript and are unsupported)",
                code="parse_error",
            )
        return payload

    def _resolve_place_id(self, location_text: str) -> str:
        """Resolve a city/zipcode to a Google place_id via xe.gr autocomplete.

        Mirrors the professionals UI (browser-verified): the location box
        resolves through /services/places/autocomplete?query=… and submits
        geo_place_id + distance=5000.
        """
        response = self._request(
            "GET", "/services/places/autocomplete", params={"query": location_text}
        )
        if response.status >= 400:
            raise SiteError(
                f"place lookup returned HTTP {response.status}",
                code="upstream_status",
                exit_code=4,
                status=response.status,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SiteError(
                "place lookup returned a non-JSON response", code="parse_error"
            ) from exc
        place_id = parse.first_place_id(payload)
        if place_id is None:
            raise SiteError(
                f"no place matches {location_text!r}", code="place_not_found"
            )
        return place_id

    def search(
        self,
        term: Optional[str] = None,
        *,
        section: str = "automoto",
        url: Optional[str] = None,
        page: Optional[int] = None,
        limit: Optional[int] = None,
        city: Optional[str] = None,
        zipcode: Optional[str] = None,
    ) -> dict[str, Any]:
        """Keyword search, or a pasted results URL with its filters intact."""
        from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

        geo_place_id: Optional[str] = None
        if (city or zipcode) and (url or section != "professionals"):
            raise SiteError(
                "--city/--zipcode only apply to --section professionals keyword search",
                code="invalid_location",
                exit_code=2,
            )
        if city and zipcode:
            raise SiteError(
                "pass either --city or --zipcode, not both",
                code="invalid_location",
                exit_code=2,
            )

        if url:
            parts = urlsplit(url.strip())
            if (parts.hostname or "").lower() not in ALLOWED_HOSTS or parts.scheme not in ("http", "https"):
                raise SiteError(
                    "search --url must be an https://www.xe.gr results URL",
                    code="invalid_url",
                    exit_code=2,
                )
            params = dict(parse_qsl(parts.query, keep_blank_values=True))
            if page is not None:
                if page > 1:
                    params["page"] = str(page)
                else:
                    params.pop("page", None)
            from urllib.parse import quote

            target = urlunsplit(
                (
                    parts.scheme,
                    parts.netloc,
                    quote(parts.path, safe="/%:@-._~!$&'()*+,;="),
                    urlencode(params),
                    "",
                )
            )
            query = params.get("free_text")
            found_section = section_of_url(url)
            request_params = None
        else:
            if section not in SECTION_PATHS:
                raise SiteError(
                    f"unknown section {section!r}; choices: {', '.join(SECTION_PATHS)}",
                    code="invalid_section",
                    exit_code=2,
                )
            params = {"free_text": term or ""}
            if city or zipcode:
                geo_place_id = self._resolve_place_id(zipcode or city or "")
                params["geo_place_id"] = geo_place_id
                params["distance"] = "5000"
            if page is not None and page > 1:
                params["page"] = str(page)
            target = SECTION_PATHS[section]
            query = term
            found_section = section
            request_params = params

        response = self._request("GET", target, params=request_params)
        if response.status >= 400:
            raise SiteError(
                f"search returned HTTP {response.status}",
                code="upstream_status",
                exit_code=4,
                status=response.status,
            )
        payload = parse.extract_embedded(response.text)
        if payload is None and found_section == "professionals":
            results = parse.normalize_professionals(response.text)
            if limit is not None:
                results = results[:limit]
            return {
                "query": query,
                "section": found_section,
                "url": response.url,
                "page": page or 1,
                "total_results": parse.professionals_total(response.text),
                "total_pages": None,
                "geo_place_id": geo_place_id,
                "results": results,
            }
        if payload is None:
            raise SiteError(
                "search page had no embedded results data "
                "(jobs/marketplace pages load via JavaScript and are unsupported)",
                code="parse_error",
            )
        results = parse.normalize_search(payload)
        if limit is not None:
            results = results[:limit]
        total_results, total_pages, current_page = parse.pagination(payload)
        return {
            "query": query,
            "section": found_section,
            "url": response.url,
            "page": current_page if current_page is not None else (page or 1),
            "total_results": total_results,
            "total_pages": total_pages,
            "geo_place_id": geo_place_id,
            "results": results,
        }

    def show(self, target: str) -> dict[str, Any]:
        url = listing_url(target, BASE_URL)
        response = self._request("GET", url)
        if response.status == 404:
            raise SiteError(
                "listing not found (it may have expired)",
                code="not_found",
                status=404,
            )
        if section_of_url(url) == "professionals":
            listing = parse.normalize_professional_detail(response.text, url)
            if listing is None:
                raise SiteError(
                    "listing page had no embedded listing data", code="parse_error"
                )
            return listing
        payload = self._embedded(response, what="listing")
        listing = parse.normalize_detail(payload)
        if listing is None:
            raise SiteError(
                "listing page had no embedded listing data", code="parse_error"
            )
        listing["url"] = absolute_listing_url(listing.get("url"), url)
        return listing


def absolute_listing_url(value: Optional[str], fallback: str) -> str:
    return value if isinstance(value, str) and value.startswith("http") else fallback
