---
name: hahishook-shopping
description: Store adapter for hahishook.com (Israeli nonprofit grocery store, WooCommerce). Use to search products, add/remove items in the account cart, read the cart, and check out. Product names are in Hebrew.
---

# Hahishook shopping

hahishook.com (החישוק) is a nonprofit grocery store on WooCommerce. This skill is
the **store adapter**: search products, log in, and build a cart the user pays for
in their own browser. **Never automate payment.**

Managing a shopping list over time (spreadsheets, scheduled sync, notifications)
is a **separate layer** that calls this skill — keep that out of here so the
adapter stays small and reusable.

## The scripts are the interface

Do everything through these scripts (run with `python3`) and read their
plain-text output. They encode the details you'd otherwise get wrong by hand —
TLS on the macOS python.org build, the login and cart nonces, cookie reuse, and
minor-unit price math. Don't hand-roll HTTP.

### Search — no login needed
```
python3 scripts/search.py "<hebrew term>" [per_page]
```
One product per line: `<id><TAB>₪<price><TAB><name>`. Use `<id>` for the cart.
A `₪0.00` price means a variable/unpurchasable product — skip it.

### Log in — saves the session to cookies.txt
```
python3 scripts/login.py
```
Prompts for credentials (no echo). For automation, set `HAHISHOOK_USER` /
`HAHISHOOK_PASS` in the environment and it runs non-interactively. The saved
session lasts ~14 days; re-run when it expires.

### Add to cart — reuses the saved session
```
python3 scripts/add_to_cart.py <id>:<qty> [<id>:<qty> ...]
```
Adds items to the user's **account** cart and prints the totals plus the
`/cart/` link. Requires a valid `cookies.txt` (run `login.py` first).

### Read the cart — reuses the saved session
```
python3 scripts/read_cart.py
```
Prints the current account cart (`<id><TAB>x<qty><TAB>₪<line><TAB><name>`) plus
the total and the `/cart/` link, or `cart is empty`. Requires `cookies.txt`.

### Remove from the cart — reuses the saved session
```
python3 scripts/remove_item.py <id> [<id> ...]
```
Removes the matching line(s) from the built cart by product id.

## Handoff

Items go into the user's account cart. They open `https://hahishook.com/cart/`
in their own browser (same account) → WooCommerce loads the persisted cart →
they pay. The "link" is just `/cart/`.

## State lives in ~/.hahishook/ — never in the skill directory

Per-user state goes in `~/.hahishook/` (override with the `HAHISHOOK_HOME` env
var): `cookies.txt` (the store session). The skill directory stays pure code, so
every user who installs it gets their own session.

## Extending

Need an operation the scripts don't cover yet (e.g. pull the bulk price feed)?
Add a script under `scripts/` — see `_http.py` for the shared TLS + cookie
helpers and the existing scripts for the request pattern. The endpoint knowledge
lives in the code, not in this file.

## Running inside an ephemeral container (bots)

When this skill runs inside a per-session agent container (e.g. a NanoClaw
WhatsApp bot), `$HOME` is wiped between sessions — point `HAHISHOOK_HOME` at a
**persisted mount**:

- NanoClaw: run every script with `HAHISHOOK_HOME=/workspace/agent/.hahishook`
  (the group folder persists); the scripts live at
  `/app/skills/hahishook-shopping/scripts/`.

**Credential-gateway deployments (NanoClaw + OneCLI):** all container HTTP
transits a MITM credential proxy. Read requests (`search.py`, `read_cart.py`)
pass through with the local cookie jar. **Write requests (POST) — `add_to_cart.py`,
`remove_item.py`, and `login.py` itself — are refused by the gateway (403,
"No credentials configured for hahishook.com") unless the OneCLI vault holds a
`hahishook.com` credential granted to this agent.** The operator maintains that
vault entry (the gateway injects the session cookie in flight); the local
cookie jar is then only needed for reads, if at all.

So, inside a container:
- **Never run `login.py`** — its POST is blocked the same way, and credentials
  shouldn't enter the container anyway. Login/refresh is an operator task on
  the host (unproxied), feeding the vault.
- If a cart write returns 403 naming OneCLI: report to the operator that the
  `hahishook.com` vault credential is missing or expired (~14-day session) —
  don't retry, don't ask the user for credentials in chat.
