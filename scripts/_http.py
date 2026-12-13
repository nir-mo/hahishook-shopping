#!/usr/bin/env python3
"""Shared HTTP helpers for the hahishook scripts.

- ssl_context(): TLS verification that works on the python.org macOS build
  (which doesn't link system root certs) via certifi, falling back to the
  system default (e.g. on EC2 where system certs verify fine).
- a cookie-jar-backed opener + load/save for the authenticated flows.
"""
import json
import os
import ssl
import http.cookiejar
import urllib.request

UA = "hahishook-skill/0.1"


def http_error_message(e):
    """Readable message from an HTTPError, tolerant of a non-JSON body.

    WooCommerce's Store API returns JSON errors (`{"message": ...}`), but a
    Cloudflare challenge, a WAF, or an nginx error page returns HTML/text —
    `json.loads` on those raises and hides the real failure. Fall back to the
    status code, content-type, and a short snippet of the raw body.
    """
    try:
        raw = e.read() or b""
    except Exception:
        raw = b""
    try:
        return json.loads(raw).get("message", e.reason)
    except (ValueError, AttributeError):
        ct = e.headers.get("content-type", "?") if getattr(e, "headers", None) else "?"
        snippet = raw[:200].decode("utf-8", "replace").strip().replace("\n", " ")
        return f"HTTP {e.code} [{ct}]: {snippet or e.reason}"

# All per-user state (cookies.txt, list.json, usuals.json) lives OUTSIDE the
# skill directory so the skill itself stays pure code — reusable, updateable
# via git pull, and shareable between users without mixing their sessions.
DATA_DIR = os.environ.get("HAHISHOOK_HOME") or os.path.expanduser("~/.hahishook")


def data_path(name):
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, name)


def ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def make_opener(jar):
    """URL opener that persists cookies into `jar` and verifies TLS.

    Passing our own HTTPSHandler replaces urllib's default one (so the context
    is used); the cookie processor is added; the default redirect handler stays,
    so login's 302 is followed and its Set-Cookie headers are captured.
    """
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar),
        urllib.request.HTTPSHandler(context=ssl_context()),
    )


def load_jar(path):
    """Netscape-format cookie jar (also readable by curl).

    Missing file → empty jar (log in to create it). Corrupt/truncated file →
    also an empty jar rather than a crash, so a bad cookies.txt just means
    "log in again".
    """
    jar = http.cookiejar.MozillaCookieJar(path)
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except (FileNotFoundError, http.cookiejar.LoadError):
        pass
    return jar


def save_jar(jar):
    # ignore_discard: keep session cookies (the woo session has no expiry)
    jar.save(ignore_discard=True, ignore_expires=True)
