"""Discover dated links from public official directories. No copied creative or guessed registration dates."""
import datetime as dt
import hashlib
import html.parser
import re
import urllib.parse
import subprocess
import urllib.error
import socket
import xml.etree.ElementTree as ET
from monitor import permission, download, TextOnly, stamp

MONTHS = dict(zip("января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), range(1,13)))
MONTH = "|".join(MONTHS)
DIRECTORIES = [
    ("nado", "Промонадо", "https://promo-nado.ru/actions", r"/[a-zA-Z0-9_-]+/?"),
    ("fix-specials", "Fix Price", "https://fix-price.com/specials", r"/specials/\d+/?"),
    ("dobry", "Разные сети", "https://dobrycola-promo.ru/", r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)?/?"),
    ("5ka", "Пятёрочка", "https://actions.5ka.ru/", r"/[a-zA-Z0-9_-]+/?"),
    ("fix", "Fix Price", "https://fix-price.com/rules", r"/doc/[a-zA-Z0-9_-]+/?"),
    ("magnit", "Магнит", "https://magnit.ru/promo-catalog", r"/(?:promo-product|anons|popular)/[a-zA-Z0-9_-]+/?"),
    ("lenta", "Лента", "https://lenta.com/action/", r"/(?:action/detail/\d+|landings/[a-zA-Z0-9_-]+)/?"),
    ("perekrestok", "Перекрёсток", "https://www.perekrestok.ru/promotions", r"/promotions/[a-zA-Z0-9_-]+/?"),
]
SITEMAPS = [
    ("dixy-map","Дикси","https://dixy.ru/sitemap.xml",r"/(?:promo|promotions|actions|akcii|aktsii)/[^/]+/?"),
]
def sitemap_candidates(url, pattern):
    root_host = urllib.parse.urlsplit(url).hostname
    def allowed_url(value):
        p = urllib.parse.urlsplit(value)
        return p.scheme=="https" and not p.username and not p.password and not p.query and p.port in (None,443) and (p.hostname==root_host or (p.hostname or "").endswith("."+root_host))
    def read(value):
        if not allowed_url(value):
            raise ValueError("foreign sitemap")
        allowed,delay=permission(value)
        if not allowed:
            raise ValueError("robots denied")
        raw,_,_=download(value,delay)
        if len(raw)>2000000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("unsafe sitemap")
        return ET.fromstring(raw)
    root=read(url)
    tag=root.tag.rsplit("}",1)[-1]
    if tag not in ("sitemapindex","urlset"):
        raise ValueError("not sitemap")
    roots=[root]
    if tag=="sitemapindex":
        roots=[]
        for loc in root.findall(".//{*}loc")[:4]:
            if loc.text and allowed_url(loc.text.strip()):
                try:
                    roots.append(read(loc.text.strip()))
                except (OSError,ValueError,LookupError,ET.ParseError):
                    continue
        if not roots:
            raise ValueError("no readable child sitemap")
    seen=set()
    for doc in roots:
        if doc.tag.rsplit("}",1)[-1]!="urlset":
            continue
        for loc in doc.findall(".//{*}loc"):
            value=(loc.text or "").strip()
            if not allowed_url(value):
                continue
            p=urllib.parse.urlsplit(value)
            if not re.fullmatch(pattern,p.path) and not (p.hostname!=root_host and p.path in ("","/")):
                continue
            clean=urllib.parse.urlunsplit(("https",p.netloc,p.path.rstrip("/") or "/","",""))
            if clean not in seen:
                seen.add(clean)
                yield clean,""
            if len(seen)>=500:
                return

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
    """Accept only explicit four-digit years; share a year/month when unambiguous."""
    text = " ".join(text.split())
    sep = r"\s*(?:по|[—–-])\s*"
    tail = r"(?:\s*(?:года|г\.?))?"
    full = r"(\d{1,2})\s+("+MONTH+r")\s+(20\d{2})"+tail
    short = r"(\d{1,2})\s+("+MONTH+r")"
    numeric = r"(\d{1,2})[.](\d{1,2})[.](20\d{2})"+tail
    def month(x): return MONTHS[x.lower()] if not x.isdigit() else int(x)
    def date(d,m,y): return dt.date(int(y),month(m),int(d))
    for pattern, mode in [(full+sep+full,0), (numeric+sep+numeric,0),
                          (short+sep+full,1), (r"(\d{1,2})"+sep+full,2)]:
        m = re.search(pattern,text,re.I)
        if not m:
            continue
        try:
            g = m.groups()
            if mode == 0:
                a,b = date(*g[:3]), date(*g[3:])
            elif mode == 1:
                a,b = date(g[0],g[1],g[4]), date(g[2],g[3],g[4])
            else:
                a,b = date(g[0],g[2],g[3]), date(g[1],g[2],g[3])
        except ValueError:
            continue
        if a <= b and (b-a).days <= 180:
            return a,b
    return None

def clean_times(text):
    text = re.sub(r"\b\d{1,2}\s*час(?:а|ов)?\s*\d{1,2}\s*мин(?:ут[аы]?)?\.?\s*(?:\d{1,2}\s*сек(?:унд[аы]?)?\.?)?", " ", text, flags=re.I)
    text = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", " ", text)
    text = re.sub(r"\b(?:по московскому времени|мск|включительно)\b", " ", text, flags=re.I)
    return " ".join(text.split())

def registration_dates(text):
    # Do not confuse overall campaign period or a winner/claim date with registration.
    m = re.search(r"(?:период|сроки?)\s+(?:для\s+)?(?:(?:приобретения|покупки|совершения\s+покуп(?:ок|ки))[^:.;]{0,80}\s+и\s+)?регистрации\s+чеков(?:\s+для\s+участия\s+в\s+(?:акции|розыгрышах?))?\s*[:—–-]?\s*(.{0,160})", text,re.I)
    return dates(clean_times(m.group(1))) if m else None

def purchase_dates(text):
    m = re.search(r"(?:период|сроки?)\s+(?:совершения\s+покуп(?:ок|ки)|приобретения\s+(?:продукции|товаров?))\s*[:—–-]?\s*(.{0,160})", text,re.I)
    return dates(clean_times(m.group(1))) if m else None

def result_deadline(text):
    # Only explicit publication deadlines; never infer from draw or delivery dates.
    pattern = r"(?:публикация|размещение)\s+(?:списка\s+победителей|результатов\s+(?:акции|розыгрыша))\s*[:—–-]?\s*(?:осуществляется\s+)?(?:не\s+позднее|до)\s+(\d{1,2})(?:\s+("+MONTH+r")\s+|[.](\d{1,2})[.])(20\d{2})"
    found=set()
    for m in re.finditer(pattern,text,re.I):
        try:
            found.add(dt.date(int(m[4]),MONTHS[m[2].lower()] if m[2] else int(m[3]),int(m[1])))
        except ValueError:
            continue
    return next(iter(found)) if len(found)==1 else None

def candidates(raw, url, path_pattern, key):
    parser = Links()
    parser.feed(raw)
    seen = set()
    for href, label in parser.links:
        p = urllib.parse.urlsplit(urllib.parse.urljoin(url,href))
        if p.scheme != "https" or p.netloc != urllib.parse.urlsplit(url).netloc or not re.fullmatch(path_pattern,p.path):
            continue
        if key in ("fix","lenta","perekrestok","nado") and not re.search(r"розыгрыш|приз|чек|выигр|подар|стимулирующ|участвовать", label, re.I):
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

RULE_HOSTS = {"5ka-media.x5static.net","files.perekrestok.ru","cdn.lentochka.lenta.com","magnit-api-cdn.prod.ya.magnit.ru"}
def rules_pdf_link(html, page):
    parser = Links()
    parser.feed(html)
    for href,label in parser.links:
        url = urllib.parse.urljoin(page,href)
        p = urllib.parse.urlsplit(url)
        if p.scheme != "https" or p.username or p.password or p.query:
            continue
        if p.hostname not in RULE_HOSTS and p.hostname != urllib.parse.urlsplit(page).hostname:
            continue
        if p.path.lower().endswith(".pdf") and re.search(r"правил|услови",label,re.I):
            return urllib.parse.urlunsplit(("https",p.netloc,p.path,"",""))
    return None

def read_pdf(url):
    allowed, delay = permission(url)
    if not allowed:
        raise ValueError("robots denied")
    raw, _, _ = download(url,delay)
    if not raw.startswith(b"%PDF-"):
        raise ValueError("not PDF")
    # Local, free text extraction; no OCR or external AI service.
    result = subprocess.run(["pdftotext","-f","1","-l","8","-","-"],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,check=True)
    return " ".join(result.stdout.decode("utf-8",errors="replace").split())[:100000]

def card(key, store, url, label, html, day, rules_text="", rules_url=""):
    parser = TextOnly()
    parser.feed(html)
    body = " ".join(parser.parts)
    if not re.search(r"розыгрыш|выигр|победител",body+' '+rules_text,re.I):
        return None
    reg = registration_dates(rules_text) or registration_dates(body)
    purchase = purchase_dates(rules_text) or purchase_dates(body)
    if not reg and purchase and not purchase[0] <= day <= purchase[1]:
        return None
    if reg and not reg[0] <= day <= reg[1]:
        return None
    period = reg or purchase or dates(label) or dates(body) or dates(rules_text)
    if not period or not period[0] <= day <= period[1]:
        return None
    slug = urllib.parse.urlsplit(url).path.rstrip("/").split("/")[-1]
    ident = "auto-" + hashlib.sha256(url.encode()).hexdigest()[:20]
    title_match = re.search(r"<title[^>]*>([^<]{2,180})</title>",html,re.I)
    from html import unescape
    title = " ".join(unescape(title_match[1]).split()) if title_match else ""
    if not title or title.lower() in ("главная","акции","fix price"):
        title = store+" · "+slug.replace("-"," ")[:95]
    row = {"id":ident,"title":title[:120],"store":store,"region":"Россия",
            "kind":"Найдена автоматически","zone":"Europe/Moscow","site":url,"source":url,
            "registration":url,"checked":day.isoformat(),"start":period[0].isoformat(),"end":period[1].isoformat(),
            "summary":"Акция найдена на сайте организатора. Указан обнаруженный период; сроки регистрации, покупки и итогов требуют сверки.",
            "point":"Автоматическое обнаружение; не проверено редактором.","stages":[]}
    if rules_url:
        row["rules"] = rules_url
    if re.search(r"регистрируйте\s+чек|зарегистрируйте\s+чек|регистраци[яию]\s+чек",body+" "+rules_text,re.I):
        row["kind"] = "Чек"
    if purchase and purchase[0] >= period[0] and purchase[1] <= period[1]:
        row.update(buyStart=purchase[0].isoformat(),buyEnd=purchase[1].isoformat())
    if re.search(r"список\s+победителей|результаты\s+розыгрыш|публикация\s+результат",body,re.I):
        row["results"] = url
    if reg and reg[0] <= day <= reg[1] and reg[0] >= period[0] and reg[1] <= period[1]:
        row.update(regStart=reg[0].isoformat(), regEnd=reg[1].isoformat(), kind="Чек", summary="Найден срок регистрации чеков. Условия покупки и призы уточните на официальном сайте.")
    deadline = result_deadline(rules_text) or result_deadline(body)
    if deadline and period[0] <= deadline <= period[1]+dt.timedelta(days=180):
        row["stages"] = [{"id":"auto-result","name":"Проверка публикации итогов","draw":"","result":deadline.isoformat()}]
        row["results"] = url
    return row

def official_path(url):
    p = urllib.parse.urlsplit(url)
    return (p.hostname or "").lower() + p.path.rstrip("/")

def still_active(row, day):
    return row.get("end","") >= day and (row.get("regEnd") or row.get("buyEnd") or row.get("end","")) >= day

def error_code(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return "http-"+str(exc.code)
    if isinstance(exc, ET.ParseError):
        return "invalid-xml"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(exc, urllib.error.URLError):
        return "timeout" if isinstance(exc.reason, TimeoutError) else "network"
    if isinstance(exc, ValueError):
        if "robots" in str(exc).lower():
            return "robots"
        if "directory empty" in str(exc):
            return "no-links"
        return "invalid-response"
    return "fetch-error"

def discover(catalog, previous):
    day = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
    known = {official_path(x.get(k,"")) for x in catalog["items"] for k in ("source","site","registration","rules")}
    old = previous.get("discovery",{})
    rows, sources = [], {}
    for key,store,url,pattern in DIRECTORIES + SITEMAPS:
        found = []
        try:
            links = list(sitemap_candidates(url,pattern)) if key.endswith('-map') else list(candidates(fetch_html(url),url,pattern,key))
            if not links:
                raise ValueError("directory empty or changed")
            eligible = [(link,label) for link,label in links if official_path(link) not in known]
            # Rotate bounded batches across refreshes, instead of always reading the first 16.
            previous_cursor = old.get("sources",{}).get(key,{}).get("cursor",0)
            cursor = previous_cursor if isinstance(previous_cursor,int) and previous_cursor>=0 else 0
            offset = cursor % max(1,len(eligible))
            batch = (eligible[offset:] + eligible[:offset])[:16]
            attempted = {link for link,_ in batch}
            available = {link for link,_ in eligible}
            found.extend(x for x in old.get("items",[]) if x.get("store")==store and x.get("site") in available-attempted and still_active(x,day.isoformat()))
            for link,label in batch:
                try:
                    html = fetch_html(link)
                    pdf = rules_pdf_link(html,link)
                    extracted = ""
                    if pdf:
                        try:
                            extracted = read_pdf(pdf)
                        except (OSError,ValueError,LookupError,subprocess.SubprocessError):
                            pass
                    row = card(key,store,link,label,html,day,extracted,pdf or "")
                    if row:
                        found.append(row)
                except (OSError,ValueError,LookupError):
                    found.extend(x for x in old.get("items",[]) if x.get("site")==link and still_active(x,day.isoformat()))
            sources[key] = {"status":"ok","count":len(found),"checkedAt":stamp(),"cursor":(offset+len(batch))%max(1,len(eligible)),"candidates":len(eligible),"scanned":len(batch)}
        except (OSError,ValueError,LookupError,ET.ParseError) as exc:
            found = [x for x in old.get("items",[]) if x.get("store")==store and still_active(x,day.isoformat())]
            sources[key] = {"status":"unavailable","reason":error_code(exc),"count":len(found),"checkedAt":stamp(),"cursor":old.get("sources",{}).get(key,{}).get("cursor",0)}
        rows.extend(x for x in found if official_path(x["site"]) not in known)
    items = list({official_path(x["site"]):x for x in rows if still_active(x,day.isoformat())}.values())
    items.sort(key=lambda x:(x.get("kind")!="Чек",x.get("regEnd") or x["end"],x["id"]))
    items=items[:100]
    # Keep previously public result URLs on the watch list for 90 days after the
    # last observed campaign period, without showing them as new opportunities.
    cutoff = (day - dt.timedelta(days=90)).isoformat()
    tracked = {x["id"]:x for x in old.get("tracked",[]) + old.get("items",[]) + items
               if x.get("results") and x.get("end","") >= cutoff
               and official_path(x.get("site","")) not in known}
    return {"updated":day.isoformat(),"items":items,"sources":sources,
            "tracked":list(tracked.values())[-100:]}
