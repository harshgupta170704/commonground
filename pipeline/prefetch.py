"""Warm the cache for company websites in parallel ACROSS sites while staying sequential and slow WITHIN each site
(same robots.txt check and per-host delay as fetch.get_page). Then build_db.py runs entirely from cache.
  python pipeline/prefetch.py
"""
from __future__ import annotations

import csv
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pipeline.build_db import CONTACT_PATHS  # noqa: E402
from pipeline.fetch import get_page  # noqa: E402


def main() -> None:
    urls = []
    for s in csv.DictReader(open(os.path.join(ROOT, "pipeline", "seed_startups.csv"), encoding="utf-8")):
        if s.get("domain"):
            urls += [f"https://{s['domain'].strip()}{p}" for p in CONTACT_PATHS]
    for c in csv.DictReader(open(os.path.join(ROOT, "pipeline", "curated_founders.csv"), encoding="utf-8")):
        urls += [u.strip() for u in c["source_url"].split("|") if u.strip()]
    by_host = defaultdict(list)
    for u in dict.fromkeys(urls):
        by_host[urlparse(u).netloc].append(u)

    def run(host: str) -> str:
        ok = 0
        for u in by_host[host]:
            r = get_page(u)
            ok += bool(r.get("text"))
        return f"{host}: {ok}/{len(by_host[host])}"

    with ThreadPoolExecutor(max_workers=12) as ex:
        for line in ex.map(run, list(by_host)):
            print(line, flush=True)


if __name__ == "__main__":
    main()
