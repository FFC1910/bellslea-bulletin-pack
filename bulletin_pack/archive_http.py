"""Every request to thebrocharchive.co.uk goes through here.

Copied from fraserburgh-on-this-day-reel (src/archive_http.py), which fetches the archive reliably
from GitHub: a browser-like connection (curl_cffi impersonating Chrome, then other browsers if
refused), normal browser headers, a short gap between requests, and a simple "checking your
browser" page handled by following its refresh / form / cookie. Without curl_cffi it falls back
to Python's urllib.
"""
from __future__ import annotations

import re
import time
from typing import Any
from urllib.parse import urlencode, urljoin, urlparse

ARCHIVE_HOST = "thebrocharchive.co.uk"
HOME_URL = f"https://{ARCHIVE_HOST}/"
REQUEST_GAP = 0.4  # seconds between requests, to be gentle on the site
PROFILES = ("chrome", "chrome120", "safari15_5", "edge101")
HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Upgrade-Insecure-Requests": "1",
}

try:
    from curl_cffi import requests as _cffi  # type: ignore
except ImportError:  # local runs without curl_cffi
    _cffi = None

_state: dict[str, Any] = {"session": None, "profile": 0, "last": 0.0, "warmed": False}


class ArchiveFetchError(RuntimeError):
    pass


def is_archive_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == ARCHIVE_HOST or host.endswith("." + ARCHIVE_HOST)


def looks_like_challenge(body: bytes, status: int) -> bool:
    """A bot check instead of the page: HTTP 202, or a tiny page talking about checking/verifying."""
    if status == 202:
        return True
    if len(body) < 600:
        low = body.decode("utf-8", errors="ignore").lower()
        return any(w in low for w in ("challenge", "verify", "checking your browser", "<script"))
    return False


def _session():
    if _state["session"] is None:
        _state["session"] = _cffi.Session(impersonate=PROFILES[_state["profile"] % len(PROFILES)])
        _state["warmed"] = False
    return _state["session"]


def _next_profile() -> None:
    _state["profile"] += 1
    _state["session"] = None


def _pace() -> None:
    wait = REQUEST_GAP - (time.monotonic() - _state["last"])
    if wait > 0:
        time.sleep(wait)
    _state["last"] = time.monotonic()


def _solve_challenge(session, html: str, referer: str):
    """Follow a meta refresh, submit a simple form or set a script cookie; None if there's nothing to do."""
    m = re.search(r"""<meta[^>]+http-equiv=["']?refresh["']?[^>]+content=["'][^"']*url=([^"'\s;>]+)""", html, re.I)
    if m:
        target = urljoin(referer, m.group(1))
        if is_archive_url(target):
            time.sleep(1.5)
            return session.get(target, headers={**HEADERS, "Referer": referer}, timeout=30)
    form = re.search(r"""<form\b([^>]*)>(.*?)</form>""", html, re.I | re.S)
    if form:
        action_m = re.search(r"""action=["']([^"']+)["']""", form.group(1), re.I)
        method_m = re.search(r"""method=["']([^"']+)["']""", form.group(1), re.I)
        action = urljoin(referer, action_m.group(1)) if action_m else referer
        if is_archive_url(action):
            payload = {
                n: v
                for n, v in re.findall(r"""<input[^>]*name=["']([^"']+)["'][^>]*value=["']([^"']*)["']""", form.group(2), re.I)
            }
            time.sleep(1.5)
            if (method_m.group(1) if method_m else "GET").upper() == "POST":
                return session.post(action, data=payload, headers={**HEADERS, "Referer": referer}, timeout=30)
            return session.get(action, params=payload, headers={**HEADERS, "Referer": referer}, timeout=30)
    cookies = re.findall(r"""document\.cookie\s*=\s*["']([^=\s;]+)=([^;"']+)""", html)
    for name, value in cookies:
        session.cookies.set(name, value, domain=ARCHIVE_HOST)
    if cookies:
        time.sleep(1.5)
        return session.get(referer, headers=HEADERS, timeout=30)
    return None


def _fetch_cffi(url: str, data: dict[str, str] | None, method: str, timeout: float) -> bytes:
    last = ""
    for attempt in range(len(PROFILES)):
        session = _session()
        try:
            if not _state["warmed"]:  # like a browser: land on the home page first
                _pace()
                session.get(HOME_URL, headers=HEADERS, timeout=30)
                _state["warmed"] = True
            _pace()
            headers = {**HEADERS, "Referer": HOME_URL}
            if method.upper() == "POST":
                resp = session.post(url, data=data or {}, headers=headers, timeout=timeout)
            else:
                resp = session.get(url, params=data or None, headers=headers, timeout=timeout)
            body = resp.content or b""
            if looks_like_challenge(body, resp.status_code):
                solved = _solve_challenge(session, body.decode("utf-8", errors="ignore"), url)
                if solved is not None and not looks_like_challenge(solved.content or b"", solved.status_code):
                    resp, body = solved, solved.content or b""
                else:
                    last = f"bot check page (HTTP {resp.status_code}, {len(body)} bytes)"
                    print(f"Archive returned a bot check for {url}; trying another browser profile.", flush=True)
                    _next_profile()
                    time.sleep(3 * (attempt + 1))
                    continue
            if resp.status_code != 200:
                raise ArchiveFetchError(f"HTTP {resp.status_code} for {url}")
            return body
        except ArchiveFetchError:
            raise
        except Exception as exc:  # connection reset, timeout...
            last = str(exc)
            _next_profile()
            time.sleep(2 * (attempt + 1))
    raise ArchiveFetchError(f"Couldn't fetch {url}: {last}")


def _fetch_urllib(url: str, data: dict[str, str] | None, method: str, timeout: float) -> bytes:
    from urllib.request import Request, urlopen

    headers = {**HEADERS, "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
    if method.upper() == "POST":
        req = Request(url, data=urlencode(data or {}).encode(), headers={**headers, "Content-Type": "application/x-www-form-urlencoded"})
    else:
        req = Request(f"{url}{'&' if '?' in url else '?'}{urlencode(data)}" if data else url, headers=headers)
    _pace()
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch(url: str, data: dict[str, str] | None = None, method: str = "GET", timeout: float = 10.0) -> bytes:
    """Fetch an archive page or image. Raises on failure; callers decide what an error means."""
    if not is_archive_url(url):
        raise ArchiveFetchError(f"Refusing to fetch a non-archive URL: {url}")
    if _cffi is not None:
        return _fetch_cffi(url, data, method, timeout)
    return _fetch_urllib(url, data, method, timeout)
