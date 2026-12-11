"""Quét tin/SNS theo docs/data/config.json -> docs/data/items.json."""
import hashlib, html, json, os, re, time, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import feedparser, requests

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "docs/data/config.json"
OUT = ROOT / "docs/data/items.json"
NOW = datetime.now(timezone.utc)
FORCE = os.environ.get("FORCE") == "1"
UA = {"User-Agent": "Mozilla/5.0 (news-tracker)"}


def norm(s): return unicodedata.normalize("NFKC", s or "").lower()
def clean(t, n=300):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()[:n]
def iso(dt): return dt.astimezone(timezone.utc).isoformat()
def host(u): return (urlparse(u).netloc or "").replace("www.", "")


def from_feed(url, limit, kind="news"):
    for e in feedparser.parse(url, agent=UA["User-Agent"]).entries[:limit]:
        ts = e.get("published_parsed") or e.get("updated_parsed")
        pub = datetime(*ts[:6], tzinfo=timezone.utc) if ts else NOW
        src = e.get("source") or {}
        title = clean(e.get("title"))
        if src.get("title") and title.endswith(" - " + src["title"]):
            title = title[: -len(src["title"]) - 3]
        yield dict(title=title, link=e.get("link", ""), published=iso(pub), kind=kind,
                   source=src.get("title") or host(e.get("link", "")),
                   domain=host(src.get("href") or e.get("link", "")),
                   summary="" if src else clean(e.get("summary"), 280))


def from_bluesky(q, limit):
    h, p = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not (h and p): return
    s = requests.post("https://bsky.social/xrpc/com.atproto.server.createSession",
                      json={"identifier": h, "password": p}, timeout=20).json()
    r = requests.get("https://bsky.social/xrpc/app.bsky.feed.searchPosts",
                     params={"q": q, "limit": min(limit, 50), "sort": "latest"},
                     headers={"Authorization": "Bearer " + s["accessJwt"]}, timeout=20).json()
    for x in r.get("posts", []):
        t = clean(x["record"].get("text"), 400)
        yield dict(title=t[:100], summary=t, kind="sns", source="Bluesky @" + x["author"]["handle"],
                   domain="bsky.app", published=x["record"].get("createdAt", iso(NOW)),
                   link=f"https://bsky.app/profile/{x['author']['handle']}/post/{x['uri'].split('/')[-1]}")


def from_x(q, limit):
    tok = os.environ.get("X_BEARER_TOKEN")
    if not tok: return
    r = requests.get("https://api.twitter.com/2/tweets/search/recent", timeout=20,
                     headers={"Authorization": "Bearer " + tok},
                     params={"query": q + " -is:retweet lang:ja", "max_results": max(10, min(limit, 100)),
                             "tweet.fields": "created_at", "expansions": "author_id",
                             "user.fields": "username"}).json()
    users = {u["id"]: u["username"] for u in r.get("includes", {}).get("users", [])}
    for x in r.get("data", []):
        u = users.get(x["author_id"], "i")
        t = clean(x["text"], 400)
        yield dict(title=t[:100], summary=t, kind="sns", source="X @" + u, domain="x.com",
                   published=x.get("created_at", iso(NOW)), link=f"https://x.com/{u}/status/{x['id']}")


def collect(t, st):
    n, lang, reg = st["max_per_query"], st["language"], st["region"]
    for q in t.get("queries", []):
        u = (f"https://news.google.com/rss/search?q={quote_plus(q + f' when:{st['recent_days']}d')}"
             f"&hl={lang}&gl={reg}&ceid={reg}:{lang}")
        yield from from_feed(u, n)
    for u in t.get("feeds", []): yield from from_feed(u, n, "rss")
    for m in t.get("mastodon", []):
        inst, _, tag = m.partition("/")
        yield from from_feed(f"https://{inst}/tags/{quote_plus(tag)}.rss", n, "sns")
    for q in t.get("sns_queries", []):
        yield from from_bluesky(q, n)
        yield from from_x(q, n)


def judge(it, t, st):
    """Trả về item đã gắn nhãn, hoặc None nếu không đạt điều kiện."""
    txt = norm(it["title"] + " " + it["summary"])
    has = lambda terms: any(norm(w) in txt for w in terms)
    if t.get("must_any") and not has(t["must_any"]): return None
    if t.get("raffle_any") and not has(t["raffle_any"]): return None
    if t.get("exclude") and has(t["exclude"]): return None
    loc = "local" if has(st["location_terms"]) else "online" if has(st["online_terms"]) else ""
    if t.get("require_location") and not loc: return None
    it["loc"] = loc
    it["trusted"] = any(it["domain"].endswith(d) for d in st["trusted_domains"])
    it["price_check"] = bool(t.get("price_check"))
    return it


def main():
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    st = cfg["settings"]
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    items = {i["id"]: i for i in old.get("items", [])}
    last = old.get("last_run", {})
    names = [t["name"] for t in cfg["topics"]]

    for t in cfg["topics"]:
        if not t.get("enabled", True): continue
        due = NOW - datetime.fromisoformat(last[t["name"]]) if t["name"] in last else None
        if not FORCE and due and due < timedelta(hours=t.get("interval_hours", 1)) - timedelta(minutes=5):
            print("bỏ qua (chưa tới hạn):", t["name"]); continue
        try:
            for it in collect(t, st):
                if not it["title"] or not it["link"]: continue
                it = judge(it, t, st)
                if not it: continue
                key = hashlib.sha1((t["name"] + (it["link"] if it["kind"] == "sns" else norm(it["title"]))).encode()).hexdigest()[:16]
                if key not in items:
                    items[key] = {**it, "id": key, "topic": t["name"], "first_seen": iso(NOW)}
            last[t["name"]] = iso(NOW)
        except Exception as ex:
            print("[lỗi]", t["name"], ex)
        time.sleep(1)

    cut = NOW - timedelta(days=st["keep_days"])
    keep = sorted((i for i in items.values() if i["topic"] in names and datetime.fromisoformat(i["published"].replace("Z", "+00:00")) >= cut),
                  key=lambda i: i["published"], reverse=True)
    OUT.write_text(json.dumps({"updated_at": iso(NOW), "topics": names, "last_run": last, "items": keep},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("Đã lưu", len(keep), "tin")


if __name__ == "__main__":
    main()
