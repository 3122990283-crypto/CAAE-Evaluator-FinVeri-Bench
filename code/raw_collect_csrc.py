"""Collect CSRC departmental rules (部门规章 / 证监会令) into the law corpus.

flk.npc.gov.cn does not hold 部门规章, and gov.cn's 国家规章库 sits behind the
Athena search proxy with opaque field ids. CSRC itself is simpler: every 令 page is
static HTML whose full text is a PDF attachment, and the resolved attachment path
repeats the content id (`/c101953/c{id}/{id}/files/附件N：X.pdf`) - shortening it
returns a JS interstitial instead of the file.

Provide the 令 pages with --pages; find them from a CSRC listing page with
--from-listing (it greps for c101953 content links).
"""

from __future__ import annotations
from _root import raw, RAW_ROOT

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_regulation import read_pdf, rows_from_blob  # noqa: E402

UA = "Mozilla/5.0 research-prototype"
ORDER_RE = re.compile(r"【第?\s*(\d+)\s*号令?】?\s*《?([^》<]+)》?")


def get(url: str, referer: str = "") -> bytes:
    h = {"User-Agent": UA}
    if referer:
        h["Referer"] = referer
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60).read()


def listing_links(html: str, base: str) -> list:
    out = []
    for href, text in re.findall(r'href="([^"]*c101953[^"]*content\.shtml)"[^>]*>\s*([^<]{6,90})', html):
        url = urllib.parse.urljoin(base, href)
        title = text.strip()
        if url not in [u for u, _ in out]:
            out.append((url, title))
    return out


def _quote(url: str) -> str:
    """CSRC attachment hrefs carry raw Chinese in the path, which http.client
    refuses to put on the request line."""
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme, p.netloc,
                                    urllib.parse.quote(p.path), p.query, p.fragment))


def attachments(page_url: str, html: str) -> list:
    """Resolve attachment hrefs, keeping the duplicated id path segment."""
    found = []
    for href, label in re.findall(r'href="([^"]*files/[^"]+\.pdf)"[^>]*>([^<]{2,80})', html, re.I):
        url = _quote(urllib.parse.urljoin(page_url, href))
        if url not in [u for u, _ in found]:
            found.append((url, label.strip()))
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=raw('raw', 'regulations'))
    ap.add_argument("--pages", nargs="*", default=[])
    ap.add_argument("--from-listing", default="", help="CSRC page to harvest 令 links from")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--delay", type=float, default=0.6)
    args = ap.parse_args()

    pages = list(args.pages)
    if args.from_listing:
        html = get(args.from_listing).decode("utf-8", "ignore")
        pages += [u for u, _t in listing_links(html, args.from_listing)]
    pages = pages[:args.limit]
    if not pages:
        sys.exit("no 令 pages given; use --pages or --from-listing")

    index = os.path.join(args.out, "articles.jsonl")
    have = set()
    if os.path.exists(index):
        with open(index, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    have.add(json.loads(line)["law_id"])

    os.makedirs(os.path.join(args.out, "pdf"), exist_ok=True)
    added = 0
    with open(index, "a", encoding="utf-8") as out:
        for page_url in pages:
            html = get(page_url).decode("utf-8", "ignore")
            m = ORDER_RE.search(html)
            if not m:
                print(f"[skip] 认不出令号/名称: {page_url}")
                continue
            order, name = m.group(1), m.group(2).strip()
            atts = attachments(page_url, html)
            # 附件1 is the rule text; 附件2 is usually 修订说明
            main = [a for a in atts if "附件1" in a[1]] or atts
            if not main:
                print(f"[skip] {name}: 无 PDF 附件")
                continue
            url, label = main[0]
            law_id = f"{name}-第{order}号令"
            if law_id in have:
                print(f"[已有] {law_id}")
                continue
            blob = get(url, referer=page_url)
            if blob[:5] != b"%PDF-":
                print(f"[fail] {name}: 附件不是 PDF ({blob[:8]!r}) —— 检查路径是否漏了重复 id")
                continue
            dest = os.path.join(args.out, "pdf", f"{law_id}.pdf")
            with open(dest, "wb") as f:
                f.write(blob)
            text, npages = read_pdf(dest)
            rows = rows_from_blob(law_id, f"{name}（证监会令第{order}号）", "中国证监会",
                                  text, source_label="csrc.gov.cn",
                                  sha256=hashlib.sha256(blob).hexdigest(), pages=npages)
            if not rows:
                print(f"[fail] {name}: 未切出条文")
                continue
            for r in rows:
                r["csrc_order"] = order
                r["source_page"] = page_url
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"[ok] {law_id}: {len(rows)} 条 / {npages} 页 "
                  f"eff={rows[0]['effective_from'] or '(空)'}"
                  f"{' ⚠不确定' if rows[0]['effective_from_uncertain'] else ''}")
            added += len(rows)
            have.add(law_id)
            time.sleep(args.delay)
    print("新增条文", added)


if __name__ == "__main__":
    main()
