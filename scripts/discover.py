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
import json
import pathlib
import concurrent.futures
import http.client

CONFIG = {o["id"]:o for o in json.loads(pathlib.Path(__file__).with_name("sources.json").read_text())}
DIRECTORIES, SITEMAPS = [], []
for k,o in CONFIG.items():
    target = SITEMAPS if o["type"]=="sitemap" else DIRECTORIES
    target.append((k,o.get("store",""),o["url"],o.get("pattern","")))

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
            self.anchor = [dict(attrs).get("href") or "", []]
        elif tag == "img" and self.anchor:
            self.anchor[1].append(dict(attrs).get("alt") or "")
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
    text = re.sub(r"«(\d{1,2})»",r"\1"," ".join(text.split()))
    sep = r"\s*(?:по|до|[—–-])\s*"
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
    text = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b(?:\s*ч\.)?", " ", text)
    text = re.sub(r"\b(?:по московскому времени|мск|включительно)\b", " ", text, flags=re.I)
    return " ".join(text.split())

def scoped(text, pattern):
    # Stay in the same clause. Never borrow dates from the next paragraph.
    for m in re.finditer(pattern,text,re.I):
        tail = re.sub(r"«(\d{1,2})»",r"\1",text[m.end():m.end()+260])
        start = re.match(r"[^0-9;.!?]{0,135}(?=[0-9])",tail)
        if not start or re.search(r"вручени|выдач[иа] приз|итог|публикац|определения победител|общий срок",start[0],re.I):
            continue
        chunk = clean_times(tail[start.end():])
        chunk = re.split(r"[;!?]|(?<!г)\.\s+(?=[А-Я])",chunk)[0]
        if re.match(r"\d{1,2}(?:[.]\d{1,2}[.]20\d\d|»?\s+(?:"+MONTH+r")|\s*(?:по|до|[—–-]))",chunk,re.I):
            period = dates(chunk[:94])
            if period:
                return period

def registration_dates(text):
    return scoped(text,r"регистраци[ия]\s+(?:кассовых )?чек(?:ов|а)\b|при[её]м[а]? чеков\b|чеки принимаются|чек нужно зарегистрировать|зарегистрируй(?:те)? чек(?:и|\(-и\))? (?:в мобильном приложении|в приложении)")

def purchase_dates(text):
    return scoped(text,r"(?:период|сроки?|срок и время)\s+(?:совершения )?(?:покуп(?:ок|ки)|приобретения (?:продукции|товаров?))|соверш(?:и|айте|ай|ить|ите) (?:разовую )?покупк[уи]|покупки в рамках акции|чеки, подтверждающие покупки, соверш[её]нные|купоны выдаются|покупки, соверш[её]нные в период")

def single(text,pattern):
    found=set()
    for m in re.finditer(pattern+r"\s*[:—–-]?\s*(\d{1,2})(?:\s+("+MONTH+r")\s+|[.](\d{1,2})[.])(20\d{2})",text,re.I):
        try:
            found.add(dt.date(int(m[4]),MONTHS[m[2].lower()] if m[2] else int(m[3]),int(m[1])))
        except ValueError:
            pass
    return next(iter(found)) if len(found)==1 else None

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

RULE_HOSTS = {"prosushi.ru","s.myspar.ru","5ka-media.x5static.net","files.perekrestok.ru","cdn.lentochka.lenta.com","magnit-api-cdn.prod.ya.magnit.ru"}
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
        if p.path.lower().endswith(".pdf") and re.search(r"правил|услови",label,re.I) and not re.search("посещени|персональн|сайтом|политик|лояльности",label,re.I):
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
    opt = CONFIG.get(key,{})
    text = rules_text+" ; "+body
    if not re.search(r"розыгр|выигр|победител|разыгр|\bприз(?:ы|а|ов|ами|ёров)?\b|регистрируй(?:те)? чеки и получай",text,re.I):
        return None
    if re.search(r"прошедшая акция|подвели итоги акции|(?:акция|конкурс) (?:уже )?заверш[её]н[а]?\b",body[:2600],re.I):
        return None
    if key in ("aura","krs","nkz","ufa") and not re.search("розыгр|выигр|грузи чек|регистрируй чек",body,re.I):
        return None
    reg = registration_dates(text)
    purchase = purchase_dates(text)
    entry = scoped(text,r"срок (?:участия|выполнения условий для участия|при[её]ма заявок)|заявки на участие принимаются|публикаци[ия] конкурсных видео|размещени[яе] конкурсных видео|когда нужно зарегистрировать купон\?")
    receipt = bool(reg or re.search(r"(?:регистриру\w*|зарегистрир\w*|сканиру\w*|загруз\w*|грузи\w*|регистраци\w*|при[её]м\w*)\s+(?:кассов\w+ )?чек|чек нужно зарегистрировать",text,re.I))
    if key=='spar' and receipt:
        reg = reg or scoped(body,r"заявки на участие принимаются")
    reg_end = single(body,r"(?:последний день регистрации чеков|регистрация чеков для участия в розыгрыше [—–-] до)")
    if key=="mega" and receipt and entry and "регистрация чеков и купонов" in body.lower():
        reg=entry
    if reg_end and reg and reg_end<reg[1]:
        reg=(reg[0],reg_end)
    # A range directly attached to an invitation or a dated directory listing.
    context = dates(label) or scoped(body,r"период акции:") if key=="pod" else dates(label)
    if not context:
        for m in re.finditer(r"совершай\w* покуп|при покупк|включайтесь|грузи чек|регистрируй\w* чек|акция действует только|участники программы лояльности|стартует масштабный розыгрыш|в один кассовый чек",body,re.I):
            context = dates(body[max(0,m.start()-85):m.start()])
            if context:
                break
    if key in ("pushkino","n1","lotos","fest","dekor","eco","butovo","karo","cg","bekker"):
        # Source-specific phrases next to a purchase or participation window.
        context = scoped(text, {
            "pushkino":"магазинах и отделах ТРЦ",
            "n1":r"сумму от [\d ]+₽", "lotos":"в каждом чеке",
            "fest":"рублей с", "dekor":"совершившие в период|вшие в период",
            "eco":"сроки проведения акции", "butovo":"кв[.] м[?]",
            "karo":"картой лояльности", "cg":"конкурсных видео осуществляется|конкурсных видео в период",
            "bekker":"снегопад подарков[»] от BekkerJoy!"
        }[key]) or context
    if key=="pushkino":
        reg=None
        if context and re.search(r"при[её]м чеков до "+str(context[1].day)+" "+list(MONTHS)[context[1].month-1],body,re.I):
            reg_end=context[1]
    if key=="pod" and context:
        # The order deadline can precede the end of the draw.
        cap=re.search(r"до (\d{1,2}) ("+MONTH+r") включительно заказывай",body,re.I)
        if cap and context[0].year==context[1].year:
            end=dt.date(context[1].year,MONTHS[cap[2].lower()],int(cap[1]))
            if context[0]<=end<=context[1]:
                purchase=(context[0],end)
    period = reg or entry or purchase or context
    if not period or not period[0] <= day <= period[1] or reg_end and reg_end<day:
        return None
    if not reg and not reg_end and purchase and not purchase[0]<=day<=purchase[1]:
        return None
    if entry and not entry[0]<=day<=entry[1]:
        return None
    if reg_end and not reg and reg_end>=period[0]:period=(period[0],reg_end)
    slug = urllib.parse.urlsplit(url).path.rstrip("/").split("/")[-1]
    ident = "auto-" + hashlib.sha256(url.encode()).hexdigest()[:20]
    from html import unescape
    title_match = re.search(r"<title[^>]*>([^<]{2,180})</title>",html,re.I)
    title = " ".join(unescape(title_match[1]).split()) if title_match else ""
    heading=re.search(r"<h1\b[^>]*>(.*?)</h1>",html,re.I|re.S)
    h=" ".join(unescape(re.sub("<[^>]+>"," ",heading[1])).split()) if heading else ""
    official=re.search(r"(?:акции|конкурса)\s+«([^»]{5,100})»",rules_text[:350],re.I)
    if official and key not in ("5ka","sushi","pod","pushkino","element"):
        title=official[1]
    elif h and len(h)>7 and not re.search("главный заголовок|^акции$|^как участвовать",h,re.I) and key not in ("5ka","sushi","pod","pushkino","element"):
        title=h
    if key=="tsum":title=title.replace("ПРИЗОВВ","ПРИЗОВ В").capitalize()
    if not title or title.lower() in ("главная","акции","fix price","акция","новости компании"):
        title=(store+" · "+slug.replace("-"," "))[:110]
    if key=="family" or key=="fuji":
        match=re.search(r"(?:акции|акция) [«]([^»]{5,75})",rules_text[:500] or body[:2500],re.I)
        title=match[1] if match else (store+" · "+body[body.find("Стань участником"):][:78] if "Стань участником" in body else title)
    if title.count("«")>title.count("»"):title+="»"
    row = {"id":ident,"title":title[:120],"store":store,"region":opt.get("region",""),
            "kind":"Чек" if receipt else "Найдена автоматически","zone":opt.get("zone","Europe/Moscow"),"site":url,"source":url,
            "checked":day.isoformat(),"start":period[0].isoformat(),"end":period[1].isoformat(),
            "summary":"Период участия по данным организатора. Проверьте точное время и условия на сайте.",
            "point":"Автоматическое обнаружение; не проверено редактором.","stages":[]}
    if key=="spar" and "чек" in body.lower() and not reg:
        return None
    if opt.get("brand"):row["brand"]=opt["brand"]
    if rules_url:row["rules"]=rules_url
    prize=re.search(r"(?i)главный приз\s*[-–—:]?\s*(?:выиграй )?((?:iPhone|PlayStation|сертификат на|пут[её]вка в|поездка в|[0-9][0-9 ]*₽)[^.!?;]{0,42}?)(?= (?-i:[А-ЯЁ])|[.!?;]|$)",body)
    if prize and len(prize[1])>=9: row["awards"]=prize[1].strip()
    if key=="nado":
        network=re.search(r"действует только в «([^»]+)»",body)
        if network:row["store"]=network[1]
    if purchase:
        row["start"]=min(row["start"],str(purchase[0]))
        row.update(buyStart=str(purchase[0]),buyEnd=str(purchase[1]))
    if reg:
        row.update(regStart=str(reg[0]),regEnd=str(reg[1]))
    elif reg_end:
        row["regEnd"]=str(reg_end)
    if receipt:row["registration"]=url
    if re.search(r"победители|результаты розыгрыш|публикация результат|итоги акции",body,re.I):
        row["results"]=url
    minimum=re.search(r"(?:покупк[аиуе]|чек[аи]?|сумму) (?:от|не менее) (\d[\d ]{0,8})\s*(?:₽|руб)",body,re.I)
    if minimum:row["min"]=minimum[1].replace(" ","")
    draw=single(text,r"(?:итоговый розыгрыш|дата определения победителей|розыгрыш (?:призов )?состоится|дата проведения розыгрыша призов через сервис генератора случайных чисел)")
    deadline = result_deadline(rules_text) or result_deadline(body) or single(text,r"публикация итогов розыгрыша на сайте")
    if deadline and period[0]<=deadline<=period[1]+dt.timedelta(days=180):
        row["results"]=url
        row["stages"]=[{"id":"auto-result","name":"Проверка публикации итогов","draw":"","result":str(deadline)}]
    if draw and period[0]<=draw<=period[1]+dt.timedelta(days=180) and (not deadline or draw<=deadline):
        if not row["stages"]:row["stages"]=[{"id":"auto-result","name":"Розыгрыш","draw":"","result":""}]
        row["stages"][0]["draw"]=str(draw)
    return row

def official_path(url):
    p = urllib.parse.urlsplit(url)
    params=sorted((k,v) for k,v in urllib.parse.parse_qsl(p.query) if not re.match("utm_|yclid|gclid|fbclid|shopcode|erid|ref$",k,re.I))
    return (p.hostname or "").lower().removeprefix("www.") + p.path.rstrip("/") + ("?"+urllib.parse.urlencode(params) if params else "")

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

ERRORS=(OSError,ValueError,LookupError,ET.ParseError,EOFError,subprocess.SubprocessError,http.client.HTTPException,RecursionError)

def structured(data, kind, opt):
    if len(data)>2000000:
        raise ValueError("too large")
    if kind in ("rss","atom"):
        if b"<!" in data.upper().replace(b"<![CDATA[",b"") and re.search(br"<!DOCTYPE|<!ENTITY",data.upper().replace(b"\0",b"")):
            raise ValueError("unsafe feed")
        root=ET.fromstring(data.decode("utf8"))
        for e in root.iter():
            if e.tag.split("}")[-1] in ("item","entry"):
                link=e.find("{*}link")
                if link is not None:
                    yield link.get("href") or link.text or "",e.findtext("{*}title","")
    else:
        obj=json.loads(data)
        for part in opt.get("itemsPath",[]):
            obj=obj[part]
        todo=[obj]
        while todo:
            v=todo.pop()
            if isinstance(v,list):todo.extend(reversed(v[:500]))
            elif isinstance(v,dict):
                link=v.get(opt.get("urlField","url"))
                name=v.get(opt.get("nameField","name"),"")
                if isinstance(link,str) and isinstance(name,str):yield link,name
                for key in ("@graph","itemListElement","item","mainEntity"):
                    if key in v:todo.append(v[key])

def listing(key,url,pattern,opt):
    kind=opt.get("type","html")
    if kind=="page":return [(url,"")]
    if kind=="sitemap":return list(sitemap_candidates(url,pattern))
    if kind=="html":
        raw=fetch_html(url)
        parser=Links()
        parser.feed(raw)
        links=parser.links
        for js in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',raw,re.S|re.I):
            try:links.extend(structured(js,"json",opt))
            except ERRORS:pass
    elif kind in ("rss","atom","api") and opt.get("permission"):
        allowed,delay=permission(url)
        if not allowed:raise ValueError("robots denied")
        links=structured(download(url,delay)[0],kind,opt)
    else:raise ValueError("no permission")
    found={}
    for href,label in links:
        p=urllib.parse.urlsplit(urllib.parse.urljoin(url,href))
        if p.scheme!="https" or p.netloc not in [urllib.parse.urlsplit(url).netloc]+opt.get("hosts",[]) or not re.fullmatch(pattern,p.path):
            continue
        if key in ("fix","lenta","perekrestok","nado") and not re.search("розыгрыш|приз|чек|выигр|подар|стимулирующ|участвовать",label,re.I):continue
        if not re.search(opt.get("match",""),p.path+" "+label,re.I):continue
        if re.search(r"^итоги |подвели итоги",label,re.I):continue
        params=[(k,v) for k,v in urllib.parse.parse_qsl(p.query) if k in opt.get("params",[])]
        clean=urllib.parse.urlunsplit(("https",p.netloc,p.path,urllib.parse.urlencode(sorted(params)),""))
        if official_path(clean)!=official_path(url):
            found.setdefault(clean,label[:320])
        if len(found)>=500:break
    return list(found.items())

def norm(value):
    return re.sub(r"[\W_]+","",value.casefold().replace("ё","е"))

def duplicate(a,b):
    if a.get("rules") and official_path(a["rules"])==official_path(b.get("rules","")):return True
    if official_path(a["site"])==official_path(b["site"]):return True
    title=norm(a.get("title",""))
    if len(title)<9 or title!=norm(b.get("title","")):return False
    if any(norm(a.get(k,""))!=norm(b.get(k,"")) for k in ("brand","store","region")):return False
    return bool(a.get("brand") or a.get("store")) and all(a.get(k)==b.get(k) for k in ("start","end","regEnd","buyEnd"))

def discover(catalog,previous):
    day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
    known={official_path(x[k]) for x in catalog["items"] for k in ("site","source","registration","rules") if x.get(k)}
    old=previous.get("discovery",{})
    prior={official_path(x["site"]):x for x in old.get("items",[]) if still_active(x,str(day)) and official_path(x["site"]) not in known}
    def scan(spec):
        key,store,url,pattern=spec
        opt=CONFIG.get(key,{})
        cursor=old.get("sources",{}).get(key,{}).get("cursor",0)
        info=dict(status="unavailable",cursor=cursor,count=0,checkedAt=stamp())
        fresh=[]
        try:
            links=listing(key,url,pattern,opt)
            if not links:raise ValueError("directory empty")
            links=[(u,l) for u,l in links if official_path(u) not in known]
            n=len(links)
            off=cursor%max(1,n)
            batch=(links[off:]+links[:off])[:min(16,opt.get("limit",16))]
            info.update(candidates=n,scanned=len(batch),cursor=(off+len(batch))%max(1,n),errors=0)
            for link,label in batch:
                try:
                    html=fetch_html(link)
                    rules=opt.get("rules") or rules_pdf_link(html,link)
                    extracted=""
                    if rules:
                        try:
                            if rules.lower().endswith(".pdf"):extracted=read_pdf(rules)
                            else:
                                parser=TextOnly()
                                parser.feed(fetch_html(rules))
                                extracted=" ".join(parser.parts)[:100000]
                        except ERRORS:info["rulesErrors"]=info.get("rulesErrors",0)+1
                    row=card(key,store,link,label,html,day,extracted,rules or "")
                    if row and official_path(rules or "") not in known:
                        fresh.append((row,hashlib.sha256(extracted.encode()).hexdigest() if len(extracted)>400 else None))
                except ERRORS as exc:
                    info["errors"]+=1
                    info["reason"]=error_code(exc)
            if not batch or info["errors"]<len(batch):
                info.update(status="ok")
                info.pop("reason",None)
        except ERRORS as exc:
            info["reason"]=error_code(exc)
        return key,info,fresh
    sources={}
    items=[]
    hashes=set()
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for key,info,fresh in pool.map(scan,DIRECTORIES+SITEMAPS):
            sources[key]=info
            for row,digest in fresh:
                before=prior.get(official_path(row["site"]))
                if before:
                    row["id"]=before["id"]
                    if info.get("rulesErrors") and before.get("regEnd") and not row.get("regEnd"):
                        continue
                if digest and digest in hashes or any(duplicate(row,x) for x in items+catalog["items"]):continue
                if digest:hashes.add(digest)
                items.append(row)
                info["count"]+=1
    cached=0
    for row in prior.values():
        if not any(duplicate(row,x) for x in items+catalog["items"]):
            items.append(row)
            cached+=1
    items.sort(key=lambda x:(x.get("kind")!="Чек",x.get("regEnd") or x["end"],x["id"]))
    cutoff=str(day-dt.timedelta(days=90))
    tracked={x["id"]:x for x in old.get("tracked",[])+old.get("items",[])+items if x.get("results") and x.get("end","")>=cutoff and official_path(x["site"]) not in known}
    return dict(updated=str(day),items=items[:200],sources=sources,cached=cached,tracked=list(tracked.values())[-250:])
