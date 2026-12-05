"""Polite, cached HTTP for the data pipeline.

- Wikipedia / Wikidata through their public APIs (the sanctioned way to read them; content is CC BY-SA).
- Company websites only where robots.txt allows our user agent, at most a few pages per site, with a delay.
Everything is cached on disk so a rebuild never re-hits a site.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

UA = "CommonGroundResearch/0.1 (student assignment; low-volume, cached; respects robots.txt)"
CACHE = os.path.join(os.path.dirname(__file__), "cache")
os.makedirs(CACHE, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = UA
_last: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def _key(url: str) -> str:
    return os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest() + ".json")


def _throttle(host: str, gap: float) -> None:
    wait = _last.get(host, 0) + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.time()


def get_json(url: str, params: dict | None = None, gap: float = 1.2) -> dict:
    full = requests.Request("GET", url, params=params).prepare().url
    path = _key(full)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    for attempt in range(5):
        _throttle(urlparse(full).netloc, gap)
        r = S.get(full, timeout=30)
        if r.status_code != 429:
            break
        time.sleep(int(r.headers.get("retry-after", "0") or 0) or 10 * (attempt + 1))  # back off as the server asks
    r.raise_for_status()
    data = r.json()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def robots_ok(url: str) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = S.get(base + "/robots.txt", timeout=15)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            _robots[base] = rp
        except requests.RequestException:
            _robots[base] = None  # unreachable robots.txt -> be conservative, skip the site
    rp = _robots[base]
    return bool(rp and rp.can_fetch(UA, url))


def get_page(url: str, gap: float = 1.5) -> dict:
    """Returns {"url", "status", "text", "skipped"}; cached. Skips anything robots.txt disallows."""
    path = _key("PAGE " + url)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    out = {"url": url, "status": None, "text": "", "skipped": None}
    if not robots_ok(url):
        out["skipped"] = "robots.txt"
    else:
        _throttle(urlparse(url).netloc, gap)
        try:
            r = S.get(url, timeout=20, allow_redirects=True)
            out["status"] = r.status_code
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and "html" in ctype:
                out["text"] = r.text[:600_000]
                out["url"] = r.url
        except requests.RequestException as e:
            out["skipped"] = f"error: {type(e).__name__}"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f)
    return out
