"""Discover dated links from public official directories. No copied creative or guessed registration dates."""
import datetime as dt
import hashlib
import html.parser
import re
import urllib.parse
from monitor import permission, download, TextOnly, stamp

MONTHS = dict(zip("января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), range(1,13)))
MONTH = "|".join(MONTHS)
DIRECTORIES = [
    ("5ka", "Пятёрочка", "https://actions.5ka.ru/", r"/[a-zA-Z0-9_-]+/?"),
    ("fix", "Fix Price", "https://fix-price.com/rules", r"/doc/[a-zA-Z0-9_-]+/?"),
]
class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.anchor = None
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.anchor = [dict(attrs).get("href",""), []]
        elif tag == "img" and self.anchor:
            self.anchor[1].append(dict(attrs).get("alt",""))
    def handle_data(self, data):
        if self.anchor:
            self.anchor[1].append(data)
    def handle_endtag(self, tag):
        if tag == "a" and self.anchor:
            href, parts = self.anchor
            self.links.append((href, " ".join(" ".join(parts).split())))
            self.anchor = None

def dates(text):
    m = re.search(r"(\d{1,2})\s+("+MONTH+r")\s+(20\d{2})(?:\s*г(?:ода|\.)?)?\s*(?:по|[—–-])\s*(\d{1,2})\s+("+MONTH+r")\s+(20\d{2})", text, re.I)
    if not m:
        return None
    try:
        a,b = (dt.date(int(m[i+2]), MONTHS[m[i+1].lower()], int(m[i])) for i in (1,4))
    except ValueError:
        return None
    return (a,b) if a <= b and (b-a).days <= 180 else None

def candidates(raw, url, path_pattern, key):
    parser = Links()
    parser.feed(raw)
    seen = set()
    for href, label in parser.links:
        p = urllib.parse.urlsplit(urllib.parse.urljoin(url,href))
        if p.scheme != "https" or p.netloc != urllib.parse.urlsplit(url).netloc or not re.fullmatch(path_pattern,p.path):
            continue
        if key == "fix" and not re.search(r"розыгрыш|приз|чек|выигр", label, re.I):
            continue
        clean = urllib.parse.urlunsplit(("https",p.netloc,p.path.rstrip("/"),"",""))
        if clean not in seen:
            seen.add(clean)
            yield clean,label

def fetch_html(url):
    allowed, delay = permission(url)
    if not allowed:
        raise ValueError("robots denied")
    raw, mime, charset = download(url,delay)
    if mime not in ("text/html","application/xhtml+xml"):
        raise ValueError("not HTML")
    return raw.decode(charset or "utf-8",errors="replace")

def card(key, store, url, label, html, day):
    parser = TextOnly()
    parser.feed(html)
    body = " ".join(parser.parts)
    if not re.search(r"розыгрыш|выигр|победител",body,re.I):
        return None
    period = dates(label) or dates(body)
    if not period or not period[0] <= day <= period[1]:
        return None
    slug = urllib.parse.urlsplit(url).path.rstrip("/").split("/")[-1]
    ident = "auto-" + hashlib.sha256(url.encode()).hexdigest()[:20]
    return {"id":ident,"title":store+" · "+slug.replace("-"," ")[:95],"store":store,"region":"Россия",
            "kind":"Найдена автоматически","zone":"Europe/Moscow","site":url,"source":url,
            "registration":url,"checked":day.isoformat(),"start":period[0].isoformat(),"end":period[1].isoformat(),
            "summary":"Акция найдена на сайте организатора. Указан обнаруженный период; сроки регистрации, покупки и итогов требуют сверки.",
            "point":"Автоматическое обнаружение; не проверено редактором.","stages":[]}

def discover(catalog, previous):
    day = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
    known = {x.get(k,"").rstrip("/") for x in catalog["items"] for k in ("source","site","registration","rules")}
    old = previous.get("discovery",{})
    rows, sources = [], {}
    for key,store,url,pattern in DIRECTORIES:
        found = []
        try:
            links = list(candidates(fetch_html(url),url,pattern,key))
            if not links:
                raise ValueError("directory empty or changed")
            for link,label in links[:12]:
                if link in known:
                    continue
                try:
                    row = card(key,store,link,label,fetch_html(link),day)
                    if row:
                        found.append(row)
                except (OSError,ValueError,LookupError):
                    found.extend(x for x in old.get("items",[]) if x.get("site")==link and x.get("end","")>=day.isoformat())
            sources[key] = {"status":"ok","count":len(found),"checkedAt":stamp()}
        except (OSError,ValueError,LookupError):
            found = [x for x in old.get("items",[]) if x.get("store")==store and x.get("end","")>=day.isoformat()]
            sources[key] = {"status":"unavailable","count":len(found),"checkedAt":stamp()}
        rows.extend(x for x in found if x["site"] not in known)
    return {"updated":day.isoformat(),"items":list({x["id"]:x for x in rows}.values()),"sources":sources}
