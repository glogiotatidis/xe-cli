---
name: xe
description: Search xe.gr (Χρυσή Ευκαιρία) car and property classifieds from the terminal and read the JSON. Use when the user asks to find cars or homes/properties for sale or rent on xe.gr, inspect a listing, or check the CLI configuration; every command supports --json.
---

# xe

`xe` is an agent-first, read-only CLI for [xe.gr](https://www.xe.gr). It never
prompts and needs no login: pass flags, read one JSON document, branch on the
exit code.

## Commands

```bash
xe search "toyota corolla" --section automoto -n 5 --json
xe search "αθήνα" --section property --page 2 -n 10 --json
xe search --url "https://www.xe.gr/automoto/aytokinhta?free_text=toyota&price_from=5000" --json
xe search "yamaha" --section moto -n 5 --json   # motorcycles
xe search "EVRESIS" --section professionals -n 5 --json
xe search "EVRESIS" --section professionals --zipcode 10431 -n 5 --json   # or --city "Αθήνα"
xe show "https://www.xe.gr/automoto/d/aytokinhta/<uuid>/audi-a3-khfisia" --json
xe info --json
```

- `--section automoto|moto|property|professionals` (default `automoto`). `--page` is 1-based.
  Professionals results have no price (`total_pages: null`); `details`
  carries `specialties`/`bio`. Moto results are cars-shaped with
  `item_type: "moto"`.
  Property `free_text` matches Greek words — `αθήνα`, not `athina`.
- `search --url` replays a pasted xe.gr results URL including its filters;
  do not combine it with a query word.
- Professionals location: `--city "Αθήνα"` or `--zipcode 10431` (one only,
  keyword search only) resolves the place server-side
  (`geo_place_id` in the JSON; `place_not_found` exit 1 if no match) and
  counts as 2 requests against the budget below.
- `show` takes the `url` from a search result (full URL or site path). A bare
  listing UUID does not resolve on xe.gr.

## Reading the JSON

- `search` → `{ok, command, query, section, url, page, total_results,
  total_pages, count, hint?, results: [{id, title, item_type, price, price_text, url,
  address, date, is_commercial, details}]}`. `count` equals `results.length`.
  On zero keyword hits, `hint` suggests retrying the other `--section`
  (default is cars — a property query without `--section property` returns 0);
  `price` is a number in euro or `null`; Greek price text is kept in
  `price_text`. `details` holds section scalars when present (e.g. automoto
  `mileage_km`, `registration_year`; property `bedrooms`, `area`).
- `show` → `{ok, command, listing: {…, description, images, characteristics,
  locality, region, postal_code, company_title, details}}`.
- `info` → `{ok, base_url, config_dir, cookie_file, has_saved_cookies, version,
  user_agent}`. No network call.
- Errors are `{"ok": false, "error": {code, message, details?}}`; exit codes
  are 0 success (including zero results), 1 runtime/parse/not-found, 2 usage,
  3 login required (reserved), 4 network/upstream, 130 interrupted.

## Rules for assistants

- Use `--json` and parse stdout; do not scrape the human table.
- Do not invent prices, availability, dates, or ids. Missing is `null`.
- Preserve Greek text as-is (UTF-8).
- Search first, then `show` the chosen result's `url`. Confirm the exact
  listing with the user before reporting details as fact.
- Jobs and the general marketplace load via JavaScript — unsupported; say so
  instead of guessing. Use `search --url` for filtered
  automoto/moto/property/professionals searches.
- Exit 4 with HTTP 403 on property usually means the `impersonate` extra is
  not installed (see Install); the CLI retries 403s impersonated when present.
- One request per command. Do not bulk-scrape; `robots.txt` disallows crawlers
  on these paths, this tool is for user-invoked searches only.
- **Request budget (soft limits, learned from live WAF behaviour):** aim for
  ≤5 searches and ≤3 `show` calls per conversation, reusing results you
  already have instead of re-searching. Property is the sensitive path: we
  observed HTTP 403 escalation after roughly 15–25 `/property/*` requests in
  under an hour from one IP (cars tolerated more, and ~6 requests/day from
  the daily CI runner is fine). Keep `-n` small (≤5) and don't paginate
  through results to harvest listings. If a command exits 4 with HTTP 403:
  stop making requests, tell the user xe.gr is temporarily rate-limiting
  this IP, and retry later — do not loop-retry, switch terms repeatedly, or
  parallelise; that prolongs the block. (The one automatic impersonated
  retry on 403 is inside the CLI; don't add your own.)
- Never print cookies or config files. Seller e-mails are trimmed by the CLI.

## Install

```bash
pipx install ".[impersonate]"   # recommended; falls back on HTTP 403
# from a checkout: uv run xe ...  (dev env already includes curl-cffi)
```

State lives in `~/.config/xe-cli/` (override `XE_CONFIG_DIR`); no command
currently writes cookies.
