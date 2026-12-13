#!/usr/bin/env python3
"""Add items to the hahishook cart using the saved authenticated session.

Uses WooCommerce's classic add-to-cart over **GET** (`/?add-to-cart=ID&quantity=N`)
rather than the Store API POST. The site sits behind Cloudflare, which challenges
POSTs to `/wp-json/` from datacenter IPs (403 "Attention Required!") while letting
GETs through — so the GET endpoint is what actually works from a server. The cart
still binds to your account (cookies.txt); open https://hahishook.com/cart/ to pay.
Cart state is read back through the Store API (GET works there too).

Usage:  add_to_cart.py <id>:<qty> [<id>:<qty> ...]
        add_to_cart.py 178225:2 259946:1

Designed for distinct ids per call (one list item per invocation, as the
shopping-list adapter contract uses it); the success check diffs cart quantity
per id before/after.
"""
import sys
import json
import urllib.parse
import urllib.request
import urllib.error

from _http import make_opener, load_jar, data_path, UA, http_error_message

BASE = "https://hahishook.com"
ADD = BASE + "/"                                 # classic: GET /?add-to-cart=ID&quantity=N
CART_API = BASE + "/wp-json/wc/store/v1/cart"    # Store API read (GET passes Cloudflare)
CART_URL = BASE + "/cart/"
COOKIES = data_path("cookies.txt")


def parse_items(args):
    items = []
    for a in args:
        try:
            pid, qty = a.split(":")
            items.append((int(pid), int(qty)))
        except ValueError:
            sys.exit(f"bad item '{a}' — use <id>:<qty>, e.g. 178225:2")
    return items


def read_cart(opener):
    req = urllib.request.Request(CART_API, headers={"User-Agent": UA})
    with opener.open(req, timeout=30) as r:
        return json.load(r)


def qty_by_id(cart):
    return {it["id"]: it["quantity"] for it in cart.get("items", [])}


def add_one(opener, pid, qty):
    """Classic WooCommerce add-to-cart over GET — the request Cloudflare allows."""
    q = urllib.parse.urlencode({"add-to-cart": pid, "quantity": qty})
    req = urllib.request.Request(f"{ADD}?{q}", headers={"User-Agent": UA})
    with opener.open(req, timeout=30) as r:
        r.read()  # follow the redirect; the HTML body isn't needed


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: add_to_cart.py <id>:<qty> [<id>:<qty> ...]")
    items = parse_items(sys.argv[1:])

    jar = load_jar(COOKIES)
    if not any(c.name.startswith("wordpress_logged_in") for c in jar):
        sys.exit("not logged in — run login.py first (no wordpress_logged_in cookie)")
    opener = make_opener(jar)

    before = qty_by_id(read_cart(opener))

    for pid, qty in items:
        try:
            add_one(opener, pid, qty)
        except urllib.error.HTTPError as e:
            # The GET rarely errors (WooCommerce 200s even on a declined add),
            # but if Cloudflare ever blocks it too, surface it legibly.
            print(f"FAILED {pid} x{qty}: {http_error_message(e)}")

    cart = read_cart(opener)
    after = qty_by_id(cart)

    # Truth = what the cart actually holds now (the GET gives no clean success code).
    failed = False
    for pid, qty in items:
        gained = after.get(pid, 0) - before.get(pid, 0)
        if gained > 0:
            print(f"added  {pid} x{gained}")
        else:
            failed = True
            print(f"FAILED {pid} x{qty}: not in cart after add (out of stock / unpurchasable?)")

    totals = cart["totals"]
    minor = int(totals.get("currency_minor_unit", 2))
    total = int(totals["total_price"]) / (10 ** minor)
    print(f"\ncart: {cart['items_count']} items, ₪{total:.2f}")
    print(f"pay here (same account): {CART_URL}")

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
