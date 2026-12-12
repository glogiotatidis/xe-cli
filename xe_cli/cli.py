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
    query = (args.query or "").strip() or None
    url = (getattr(args, "url", None) or "").strip() or None
    if query and url:
        raise UsageError(
            "pass either a query or --url, not both", code="invalid_query"
        )
    if not query and not url:
        raise UsageError("search query must not be blank", code="invalid_query")
    if args.limit < 1:
        raise UsageError("--limit must be at least 1", code="invalid_limit")
    if args.page is not None and args.page < 1:
        raise UsageError("--page must be at least 1", code="invalid_page")
    city = (getattr(args, "city", None) or "").strip() or None
    zipcode = (getattr(args, "zipcode", None) or "").strip() or None
    if city and zipcode:
        raise UsageError(
            "pass either --city or --zipcode, not both", code="invalid_location"
        )
    if (city or zipcode) and (url or args.section != "professionals"):
        raise UsageError(
            "--city/--zipcode only apply to --section professionals keyword search",
            code="invalid_location",
        )
    if zipcode and not (zipcode.isdigit() and 3 <= len(zipcode) <= 5):
        raise UsageError(
            "--zipcode must be 3-5 digits", code="invalid_zipcode"
        )

    client = build_client(args)
    try:
        found = client.search(
            query,
            section=args.section,
            url=url,
            page=args.page,
            limit=args.limit,
            city=city,
            zipcode=zipcode,
        )
    finally:
        client.close()

    results = found["results"]
    document = {
        "ok": True,
        "command": "search",
        "query": found["query"],
        "section": found["section"],
        "url": found["url"],
        "page": found["page"],
        "total_results": found["total_results"],
        "total_pages": found["total_pages"],
        "geo_place_id": found.get("geo_place_id"),
        "count": len(results),
        "results": results,
    }
    # Zero keyword hits usually means the wrong vertical (default is cars):
    # say so in-band instead of leaving a bare empty result set.
    other_section = {"automoto": "property", "property": "automoto", "moto": "automoto"}
    if not results and not url and found["section"] in other_section:
        document["hint"] = (
            f"no matches in section {found['section']!r}; "
            f"retry with --section {other_section[found['section']]}"
        )
    return _emit(document, args)


def cmd_show(args: argparse.Namespace) -> int:
    target = (args.target or "").strip()
    if not target:
        raise UsageError("listing URL must not be blank", code="invalid_url")

    client = build_client(args)
    try:
        listing = client.show(target)
    finally:
        client.close()

    return _emit({"ok": True, "command": "show", "listing": listing}, args)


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
        lines = [
            f"{document['count']} results for {document.get('query')!r} "
            f"(section: {document.get('section')}, total: {document.get('total_results')})"
        ]
        if document.get("hint"):
            lines.append(f"hint: {document['hint']}")
        for row in document["results"]:
            lines.append(
                f"{(row.get('price_text') or '-'):>12}  "
                f"{(row.get('title') or '')[:60]:<60}  {row.get('address') or ''}"
            )
            lines.append(f"             {row.get('url') or ''}")
        return "\n".join(lines)

    if command == "show":
        listing = document.get("listing") or {}
        lines = [
            f"{listing.get('title') or ''}",
            f"{listing.get('price_text') or '-'}  {listing.get('address') or ''}",
            f"{listing.get('url') or ''}",
        ]
        if listing.get("description"):
            lines.append("")
            lines.append(str(listing["description"])[:500])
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
        dest="command", required=True, metavar="{search,show,info}"
    )

    search = sub.add_parser(
        "search", parents=[common], help="search xe.gr cars or property listings"
    )
    search.add_argument("query", nargs="?", default=None, help="search words")
    search.add_argument(
        "--section", choices=["automoto", "moto", "property", "professionals"], default="automoto",
        help="listing section (default: automoto)",
    )
    search.add_argument(
        "--url", metavar="URL",
        help="pasted xe.gr results URL (with filters); replaces QUERY",
    )
    search.add_argument(
        "--page", type=int, default=None, metavar="N", help="1-based page"
    )
    search.add_argument(
        "--city", metavar="CITY",
        help="professionals only: city/area name (resolved to a place)",
    )
    search.add_argument(
        "--zipcode", "--zip", dest="zipcode", metavar="ZIP",
        help="professionals only: postal code, 3-5 digits",
    )
    search.add_argument(
        "-n", "--limit", type=int, default=10, help="max results (default: 10)"
    )
    search.set_defaults(func=cmd_search)

    show = sub.add_parser(
        "show", parents=[common], help="show one xe.gr listing detail"
    )
    show.add_argument("target", metavar="URL_OR_PATH", help="listing URL or site path")
    show.set_defaults(func=cmd_show)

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
    except BrokenPipeError:
        return EXIT_INTERRUPTED
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    except Exception as exc:  # noqa: BLE001 - never traceback at an agent
        if getattr(args, "verbose", False):
            traceback.print_exc()
        return _fail(exc, args, code="internal_error", exit_code=EXIT_RUNTIME)


if __name__ == "__main__":
    raise SystemExit(main())
