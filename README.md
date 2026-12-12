# xe-cli

`xe.gr` (Χρυσή Ευκαιρία) classifieds search from the terminal. Car (`automoto`) and
property listings, read-only, guest access, no login. Agent-first: one JSON document
per command, stable exit codes, no prompts.

## Install

```bash
pipx install ".[impersonate]"   # recommended: see WAF note below
# or from a checkout
python -m venv .venv && . .venv/bin/pip install -e ".[dev,impersonate]"
xe --version
```

The `impersonate` extra (curl-cffi) is only a fallback: stdlib transport is
tried first, and a 403 is retried once with browser TLS impersonation.
Without it, property search can start returning HTTP 403 after request
volume escalates xe.gr's WAF fingerprint scoring (cars still work).

## Quickstart

```bash
xe search "toyota corolla" --section automoto -n 5
xe search "αθήνα" --section property -n 5 --json
xe search "EVRESIS" --section professionals --zipcode 10431 -n 5 --json
xe show "https://www.xe.gr/automoto/d/aytokinhta/<uuid>/audi-a3-khfisia"
xe info --json
```

`--json` may go on the command or a subcommand. When stdout is not a TTY, JSON is
the default output.

## Commands

| Command | What it does |
|---|---|
| `xe search QUERY [--section automoto\|moto\|property\|professionals] [--page N] [-n N] [--city CITY\|--zipcode ZIP]` | keyword search (`free_text`); `--city`/`--zipcode` professionals only |
| `xe search --url URL [--page N] [-n N]` | search a pasted xe.gr results URL (filters included) |
| `xe show URL_OR_PATH` | one listing detail |
| `xe info` | base URL, config dir, version; no network |

- Default section: `automoto`. `--page` is 1-based. `-n` caps returned items
  (one HTTP request regardless).
- `search --url` accepts automoto/moto/property results URLs, e.g. a filtered browser
  URL. It must be on `www.xe.gr`. An explicit `--page` overrides the URL's page.
- `show` accepts a full `https://www.xe.gr/...` URL (tracking query params are
  ignored) or a site-relative path. A bare listing UUID is **not** enough — the
  site 404s without the category/slug path — paste the `url` from `search`.

## JSON

`search`:

```json
{
  "ok": true,
  "command": "search",
  "query": "toyota corolla",
  "section": "automoto",
  "url": "https://www.xe.gr/automoto/aytokinhta?free_text=toyota+corolla",
  "page": 1,
  "total_results": 132,
  "total_pages": 4,
  "geo_place_id": null,
  "count": 1,
  "results": [
    {
      "id": "2f9ead22-f1a7-4e3c-af61-26856b45129d",
      "title": "Audi A3",
      "item_type": "auto",
      "price": 24000.0,
      "price_text": "24.000 €",
      "url": "https://www.xe.gr/automoto/d/aytokinhta/2f9ead22-.../audi-a3-khfisia",
      "address": "Κηφισιά (Νέα Κηφισιά), Αθήνα - Βόρεια Προάστια",
      "date": "πριν από 3 ημέρες",
      "is_commercial": false,
      "details": {"mileage_km": "65.000 χλμ", "registration_year": 2021, "horsepower": "116 hp"}
    }
  ]
}
```

With `--url`, `query` is `null` and `section` is inferred from the path
(`automoto`/`moto`/`property`/`professionals`), else `null`.

`show`:

```json
{
  "ok": true,
  "command": "show",
  "listing": {
    "id": "330eb8f5-0da8-4653-8541-5f7bd39d300f",
    "title": "Lexus RX",
    "item_type": "auto",
    "price": 87700.0,
    "price_text": "87.700 €",
    "url": "https://www.xe.gr/automoto/d/aytokinhta/330eb8f5-.../lexus-rx-kamatero",
    "address": "Καματερό, Αθήνα - Δυτικά Προάστια",
    "locality": "Καματερό",
    "region": null,
    "postal_code": null,
    "date": "πριν από 12 ώρες",
    "is_commercial": false,
    "company_title": null,
    "description": "LEXUS RX – Ένα υπέρ μοντέρνο SUV…",
    "images": ["https://…"],
    "details": {"mileage_km": "19.800 χλμ", "registration_year": 2023, "manufacturer": "Lexus"},
    "characteristics": []
  }
}
```

Professionals results (no price; `total_pages` is `null` — the page exposes
only a total count):

```json
{
  "ok": true,
  "command": "search",
  "query": "EVRESIS",
  "section": "professionals",
  "url": "https://www.xe.gr/professionals/results?free_text=EVRESIS",
  "page": 1,
  "total_results": 1,
  "total_pages": null,
  "geo_place_id": null,
  "count": 1,
  "results": [
    {
      "id": "e5ef6b23-6b30-40a9-8321-05e8d7d4047a",
      "title": "EVRESIS",
      "item_type": "professional",
      "price": null,
      "price_text": null,
      "url": "https://www.xe.gr/professionals/results/e5ef6b23-…",
      "address": "Αθήνα (Ομόνοια)",
      "date": null,
      "is_commercial": null,
      "details": {"specialties": ["Γηροκόμοι"], "bio": "Η φροντίδα ενός ηλικιωμένου…"}
    }
  ]
}
```

`info`: `{ok, command, base_url, config_dir, cookie_file, has_saved_cookies,
version, user_agent}` — no network call.

Errors (stdout in JSON mode, stderr otherwise):

```json
{"ok": false, "error": {"code": "invalid_query", "message": "search query must not be blank"}}
```

Rules: `count` equals `len(results)`; missing values are `null`; prices are
numbers (euro) parsed from the site's Greek format (`24.000 €` → `24000.0`);
the site's Greek text is preserved as UTF-8. Zero results is success
(`count: 0`, exit 0) and, for keyword searches, carries a `hint` suggesting
the other `--section` (the default section is `automoto`/cars, so a property
query without `--section property` legitimately returns 0). Seller
e-mail/account ids in the page data are trimmed, never returned.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success (including zero results) |
| 1 | runtime/parse/business (`parse_error`, `not_found`) |
| 2 | usage/validation |
| 3 | login required (reserved; guest-only CLI) |
| 4 | network or upstream HTTP |
| 130 | interrupted |

Error codes: `invalid_query`, `invalid_section`, `invalid_url`,
`invalid_page`, `invalid_limit`, `invalid_location`, `invalid_zipcode`,
`place_not_found`, `network_error`, `upstream_status`,
`parse_error`, `not_found`, `internal_error`.

## Auth, state, and what mutates

- Read-only and guest-only. Search and detail pages work with a plain browser
  User-Agent, no cookies, no JavaScript (verified by replay).
- Nothing mutates site state. No login, favourites, contact-seller, or ad
  posting. No cookie jar is written by any command; `info` only reports the
  (unused) config paths.
- State lives in `~/.config/xe-cli/` (override `XE_CONFIG_DIR`), mode 0600, if a
  future command needs it.

## Notes that cost time to learn

- Keyword search is the `free_text` query param: cars at
  `/automoto/aytokinhta?free_text=…`, property at `/property/results?free_text=…`.
  `/automoto/results?…` redirects to the cars page. Pagination is `?page=N`.
- Results/detail data is embedded in the server-rendered HTML as
  `data-json-data="{&quot;results&quot;:[…]}"` (HTML-escaped JSON). That is the
  parser input; the visible cards are rendered from it by JS.
- Greek prices: `.` is the thousands separator, `,` the decimal (`1.234,56 €`).
- `owner_email`, `account_id`, and geo coordinates appear in the embedded JSON;
  `parse.py` drops them deliberately.
- Professionals (`/professionals/results`) have no embedded JSON either, but
  tiles are server-rendered (`professional-tile-<uuid>`: name, specialty
  chips, bio snippet, location; no price). `--section professionals` parses
  those; `show` accepts `/professionals/results/<uuid>` URLs. Jobs
  (`/εργασία/…`) and the general marketplace (`/search?…xe_stelexos`) load
  results via JavaScript with no embedded data — unsupported (the
  jobs/professionals bundle fetches no discoverable results endpoint;
  `/express/search` is only a homepage slider). Use   `search --url` with an automoto/moto/property/professionals results URL for filtered searches.
- Motorcycles are `--section moto` (`/automoto/mhchanes?free_text=…`,
  `item_type: "moto"`), same embedded-JSON contract as cars.
- Professionals location: `--city`/`--zipcode` (mutually exclusive,
  professionals keyword search only) resolve via
  `/services/places/autocomplete?query=…` to a `place_id`, then search with
  `geo_place_id=…&distance=5000` — the exact flow of the site's location box
  (browser-verified; a zipcode in `free_text` or `area=` does not work).
  Costs one extra autocomplete request; the resolved id is returned as
  `geo_place_id` (`null` when no location was given).
- `robots.txt` disallows crawlers on `/search`, `/automoto/…` results, etc.
  This CLI is user-invoked, one request per command, at human pace — not a
  crawler. Do not bulk-scrape with it.
- `/property/*` returns HTTP 403 to stdlib/curl TLS fingerprints once WAF
  scoring escalates (replay-verified 2026-12-12); curl-cffi Chrome/Firefox
  impersonation returns 200. `_http.py` retries a 403 once, impersonated,
  when the `impersonate` extra is installed. Cookies do not help.

## Layout

```
xe_cli/_http.py     transport (stdlib urllib, cookies in memory only)
xe_cli/parse.py     data-json-data HTML -> dict normalization (pure)
xe_cli/store.py     config dir, 0600 files
xe_cli/api.py       endpoints, workflows, coded errors
xe_cli/cli.py       argparse, JSON/table output, exit codes
tests/              offline first; live tests are opt-in
```

Site markup changes → `parse.py`. Endpoint/param changes → `api.py`. CLI surface
changes → `cli.py`.

## Tests

```bash
pytest                                   # offline; no network
XE_LIVE=1 pytest -m live                 # real site, read-only
```

Live tests cover cars, property, motorcycles (`--section moto`), and
professionals, chain `search → show`, and assert jobs stays unsupported. A daily GitHub Actions
cron (`.github/workflows/live.yml`, 04:17 UTC) runs them; set repo var
`XE_RUNNER` to a self-hosted runner if GitHub datacenter IPs get blocked.

## Security

- `*.har`, `cookies.json`, `session.json`, `config.json`, `.env` are git-ignored.
- Passwords are never stored (there is no login).
- Seller e-mail addresses present in page data are not returned by the CLI.
