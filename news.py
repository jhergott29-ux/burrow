"""Burrow news collector.

Runs hourly on GitHub Actions. Reads each outlet's public RSS/Atom feed and
writes news.json (headline, the outlet's own short summary, link, image, time).
Edit FEEDS to add or remove outlets: (outlet name, section, feed URL).
"""
import json, re, time, html, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime

FEEDS = [
    ("NPR", "Top stories", "https://feeds.npr.org/1001/rss.xml"),
    ("BBC News", "World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("The Guardian", "World", "https://www.theguardian.com/world/rss"),
    ("PBS NewsHour", "US", "https://www.pbs.org/newshour/feeds/rss/headlines"),
    ("NPR", "Science", "https://feeds.npr.org/1007/rss.xml"),
    ("BBC News", "Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ("Quanta Magazine", "Science", "https://www.quantamagazine.org/feed/"),
    ("NASA", "Space", "https://www.nasa.gov/news-release/feed/"),
    ("Ars Technica", "Tech", "https://feeds.arstechnica.com/arstechnica/index"),
    ("The Verge", "Tech", "https://www.theverge.com/rss/index.xml"),
    ("BBC News", "Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("NPR", "Business", "https://feeds.npr.org/1006/rss.xml"),
    ("The Guardian", "Business", "https://www.theguardian.com/business/rss"),
    ("CNBC", "Business", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("MPR News", "Minnesota", "https://www.mprnews.org/feed/homepage"),
    ("Minnesota Reformer", "Minnesota", "https://minnesotareformer.com/feed/"),
    ("Sahan Journal", "Minnesota", "https://sahanjournal.com/feed/"),
    ("Star Tribune", "Minnesota", "https://www.startribune.com/local/index.rss2"),
]
PER_FEED = 15
MAX_AGE_HOURS = 72

MEDIA = "{http://search.yahoo.com/mrss/}"
ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"


def text(el):
    return (el.text or "").strip() if el is not None else ""


def clean(s, limit=300):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[: limit - 1].rsplit(" ", 1)[0] + "…"


def when(s):
    if not s:
        return None
    try:
        return parsedate_to_datetime(s).timestamp()
    except Exception:
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def image(item, raw_html):
    for tag in (MEDIA + "thumbnail", MEDIA + "content"):
        for m in item.iter(tag):
            u = m.get("url")
            if u and (m.get("medium") in (None, "image") or re.search(r"\.(jpe?g|png|webp)", u, re.I)):
                return u
    enc = item.find("enclosure")
    if enc is not None and (enc.get("type") or "").startswith("image"):
        return enc.get("url")
    m = re.search(r'<img[^>]+src="([^"]+)"', raw_html or "")
    return html.unescape(m.group(1)) if m else ""


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "BurrowNews/1.0 (personal reader)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return ET.fromstring(r.read())


def parse(root, src, cat):
    out = []
    items = root.findall(".//item") or root.findall(f".//{ATOM}entry")
    for it in items[:PER_FEED]:
        if it.tag == "item":
            title, link = text(it.find("title")), text(it.find("link"))
            raw = text(it.find(CONTENT + "encoded")) or text(it.find("description"))
            summary = text(it.find("description")) or raw
            ts = when(text(it.find("pubDate")) or text(it.find("{http://purl.org/dc/elements/1.1/}date")))
        else:
            title = text(it.find(ATOM + "title"))
            ln = it.find(ATOM + "link[@rel='alternate']")
            if ln is None:
                ln = it.find(ATOM + "link")
            link = ln.get("href") if ln is not None else ""
            raw = text(it.find(ATOM + "content"))
            summary = text(it.find(ATOM + "summary")) or raw
            ts = when(text(it.find(ATOM + "published")) or text(it.find(ATOM + "updated")))
        if not title or not link.startswith("http"):
            continue
        out.append({
            "t": clean(title, 200), "u": link, "s": clean(summary), "src": src, "cat": cat,
            "img": image(it, raw), "ts": int(ts or time.time()),
        })
    return out


def main():
    items, seen = [], set()
    cutoff = time.time() - MAX_AGE_HOURS * 3600
    for src, cat, url in FEEDS:
        try:
            got = parse(fetch(url), src, cat)
            print(f"ok   {src} / {cat}: {len(got)}")
        except Exception as e:
            print(f"FAIL {src} / {cat}: {e}")
            continue
        for i in got:
            k = i["u"].split("?")[0]
            if k not in seen and i["ts"] >= cutoff:
                seen.add(k)
                items.append(i)
    items.sort(key=lambda i: i["ts"], reverse=True)
    if not items:
        raise SystemExit("No stories fetched; leaving news.json unchanged.")
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump({"updated": int(time.time()), "items": items}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {len(items)} stories")


if __name__ == "__main__":
    main()
