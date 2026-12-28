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
    # Daily news
    ("NPR", "Top stories", "https://feeds.npr.org/1001/rss.xml"),
    ("BBC News", "World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("The Guardian", "World", "https://www.theguardian.com/world/rss"),
    ("PBS NewsHour", "US", "https://www.pbs.org/newshour/feeds/rss/headlines"),
    ("BBC News", "Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("NPR", "Business", "https://feeds.npr.org/1006/rss.xml"),
    ("The Guardian", "Business", "https://www.theguardian.com/business/rss"),
    ("CNBC", "Business", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("Star Tribune", "Business", "https://www.startribune.com/business/index.rss2"),
    ("Harvard Business Review", "Business", "http://feeds.hbr.org/harvardbusiness"),
    ("Fortune", "Business", "https://fortune.com/feed/"),
    ("CNBC", "Finance", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("CNBC Personal Finance", "Finance", "https://www.cnbc.com/id/21324812/device/rss/rss.html"),
    ("MarketWatch", "Finance", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("NPR", "Finance", "https://feeds.npr.org/1017/rss.xml"),
    ("The Guardian", "Finance", "https://www.theguardian.com/money/rss"),
    ("A Wealth of Common Sense", "Finance", "https://awealthofcommonsense.com/feed/"),
    ("Of Dollars and Data", "Finance", "https://ofdollarsanddata.com/feed/"),
    ("MPR News", "Minnesota", "https://www.mprnews.org/feed/homepage"),
    ("Minnesota Reformer", "Minnesota", "https://minnesotareformer.com/feed/"),
    ("Sahan Journal", "Minnesota", "https://sahanjournal.com/feed/"),
    ("Star Tribune", "Minnesota", "https://www.startribune.com/local/index.rss2"),
    ("MinnPost", "Minnesota", "https://www.minnpost.com/feed/"),
    # Interests
    ("IEEE Spectrum", "Engineering", "https://spectrum.ieee.org/feeds/feed.rss"),
    ("MIT News", "Engineering", "https://news.mit.edu/rss/school/engineering"),
    ("Hackaday", "Engineering", "https://hackaday.com/feed/"),
    ("Manufacturing Dive", "Engineering", "https://www.manufacturingdive.com/feeds/news/"),
    ("Outdoor Life", "Outdoors", "https://www.outdoorlife.com/feed/"),
    ("Field & Stream", "Outdoors", "https://www.fieldandstream.com/feed"),
    ("Outside", "Outdoors", "https://www.outsideonline.com/feed/"),
    ("MeatEater", "Outdoors", "https://www.themeateater.com/feed"),
    ("SnowGoer", "Outdoors", "https://snowgoer.com/feed/"),
    ("MidWest Outdoors", "Outdoors", "https://midwestoutdoors.com/feed/"),
    ("Aeon", "Philosophy", "https://aeon.co/feed.rss"),
    ("Psyche", "Philosophy", "https://psyche.co/feed"),
    ("1000-Word Philosophy", "Philosophy", "https://1000wordphilosophy.com/feed/"),
    ("The Marginalian", "Philosophy", "https://www.themarginalian.org/feed/"),
    ("Daily Nous", "Philosophy", "https://dailynous.com/feed/"),
    ("NPR", "Science", "https://feeds.npr.org/1007/rss.xml"),
    ("BBC News", "Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ("Quanta Magazine", "Science", "https://www.quantamagazine.org/feed/"),
    ("Ars Technica", "Science", "https://feeds.arstechnica.com/arstechnica/science"),
    ("NASA", "Space", "https://www.nasa.gov/news-release/feed/"),
    ("SpaceNews", "Space", "https://spacenews.com/feed/"),
    ("Ars Technica", "Space", "https://arstechnica.com/space/feed/"),
    ("Ars Technica", "Tech", "https://feeds.arstechnica.com/arstechnica/index"),
    ("The Verge", "Tech", "https://www.theverge.com/rss/index.xml"),
    ("MIT Technology Review", "Tech", "https://www.technologyreview.com/feed/"),
    ("Yale Environment 360", "Nature", "https://e360.yale.edu/feed.xml"),
    ("The Guardian", "Nature", "https://www.theguardian.com/environment/wildlife/rss"),
    ("Smithsonian", "History", "https://www.smithsonianmag.com/rss/history/"),
    ("The Guardian", "History", "https://www.theguardian.com/science/archaeology/rss"),
    ("NPR", "Music", "https://feeds.npr.org/1039/rss.xml"),
    ("Ultimate Classic Rock", "Music", "https://ultimateclassicrock.com/feed/"),
    ("The Guardian", "Music", "https://www.theguardian.com/music/rss"),
    ("Flying", "Aviation", "https://www.flyingmag.com/feed/"),
    ("AVweb", "Aviation", "https://avweb.com/feed/"),
    ("NPR", "Food", "https://feeds.npr.org/1053/rss.xml"),
    ("The Guardian", "Food", "https://www.theguardian.com/food/rss"),
    ("NPR", "Health", "https://feeds.npr.org/1128/rss.xml"),
    ("STAT", "Health", "https://www.statnews.com/feed/"),
    ("ArchDaily", "Art & design", "https://www.archdaily.com/feed"),
    ("The Guardian", "Art & design", "https://www.theguardian.com/artanddesign/rss"),
]
PER_FEED = 12
# Breaking news goes stale fast. Features and interest pieces stay good for longer.
FAST = {"Top stories", "World", "US", "Business", "Finance", "Minnesota"}
MAX_AGE_HOURS, MAX_AGE_HOURS_SLOW = 72, 14 * 24
LONG = {"Philosophy": 60 * 24}  # essays that don't date

MEDIA = "{http://search.yahoo.com/mrss/}"
ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"


def text(el):
    return (el.text or "").strip() if el is not None else ""


def clean(s, limit=240):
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
    items, seen, now = [], set(), time.time()
    for src, cat, url in FEEDS:
        try:
            got = parse(fetch(url), src, cat)
            print(f"ok   {src} / {cat}: {len(got)}")
        except Exception as e:
            print(f"FAIL {src} / {cat}: {e}")
            continue
        cutoff = now - LONG.get(cat, MAX_AGE_HOURS if cat in FAST else MAX_AGE_HOURS_SLOW) * 3600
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
