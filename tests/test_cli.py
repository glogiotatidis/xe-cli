"""Offline CLI contract tests: exit codes, JSON, rendering."""

from __future__ import annotations

import json
from unittest import mock

import pytest


from xe_cli import cli


def test_help_lists_commands(capsys):
    assert cli.main(["--help"]) == 0
    assert "search" in capsys.readouterr().out


def test_version(capsys):
    assert cli.main(["--version"]) == 0
    assert "xe" in capsys.readouterr().out


def test_missing_command_is_usage_error(capsys):
    assert cli.main([]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["ok"] is False
    assert document["error"]["code"] == "usage"


def test_blank_query_is_usage_error(capsys):
    assert cli.main(["search", "   ", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_query"


def test_zero_limit_is_usage_error(capsys):
    assert cli.main(["search", "widget", "-n", "0", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_limit"


def test_zero_page_is_usage_error(capsys):
    assert cli.main(["search", "widget", "--page", "0", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_page"


def test_query_and_url_conflict_is_usage_error(capsys):
    assert cli.main(["search", "widget", "--url", "https://www.xe.gr/automoto/aytokinhta", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_query"


def test_search_without_query_or_url_is_usage_error(capsys):
    assert cli.main(["search", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_query"


def test_usage_error_is_json_even_on_a_tty(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    assert cli.main(["search", "", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_query"


def test_search_is_json_when_piped(capsys):
    client = mock.Mock()
    client.search.return_value = {
        "query": "widget",
        "section": "automoto",
        "url": "https://www.xe.gr/automoto/aytokinhta?free_text=widget",
        "page": 1,
        "total_results": 1,
        "total_pages": 1,
        "results": [
            {
                "id": "1",
                "title": "Widget",
                "item_type": "auto",
                "price": 2.5,
                "price_text": "2,50 €",
                "url": "https://www.xe.gr/automoto/d/aytokinhta/x/widget",
                "address": "Athina",
                "date": None,
                "is_commercial": False,
                "details": {},
            }
        ],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "widget", "-n", "1"]) == 0
    client.search.assert_called_once_with(
        "widget", section="automoto", url=None, page=None, limit=1,
        city=None, zipcode=None,
    )
    client.close.assert_called_once()
    document = json.loads(capsys.readouterr().out)
    assert document["ok"] is True
    assert document["command"] == "search"
    assert document["count"] == len(document["results"]) == 1


def test_zero_results_hint_suggests_other_section(capsys):
    client = mock.Mock()
    client.search.return_value = {
        "query": "χαλάνδρι διαμέρισμα",
        "section": "automoto",
        "url": "https://www.xe.gr/automoto/aytokinhta?free_text=x",
        "page": 1,
        "total_results": 0,
        "total_pages": 0,
        "results": [],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "χαλάνδρι διαμέρισμα", "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["count"] == 0 and document["ok"] is True
    assert "property" in document["hint"]


def test_show_is_json_when_piped(capsys):
    client = mock.Mock()
    client.show.return_value = {
        "id": "1",
        "title": "Widget",
        "price": 2.5,
        "price_text": "2,50 €",
        "address": "Athina",
        "url": "https://www.xe.gr/automoto/d/aytokinhta/x/widget",
        "description": "A widget.",
        "images": [],
        "details": {},
        "characteristics": [],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["show", "https://www.xe.gr/automoto/d/aytokinhta/x/widget"]) == 0
    client.show.assert_called_once_with("https://www.xe.gr/automoto/d/aytokinhta/x/widget")
    document = json.loads(capsys.readouterr().out)
    assert document["command"] == "show"
    assert document["listing"]["title"] == "Widget"


def test_moto_section_passes_through_and_infers_from_url():
    from xe_cli.api import section_of_url

    assert section_of_url("https://www.xe.gr/automoto/mhchanes?free_text=yamaha") == "moto"
    assert section_of_url("https://www.xe.gr/automoto/aytokinhta") == "automoto"
    assert section_of_url("https://www.xe.gr/property/results") == "property"
    assert section_of_url("https://www.xe.gr/professionals/results") == "professionals"
    client = mock.Mock()
    client.search.return_value = {
        "query": "yamaha", "section": "moto",
        "url": "https://www.xe.gr/automoto/mhchanes?free_text=yamaha",
        "page": 1, "total_results": 0, "total_pages": 0, "results": [],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "yamaha", "--section", "moto", "--json"]) == 0
    client.search.assert_called_once_with(
        "yamaha", section="moto", url=None, page=None, limit=10,
        city=None, zipcode=None,
    )


def test_professionals_zipcode_passes_through(capsys):
    client = mock.Mock()
    client.search.return_value = {
        "query": "EVRESIS", "section": "professionals",
        "url": "https://www.xe.gr/professionals/results?free_text=EVRESIS",
        "page": 1, "total_results": 1, "total_pages": None,
        "geo_place_id": "ChIJxQHS_i-9oRQRkAdtIDC9ABw", "results": [],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main([
            "search", "EVRESIS", "--section", "professionals",
            "--zipcode", "10431", "--json",
        ]) == 0
    client.search.assert_called_once_with(
        "EVRESIS", section="professionals", url=None, page=None, limit=10,
        city=None, zipcode="10431",
    )
    document = json.loads(capsys.readouterr().out)
    assert document["geo_place_id"] == "ChIJxQHS_i-9oRQRkAdtIDC9ABw"


@pytest.mark.parametrize(
    "argv,code",
    [
        (["search", "x", "--section", "professionals", "--zipcode", "12a45", "--json"], "invalid_zipcode"),
        (["search", "x", "--section", "professionals", "--zipcode", "12", "--json"], "invalid_zipcode"),
        (["search", "x", "--section", "professionals", "--city", "Αθήνα", "--zipcode", "10431", "--json"], "invalid_location"),
        (["search", "x", "--section", "automoto", "--zipcode", "10431", "--json"], "invalid_location"),
        (["search", "--url", "https://www.xe.gr/professionals/results", "--city", "Αθήνα", "--json"], "invalid_location"),
    ],
)
def test_location_flag_validation(argv, code, capsys):
    assert cli.main(argv) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == code


def test_listing_url_quotes_greek_path_and_rejects_bare_id():
    from xe_cli.api import SiteError, listing_url

    url = listing_url("https://www.xe.gr/automoto/d/aytokinhta/abc/θέση-εργασίας")
    url.encode("ascii")  # must be percent-encoded for urllib
    assert url.startswith("https://www.xe.gr/")
    try:
        listing_url("330eb8f5-0da8-4653-8541-5f7bd39d300f")
    except SiteError as exc:
        assert exc.code == "invalid_url" and exc.exit_code == 2
    else:
        raise AssertionError("bare UUID must be rejected")


def test_auth_required_exits_three(capsys):
    client = mock.Mock()
    client.search.side_effect = cli.AuthRequired()
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "widget", "--json"]) == 3
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "auth_required"


def test_info_is_offline_and_json(capsys):
    client = mock.Mock()
    client.info.return_value = {
        "base_url": "https://www.xe.gr",
        "config_dir": "/tmp/config",
        "cookie_file": "/tmp/config/cookies.json",
        "has_saved_cookies": False,
        "version": "0.1.0",
        "user_agent": "test",
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["info", "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["command"] == "info"
    assert document["ok"] is True
