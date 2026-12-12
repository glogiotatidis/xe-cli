"""Command line interface: `xe search`, `xe info`.

No prompts. Everything an assistant needs is a flag or an environment variable.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from typing import Any, Optional, Sequence

from . import __version__
from .api import AuthRequired, Client, SiteError

EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_INTERRUPTED = 130


class UsageError(Exception):
    def __init__(self, message: str, code: str = "usage") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _Parser(argparse.ArgumentParser):
    """argparse that reports usage errors through the normal error channel."""

    def error(self, message: str) -> None:
        raise UsageError(message)


def json_mode(args: Optional[argparse.Namespace], force: bool = False) -> bool:
    return force or bool(getattr(args, "json", False)) or not sys.stdout.isatty()


def _emit(document: dict[str, Any], args: argparse.Namespace) -> int:
    if json_mode(args):
        json.dump(document, sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        print(_render(document))
    return EXIT_OK


def _fail(
    exc: BaseException,
    args: Optional[argparse.Namespace],
    *,
    code: str,
    exit_code: int,
    details: Any = None,
    force_json: bool = False,
) -> int:
    if json_mode(args, force_json):
        error: dict[str, Any] = {"code": code, "message": str(exc)}
        if details is not None:
            error["details"] = details
        json.dump(
            {"ok": False, "error": error},
            sys.stdout,
            ensure_ascii=False,
            indent=2,
        )
        print()
    else:
        print(f"error [{code}]: {exc}", file=sys.stderr)
    return exit_code


def build_client(args: argparse.Namespace) -> Client:
    return Client(
        timeout=getattr(args, "timeout", 30.0),
        verbose=getattr(args, "verbose", False),
    )


def cmd_search(args: argparse.Namespace) -> int:
    query = args.query.strip()
    if not query:
        raise UsageError("search query must not be blank", code="invalid_query")
    if args.limit < 1:
        raise UsageError("--limit must be at least 1", code="invalid_query")

    client = build_client(args)
    try:
        results = client.search(query, limit=args.limit)
    finally:
        client.close()

    return _emit(
        {
            "ok": True,
            "command": "search",
            "query": query,
            "count": len(results),
            "results": results,
        },
        args,
    )


def cmd_info(args: argparse.Namespace) -> int:
    client = build_client(args)
    try:
        document = client.info()
    finally:
        client.close()
    document.update({"ok": True, "command": "info"})
    return _emit(document, args)


def _render(document: dict[str, Any]) -> str:
    command = document.get("command")
    if command == "search":
        lines = [f"{document['count']} results for {document['query']!r}"]
        for row in document["results"]:
            price = "-" if row.get("price") is None else f"{row['price']:.2f}"
            lines.append(
                f"{str(row.get('id', '')):>10}  "
                f"{(row.get('name') or '')[:60]:<60}  {price:>8}"
            )
        return "\n".join(lines)

    if command == "info":
        return "\n".join(
            [
                f"base_url: {document.get('base_url')}",
                f"config_dir: {document.get('config_dir')}",
                f"cookies: {'saved' if document.get('has_saved_cookies') else 'none'}",
                f"version: {document.get('version')}",
            ]
        )

    return json.dumps(document, ensure_ascii=False, indent=2)


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="xe", description="xe.gr (Xrysi Eukairia) classifieds search in the terminal: cars and property, read-only")
    parser.add_argument(
        "--version", action="version", version=f"xe {__version__}"
    )

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--json", action="store_true", help="one JSON document on stdout"
    )
    common.add_argument(
        "--timeout", type=float, default=30.0, metavar="SECONDS",
        help="per-request timeout (default: 30)",
    )
    common.add_argument(
        "-v", "--verbose", action="store_true", help="log requests on stderr"
    )

    sub = parser.add_subparsers(
        dest="command", required=True, metavar="{search,info}"
    )

    search = sub.add_parser(
        "search", parents=[common], help="search www.xe.gr"
    )
    search.add_argument("query")
    search.add_argument(
        "-n", "--limit", type=int, default=10, help="max results (default: 10)"
    )
    search.set_defaults(func=cmd_search)

    info = sub.add_parser(
        "info", parents=[common], help="show configuration and session state"
    )
    info.set_defaults(func=cmd_info)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    force_json = "--json" in arguments
    parser = _build_parser()

    try:
        args = parser.parse_args(arguments)
    except SystemExit as exc:  # --help / --version
        return int(exc.code or 0)
    except UsageError as exc:
        return _fail(
            exc, None, code=exc.code, exit_code=EXIT_USAGE, force_json=force_json
        )

    try:
        return args.func(args)
    except UsageError as exc:
        return _fail(exc, args, code=exc.code, exit_code=EXIT_USAGE)
    except AuthRequired as exc:
        return _fail(exc, args, code=exc.code, exit_code=EXIT_AUTH)
    except SiteError as exc:
        return _fail(
            exc, args, code=exc.code, exit_code=exc.exit_code, details=exc.details
        )
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    except Exception as exc:  # noqa: BLE001 - never traceback at an agent
        if getattr(args, "verbose", False):
            traceback.print_exc()
        return _fail(exc, args, code="internal_error", exit_code=EXIT_RUNTIME)


if __name__ == "__main__":
    raise SystemExit(main())
