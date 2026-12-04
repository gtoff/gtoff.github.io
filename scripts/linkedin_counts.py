#!/usr/bin/env python3
"""Refresh the LinkedIn reaction and comment counts shown on the page.

Reads every data-li="urn:li:..." in index.html, fetches LinkedIn's public embed of that post
(no login needed), and writes:
  - linkedin.json, which the page loads at run time;
  - the fallback numbers inside index.html, so the page is right even without JavaScript.
Posts that fail to load keep their last known numbers. The file is rewritten on every run, so the
"last update" date on the page stays true and the scheduled workflow never goes idle. Exits non-zero only if every post failed.
Standard library only, so it runs on a bare GitHub Actions runner.
"""
import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE, OUT = ROOT / "index.html", ROOT / "linkedin.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


def counts(urn):
    req = urllib.request.Request(f"https://www.linkedin.com/embed/feed/update/{urn}", headers={"User-Agent": UA})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    out = {}
    for k in ("reactions", "comments"):
        m = re.search(rf'data-num-{k}="(\d+)"', html)
        if m:
            out[k] = int(m.group(1))
    if "reactions" not in out:
        raise ValueError("no counts in the embed (login wall or changed markup)")
    return out


def main():
    page = PAGE.read_text()
    urns = list(dict.fromkeys(re.findall(r'data-li="(urn:li:[a-z]+:\d+)"', page)))
    old = json.loads(OUT.read_text()).get("posts", {}) if OUT.exists() else {}
    posts, ok = {}, 0
    for urn in urns:
        try:
            posts[urn] = counts(urn)
            ok += 1
            print(urn, posts[urn])
        except Exception as e:  # one post failing must not wipe the others
            print(f"{urn}: {e}", file=sys.stderr)
            if urn in old:
                posts[urn] = old[urn]
    if not ok:
        sys.exit("no LinkedIn post could be read")
    OUT.write_text(json.dumps({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                               "posts": posts}, indent=1) + "\n")

    def fix(m):
        p = posts.get(m.group(1), {})
        return re.sub(r'(<b data-k="(\w+)">)[\d,]+(</b>)',
                      lambda b: f"{b.group(1)}{p[b.group(2)]:,}{b.group(3)}" if b.group(2) in p else b.group(0),
                      m.group(0))
    page = re.sub(r'data-li="(urn:li:[a-z]+:\d+)">.*?</div></div>', fix, page, flags=re.S)
    today = dt.date.today()
    page = re.sub(r'(<span id="li-updated">) \(last update [^)]*\)', rf"\1 (last update {today.day} {today:%B %Y})", page)
    PAGE.write_text(page)


if __name__ == "__main__":
    main()
