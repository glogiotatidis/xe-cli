"""403 impersonation fallback: stdlib first, curl-cffi only on 403."""

from __future__ import annotations

import pytest

from xe_cli import _http


def _session(monkeypatch, first_status: int, fallback):
    session = _http.Session(timeout=1)
    monkeypatch.setattr(
        session,
        "_request_once",
        lambda *a, **k: _http.Response(first_status, {}, "first", "https://www.xe.gr/x"),
    )
    calls = []

    def fake_curl_cffi(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if isinstance(fallback, Exception):
            raise fallback
        return _http.Response(fallback, {}, "fallback", "https://www.xe.gr/x")

    monkeypatch.setattr(_http, "_curl_cffi_request", fake_curl_cffi)
    return session, calls


def test_403_retries_impersonated(monkeypatch):
    session, calls = _session(monkeypatch, 403, 200)
    response = session.request("GET", "https://www.xe.gr/property/results")
    assert response.status == 200 and response.text == "fallback"
    assert calls and calls[0][0] == "GET"


def test_non_403_never_impersonates(monkeypatch):
    session, calls = _session(monkeypatch, 200, 200)
    response = session.request("GET", "https://www.xe.gr/automoto/aytokinhta")
    assert response.status == 200 and response.text == "first"
    assert calls == []


def test_fallback_failure_keeps_original_403(monkeypatch):
    session, _calls = _session(monkeypatch, 403, ImportError("no curl_cffi"))
    response = session.request("GET", "https://www.xe.gr/property/results")
    assert response.status == 403 and response.text == "first"


def test_fallback_still_403_keeps_original(monkeypatch):
    session, _calls = _session(monkeypatch, 403, 403)
    response = session.request("GET", "https://www.xe.gr/property/results")
    assert response.status == 403 and response.text == "first"
