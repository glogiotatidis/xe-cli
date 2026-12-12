"""Offline CLI contract tests: exit codes, JSON, rendering."""

from __future__ import annotations

import json
from unittest import mock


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
    assert document["error"]["code"] == "invalid_query"


def test_usage_error_is_json_even_on_a_tty(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    assert cli.main(["search", "", "--json"]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["code"] == "invalid_query"


def test_search_is_json_when_piped(capsys):
    client = mock.Mock()
    client.search.return_value = [
        {
            "id": "1",
            "name": "Widget",
            "price": 2.5,
            "unit": "kg",
            "available": True,
            "url": "https://www.xe.gr/p/1",
        }
    ]
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "widget", "-n", "1"]) == 0
    client.search.assert_called_once_with("widget", limit=1)
    client.close.assert_called_once()
    document = json.loads(capsys.readouterr().out)
    assert document["ok"] is True
    assert document["command"] == "search"
    assert document["count"] == len(document["results"]) == 1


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
