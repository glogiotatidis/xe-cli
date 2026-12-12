---
name: xe
description: Search www.xe.gr from the terminal and read the JSON. Use when the user asks to find something on www.xe.gr, inspect a result, or check the CLI's configuration; every command supports --json.
---

# xe

`xe` is an agent-first CLI for [www.xe.gr](https://www.xe.gr). It never prompts: pass
flags or environment variables, read one JSON document, and branch on the exit code.

## Commands

```bash
xe search "widget" -n 10 --json
xe info --json
```

<!-- Add account/cart/orders commands here once implemented. -->

## Reading the JSON

- `search` → `{ok, command, query, count, results: [{id, name, price, unit, available, url}]}`.
  `count` equals `results.length`. `price` is a number or `null`; `id` is the stable
  identifier to use in later commands.
- `info` → `{ok, base_url, config_dir, cookie_file, has_saved_cookies, version, user_agent}`.
  No network call.
- Errors are `{"ok": false, "error": {code, message, details?}}`; exit codes are 0
  success, 1 runtime/parse, 2 usage, 3 login required, 4 network, 130 interrupted.

## Rules for assistants

- Use `--json` and parse stdout; do not scrape the table.
- Do not invent prices, stock, availability, or dates. A missing field is `null`.
- A blank search is a usage error (exit 2); retry with a real term.
- If exit 3 appears, the site needs a login; ask the user to run the login command rather
  than collecting credentials.
- Never print cookies, session files, or account data.
- Respect the site: a handful of searches per request, no bulk scraping, no checkout.

## Install

```bash
pipx install .
```

State lives in `~/.config/xe-cli/` (override `XE_CONFIG_DIR`).
