"""The www.xe.gr API in one place.

If the site changes a payload, this file and parse.py are the only ones to touch.
"""

from __future__ import annotations

import os
import time
from typing import Any, Optional

from . import __version__, _http, parse, store

BASE_URL = os.environ.get("XE_BASE_URL", "https://www.xe.gr").rstrip("/")

# TODO(site): copy the path and payload from the HAR capture.
SEARCH_PATH = "/api/search"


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

    def search(self, term: str, *, limit: Optional[int] = None) -> list[dict[str, Any]]:
        response = self._request("GET", SEARCH_PATH, params={"q": term})
        if response.status in (401, 403):
            raise AuthRequired()
        if response.status >= 400:
            raise SiteError(
                f"search returned HTTP {response.status}",
                code="upstream_status",
                exit_code=4,
                status=response.status,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SiteError(
                "search returned a non-JSON response", code="parse_error"
            ) from exc
        results = parse.normalize_search(payload)
        return results[:limit] if limit is not None else results
