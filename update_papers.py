#!/usr/bin/env python3
"""
Refresh papers.json from BVM's own archive.

Reads the master index on the college site, follows every session's index PDF,
collects the course codes, and writes papers.json with the paper links.
Course names in course_names.json are never touched.

Run:  python3 update_papers.py
Needs: pymupdf  (pip install pymupdf)
"""

import json
import os
import re
import sys
import urllib.request
from urllib.parse import unquote

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER = "https://www.bvmengineering.ac.in/Exam%20Papers/Exam%20Papers.pdf"
UA = {"User-Agent": "Mozilla/5.0 (compatible; bvm-pyq-indexer/1.0)"}

CODE = re.compile(r"^[0-9A-Z]{4,7}$")


def fetch(url, tries=3):
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:          # noqa: BLE001 - report and retry
            last = e
    print(f"  ! could not fetch {url}: {last}")
    return None


def pdf_text_and_links(blob):
    import pymupdf
    doc = pymupdf.open(stream=blob, filetype="pdf")
    text = "\n".join(page.get_text() for page in doc)
    links = []
    for page in doc:
        for link in page.get_links():
            uri = link.get("uri")
            if uri:
                links.append(uri)
    return text, links


def session_label(index_url):
    parts = [p for p in unquote(index_url).split("/") if p]
    for part in reversed(parts[:-1]):
        if re.search(r"(summer|winter)\s*\d{4}", part, re.I):
            return re.sub(r"\s+", " ", part).title().replace("Ay", "AY")
    return parts[-2] if len(parts) > 1 else "Unknown"


def codes_in(text):
    found = []
    for raw in text.split():
        tok = raw.strip().strip(",.;:()")
        if CODE.match(tok) and any(c.isdigit() for c in tok) and any(c.isalpha() for c in tok):
            found.append(tok)
    return found


def main():
    print("master index")
    blob = fetch(MASTER)
    if not blob:
        sys.exit("master index unavailable")

    _, links = pdf_text_and_links(blob)
    sessions, seen = [], set()
    for url in links:
        if not re.search(r"exam%20papers.*exam\.pdf$", url, re.I):
            continue
        if url in seen:
            continue
        seen.add(url)
        sessions.append({"label": session_label(url), "indexUrl": url})

    print(f"sessions found: {len(sessions)}")

    papers, seen_paper = [], set()
    for s in sessions:
        folder = s["indexUrl"].rsplit("/", 1)[0]
        blob = fetch(s["indexUrl"])
        if not blob:
            continue
        text, _ = pdf_text_and_links(blob)
        codes = sorted(set(codes_in(text)))
        for code in codes:
            key = (code, s["label"])
            if key in seen_paper:
                continue
            seen_paper.add(key)
            papers.append({"code": code, "session": s["label"], "url": f"{folder}/{code}.PDF"})
        print(f"  {s['label']:<14} {len(codes):>4} codes")

    if not papers:
        sys.exit("no papers found - leaving papers.json alone")

    old = {}
    path = os.path.join(HERE, "papers.json")
    old_sessions = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
        old_sessions = [(x.get("label"), x.get("indexUrl")) for x in prev.get("sessions", [])]
        for p in prev.get("papers", []):
            old[(p["code"], p["session"])] = p["url"]

    added = sum(1 for p in papers if (p["code"], p["session"]) not in old)
    removed = sum(1 for k in old if k not in seen_paper)

    same = (old == {(p["code"], p["session"]): p["url"] for p in papers}
            and old_sessions == [(x["label"], x["indexUrl"]) for x in sessions])
    if same:
        print(f"papers: {len(papers)}  (no change)")
        return

    data = {
        "generated": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "source": MASTER,
        "sessions": sessions,
        "papers": papers,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

    print(f"papers: {len(papers)}  (new: {added}, gone: {removed})")


if __name__ == "__main__":
    main()
