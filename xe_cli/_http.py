"""Dependency-free HTTP transport for www.xe.gr.

A Response is returned for every HTTP status, including 4xx/5xx. Only a
transport failure (DNS, TLS, timeout, connection reset) raises TransportError.
"""

from __future__ import annotations

import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable, Optional

BASE_URL = "https://www.xe.gr"

# Keep this a plain browser string. Some edges reject unknown UA suffixes.
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class TransportError(RuntimeError):
    """The request never produced an HTTP response."""


def _curl_cffi_request(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    data: Optional[bytes],
    timeout: float,
    cookies: dict[str, str],
) -> "Response":
    """One browser-impersonated request (xe.gr WAF scores TLS fingerprints).

    Proven necessary 2026-12-12: urllib/curl get HTTP 403 on /property/*
    (after request volume escalates scoring) while curl-cffi impersonating
    Chrome/Firefox returns 200. Lazy import: stdlib stays the default and
    this is only used as a 403 fallback when the extra is installed.
    """
    from curl_cffi import requests as cffi_requests  # type: ignore[import-not-found]

    raw = cffi_requests.request(
        method,
        url,
        headers=headers,
        data=data,
        timeout=timeout,
        cookies=cookies,
        impersonate="chrome",
    )
    return Response(raw.status_code, dict(raw.headers), raw.text, str(raw.url))


class Response:
    __slots__ = ("status", "headers", "text", "url")

    def __init__(
        self, status: int, headers: dict[str, str], text: str, url: str
    ) -> None:
        self.status = status
        self.headers = headers
        self.text = text
        self.url = url

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "")

    @property
    def is_json(self) -> bool:
        return "json" in self.content_type.lower()

    def json(self) -> Any:
        return json.loads(self.text)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Response {self.status} {self.content_type} {self.url}>"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


class Session:
    """One cookie jar, one opener, no site logic."""

    def __init__(
        self,
        timeout: float = 30.0,
        cookies: Optional[Iterable[dict[str, Any]]] = None,
    ) -> None:
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        if cookies:
            self.load(cookies)
        self._opener = self._build_opener(follow_redirects=True)

    def _build_opener(self, *, follow_redirects: bool) -> urllib.request.OpenerDirector:
        handlers: list[Any] = [urllib.request.HTTPCookieProcessor(self.jar)]
        if not follow_redirects:
            handlers.append(_NoRedirect())
        return urllib.request.build_opener(*handlers)

    def request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Any = None,
        form: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        follow_redirects: bool = True,
    ) -> Response:
        response = self._request_once(
            method,
            url,
            params=params,
            json_body=json_body,
            form=form,
            headers=headers,
            follow_redirects=follow_redirects,
        )
        if response.status == 403:
            fallback = self._impersonated(
                method,
                url,
                params=params,
                json_body=json_body,
                form=form,
                headers=headers,
            )
            if fallback is not None and fallback.status != 403:
                return fallback
        return response

    def _impersonated(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict[str, Any]],
        json_body: Any,
        form: Optional[dict[str, Any]],
        headers: Optional[dict[str, str]],
    ) -> Optional[Response]:
        if params:
            query = urllib.parse.urlencode(params, doseq=True)
            url = f"{url}{'&' if '?' in url else '?'}{query}"
        data: Optional[bytes] = None
        hdrs = {"User-Agent": UA, "Accept": "application/json, text/plain, */*"}
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode()
            hdrs["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form, doseq=True).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        hdrs.update(headers or {})
        try:
            return _curl_cffi_request(
                method,
                url,
                headers=hdrs,
                data=data,
                timeout=self.timeout,
                cookies={cookie.name: cookie.value for cookie in self.jar},
            )
        except Exception:  # noqa: BLE001 - extra missing/broken: keep stdlib 403
            return None

    def _request_once(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Any = None,
        form: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        follow_redirects: bool = True,
    ) -> Response:
        if params:
            query = urllib.parse.urlencode(params, doseq=True)
            url = f"{url}{'&' if '?' in url else '?'}{query}"

        data: Optional[bytes] = None
        hdrs = {"User-Agent": UA, "Accept": "application/json, text/plain, */*"}
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode()
            hdrs["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form, doseq=True).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        hdrs.update(headers or {})

        request = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        opener = (
            self._opener
            if follow_redirects
            else self._build_opener(follow_redirects=False)
        )
        try:
            with opener.open(request, timeout=self.timeout) as raw:
                return Response(
                    raw.status,
                    dict(raw.headers),
                    raw.read().decode("utf-8", "replace"),
                    raw.url,
                )
        except urllib.error.HTTPError as exc:
            return Response(
                exc.code,
                dict(exc.headers or {}),
                exc.read().decode("utf-8", "replace"),
                exc.url or url,
            )
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise TransportError(f"cannot reach {url}: {reason}") from exc

    def get(self, url: str, **kwargs: Any) -> Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Response:
        return self.request("POST", url, **kwargs)

    def load(self, cookies: Iterable[dict[str, Any]]) -> None:
        host = urllib.parse.urlsplit(BASE_URL).hostname or ""
        for raw in cookies:
            try:
                cookie = http.cookiejar.Cookie(
                    version=0,
                    name=str(raw["name"]),
                    value=str(raw["value"]),
                    port=None,
                    port_specified=False,
                    domain=str(raw.get("domain") or host),
                    domain_specified=False,
                    domain_initial_dot=False,
                    path=str(raw.get("path") or "/"),
                    path_specified=True,
                    secure=bool(raw.get("secure")),
                    expires=raw.get("expires"),
                    discard=False,
                    comment=None,
                    comment_url=None,
                    rest={},
                    rfc2109=False,
                )
                self.jar.set_cookie(cookie)
            except (KeyError, TypeError, ValueError):
                continue

    def dump(self) -> list[dict[str, Any]]:
        return [
            {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain,
                "path": cookie.path,
                "secure": cookie.secure,
                "expires": cookie.expires,
            }
            for cookie in self.jar
        ]
