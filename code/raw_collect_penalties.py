"""Collect CSRC 行政处罚决定书 via the searchList JSON API (full text inline).

Taxonomy input (开码): the 案由 in each decision is what the risk taxonomy must
be induced from - 300 for coding, 400 for validation, kappa >= 0.75.
"""
from __future__ import annotations
from _root import raw, RAW_ROOT

import hashlib
import json
import os
import sys
import time
import urllib.request

UA = "Mozilla/5.0 research-prototype"
# Public column hash of the CSRC searchList API path (not a credential).
CH = "28de6b87eda140cb93de4dd10d11867d"
OUT_DIR = raw('raw', 'penalties')


def get_json(url: str, tries: int = 4):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": UA, "Referer": "https://www.csrc.gov.cn/",
                              "X-Requested-With": "XMLHttpRequest"})
            return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore"))
        except Exception as e:
            last = e
            time.sleep(2 * (k + 1))
    raise last


def main() -> None:
    page_size = 20  # the server paginates at 20 no matter what _pageSize says
    page = 1
    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "penalties.jsonl")
    seen = {}
    if os.path.exists(out_path):
        for line in open(out_path, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                seen[r["manuscript_id"]] = r["content_sha256"]
        print(f"[resume] 已有 {len(seen)} 条")

    total = None
    stall = 0
    server_page = None  # the API caps the page at 20 regardless of _pageSize
    # records were written in pagination order: resume at the next page
    page = len(seen) // 20 + 1 if seen else 1
    print(f"[resume] 从 page {page} 继续")
    with open(out_path, "a", encoding="utf-8") as f:
        while True:
            r = get_json(f"https://www.csrc.gov.cn/searchList/{CH}?_isAgg=true&_isJson=true"
                         f"&_pageSize={page_size}&_template=index&_rangeTimeGte=&_channelName="
                         f"&page={page}")
            d = r.get("data", {})
            total = d.get("total", total)
            results = d.get("results", [])
            if results and server_page is None:
                server_page = len(results)
            if not results:
                print(f"page {page}: empty, stop")
                break
            new = 0
            for it in results:
                mid = str(it.get("manuscriptId", ""))
                content = (it.get("content") or "").strip()
                if not mid or not content:
                    continue
                sha = hashlib.sha256(content.encode()).hexdigest()
                if mid in seen and seen[mid] == sha:
                    continue
                rec = {
                    "manuscript_id": mid,
                    "title": it.get("title", ""),
                    "doc_no": "",  # e.g. 〔2026〕45号 - parsed downstream
                    "published": it.get("publishedTimeStr", ""),
                    "url": "https:" + (it.get("url") or ""),
                    "channel": it.get("channelName", ""),
                    "content": content,
                    "content_sha256": sha,
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                seen[mid] = sha
                new += 1
            f.flush()
            print(f"page {page}: +{new} (total {len(seen)}/{total})")
            # stop on the SERVER's page size, not the requested one
            if total and server_page and page * server_page >= int(total):
                break
            if new == 0:
                stall += 1
                if stall >= 3:
                    print("stalled: 3 pages with no new records, stop")
                    break
            else:
                stall = 0
            page += 1
            time.sleep(1.0)
    print(f"完成: {len(seen)} 份 -> {out_path}")


if __name__ == "__main__":
    main()
