#!/usr/bin/env python3
"""עין על טורקיה – writes RSS feeds for feed readers:
  site/feed.xml        every event (one item per group of duplicate reports), newest 150
  site/feed-grave.xml  only serious threats (severity 3)
Titles are in Hebrew when a translation exists; the description holds the other languages and the original.
"""
import json
import os
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.json")
STORE = os.path.join(ROOT, "state", "items.jsonl")
SITE = os.path.join(ROOT, "site")
MARK = {3: "🔴", 2: "🟠", 1: "⚪"}


def text_in(it, lang):
    if (it.get("lang") or "") == lang:
        return it["title"]
    tr = it.get("tr", {}).get(lang)
    return tr[0] if tr else None


def write(path, title, items, site):
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0"><channel>',
           f"<title>{escape(title)}</title>", f"<link>{escape(site)}</link>",
           "<description>Menaces turques envers Israël – sources ouvertes, tri automatique</description>",
           "<language>he</language>",
           f"<lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>"]
    for it in items:
        sev = it.get("gsev", it["sev"])
        he = text_in(it, "he") or it["title"]
        desc = []
        for lang in ("fr", "en"):
            t = text_in(it, lang)
            if t and t != he:
                desc.append(t)
        if it["title"] not in (he, *desc):
            desc.append(f"[{it.get('lang', '')}] {it['title']}")
        desc.append(f"{it['source']}" + (f" · {it['n']} sources" if it.get("n", 1) > 1 else ""))
        pub = datetime.strptime(it["published"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        out.append("<item>"
                   f"<title>{escape(MARK.get(sev, '') + ' ' + he)}</title>"
                   f"<link>{escape(it['link'])}</link>"
                   f"<guid isPermaLink=\"false\">{it['grp']}</guid>"
                   f"<category>{it['cat']}</category>"
                   f"<pubDate>{format_datetime(pub)}</pubDate>"
                   f"<description>{escape('<br>'.join(escape(d) for d in desc))}</description>"
                   "</item>")
    out.append("</channel></rss>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    site = cfg.get("site_url", "")
    with open(STORE, encoding="utf-8") as f:
        items = [json.loads(l) for l in f if l.strip()]
    heads = sorted((i for i in items if i.get("grp") == i["id"]), key=lambda i: i["published"], reverse=True)
    write(os.path.join(SITE, "feed.xml"), "עין על טורקיה", heads[:150], site)
    write(os.path.join(SITE, "feed-grave.xml"), "עין על טורקיה – 🔴",
          [i for i in heads if i.get("gsev", i["sev"]) >= 3][:100], site)


if __name__ == "__main__":
    main()
