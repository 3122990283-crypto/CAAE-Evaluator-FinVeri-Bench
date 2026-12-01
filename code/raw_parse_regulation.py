"""Parse a regulation PDF into article-level JSONL for the citation oracle.

The oracle needs more than a text blob: it must answer "does 第X条 of law Y
exist", "is it applicable to this subject", and "was it in force on that date".
So every article becomes a row with (law_id, article_no) as the key, chapter and
effective-date metadata carried down, and the verbatim text kept for audit.

Mechanical parsing gets law_id/article_no/text/chapter for free. The structured
norm fields (subject_scope, trigger, obligation, approval_body) do NOT come out of
regex - they need legal reading, so they are left empty and the row is marked
`needs_annotation`. Feeding the oracle unannotated rows is fine for existence and
version checks, and wrong for applicability checks, which is why those return None
rather than True when the field is empty.
"""

from __future__ import annotations
from _root import raw, RAW_ROOT

import argparse
import hashlib
import json
import os
import re

import pdfplumber

CN_NUM = "零一二三四五六七八九十百廿卅"
NUM = r"(?:\d+|[零一二三四五六七八九十百]+)"
# 刑法等法典用「第X条之一/之二」为修正案增设条款。不含这个后缀时，2009 与 2020
# 两版刑法都会解析出 452 个条号，版本差异被静默抹掉。
CN_SUFFIX = r"(?:之[零一二三四五六七八九十]+)?"
ARTICLE_RE = re.compile(rf"(第[{CN_NUM}\d]+条{CN_SUFFIX})")
CHAPTER_RE = re.compile(rf"(第[{CN_NUM}]+章)\s*([^\s第]{{0,20}})")
EFFECT_RE = re.compile(rf"自\s*({NUM})\s*年\s*({NUM})\s*月\s*({NUM})\s*日起施行")
# anchor on the promulgation date of the *repealed* rule, not on any year: the
# sentence reads "本办法自 2025 年 7 月 1 日起施行。2021 年 3 月 18 日发布的
# 《…》（证监会令第 182 号）同时废止", and a bare (\d{4})年 grabs 2025.
REPEAL_RE = re.compile(
    r"((?:19|20)\d{2})\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日发布[^。]{0,60}?第\s*(\d+)\s*号", re.S)


def read_pdf(path: str) -> tuple:
    with pdfplumber.open(path) as pdf:
        pages = [(p.extract_text() or "") for p in pdf.pages]
    blob = "\n".join(pages)
    # drop running headers/footers: bare page numbers and repeated law titles
    blob = re.sub(r"\n\s*\d{1,3}\s*$", "\n", blob, flags=re.M)
    blob = re.sub(r"[ \t]+", " ", blob)
    return blob, len(pages)


def split_articles(blob: str) -> list:
    """Return [(article_no, chapter, text)] in document order.

    A real article heading sits at the start of a line; an in-text cross
    reference ("依照第二十一条规定") does not. Requiring a line start plus
    first-occurrence dedupe is what keeps 第六十七条 from being counted twice
    when another article cites it.
    """
    hits = []
    seen = set()
    for m in ARTICLE_RE.finditer(blob):
        before = blob[:m.start()]
        at_line_start = (m.start() == 0) or before.endswith(("\n", " "))
        if not at_line_start or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        hits.append(m)

    chapters = list(CHAPTER_RE.finditer(blob))
    out = []
    for i, m in enumerate(hits):
        start = m.start()
        end = hits[i + 1].start() if i + 1 < len(hits) else len(blob)
        chap = ""
        for c in chapters:
            if c.start() < start:
                chap = f"{c.group(1)}{c.group(2).strip()}"
        text = blob[m.start():end].replace("\n", " ").strip()
        out.append((m.group(1), chap, text))
    return out


def rows_from_blob(law_id: str, title: str, issuer: str, blob: str,
                   effective_from: str = "", source_label: str = "",
                   sha256: str = "", pages: int = 0, gbrq: str = "") -> list:
    """Turn a regulation's plain text into article rows.

    A revised text usually still states the *original* 施行日期, so a regex-only
    fallback can silently attach the wrong date (证券公司监督管理条例-2014 picked up
    2008-06-01). Rule: trust the caller/API date; if only regex is available, accept
    it when its year matches 公布日期, otherwise leave it empty and flag it.
    """
    src, uncertain = "", False
    if effective_from:
        src = "api"
    else:
        m = EFFECT_RE.search(blob)
        if m:
            try:
                cand = (f"{_cn_year(m.group(1))}-{int(_cn_digit(m.group(2))):02d}-"
                        f"{int(_cn_digit(m.group(3))):02d}")
            except Exception:
                cand = ""
            if cand and (not gbrq or cand[:4] == gbrq[:4]):
                effective_from, src = cand, "text"
            else:
                uncertain = True
        else:
            uncertain = True
    r = REPEAL_RE.search(blob)
    repealed = {"year": r.group(1), "order_no": r.group(2)} if r else {}

    rows = []
    for no, chap, text in split_articles(blob):
        rows.append({
            "law_id": law_id, "law_title": title, "issuer": issuer,
            "effective_from": effective_from, "effective_to": None,
            "effective_from_source": src, "effective_from_uncertain": uncertain,
            "article_no": no, "chapter": chap, "text": text,
            # populated by legal annotation, not by regex; see module docstring
            "norm_type": "", "subject_scope": [], "trigger": [],
            "obligation": [], "approval_body": [], "deadline": "",
            "needs_annotation": True,
            "source": source_label, "source_sha256": sha256,
            "pages": pages, "chars": len(text),
            "replaces": repealed,
        })
    return rows


def _cn_digit(s: str) -> int:
    d = {c: i for i, c in enumerate("零一二三四五六七八九")}
    s = s.strip()
    if s.isdigit():
        return int(s)
    if s.startswith("十"):
        return 10 + (d.get(s[1:], 0) if len(s) > 1 else 0)
    if "十" in s:
        a, b = s.split("十", 1)
        return d.get(a, 1) * 10 + (d.get(b, 0) if b else 0)
    return d.get(s, 0)


def _cn_year(y: str) -> str:
    return "".join(str(_cn_digit(c)) for c in y if c in CN_NUM or c.isdigit())


def build(law_id: str, title: str, issuer: str, pdf_path: str,
          effective_from: str = "", note: str = "") -> tuple:
    blob, npages = read_pdf(pdf_path)
    rows = rows_from_blob(law_id, title, issuer, blob, effective_from,
                          source_label=f"pdf:{os.path.basename(pdf_path)}",
                          sha256=hashlib.sha256(open(pdf_path, "rb").read()).hexdigest(),
                          pages=npages)
    return rows, blob


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--law-id", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--issuer", default="中国证监会")
    ap.add_argument("--effective-from", default="")
    ap.add_argument("--out", default=raw('raw', 'regulations', 'articles.jsonl'))
    ap.add_argument("--also-text", default="")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    rows, blob = build(args.law_id, args.title, args.issuer, args.pdf,
                       args.effective_from, note="机械解析，未做法律标注")
    with open(args.out, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if args.also_text:
        with open(args.also_text, "w", encoding="utf-8") as f:
            f.write(blob)

    with open(args.out, encoding="utf-8") as f:
        total = sum(1 for _ in f)
    print(f"{args.law_id}: 解析出 {len(rows)} 条，累计 {total} 条 → {args.out}")
    print("  effective_from =", rows[0]["effective_from"] or "(未识别)",
          "| replaces =", rows[0]["replaces"] or "(未识别)")
    print("  首条:", rows[0]["article_no"], rows[0]["text"][:56])
    print("  末条:", rows[-1]["article_no"], rows[-1]["text"][:56])
    dupes = len(rows) - len({r["article_no"] for r in rows})
    if dupes:
        print(f"  ⚠ 条号重复 {dupes} 处：跨章引用或附表里的『第X条』被误切，需抽查")


if __name__ == "__main__":
    main()
