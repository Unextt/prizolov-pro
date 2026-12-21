"""Find public first-order delivery codes in Magnit's official rules index."""
import datetime as dt
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

INDEX = "https://magnit.ru/promo_rules"
RULE_URL = r"https://magnit\.ru/akcii_uslovia_[1-9]\d{0,3}"
MOSCOW = dt.timezone(dt.timedelta(hours=3))
MONTHS = {m:n for n,m in enumerate("января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(),1)}
MONTH = "("+"|".join(MONTHS)+")"
CODE = r"[А-ЯЁA-Z0-9][А-ЯЁA-Z0-9-]{2,19}"


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchor, self.urls = None, {}

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.anchor = (dict(attrs).get("href",""), [])

    def handle_data(self, data):
        if self.anchor:
            self.anchor[1].append(data)

    def handle_endtag(self, tag):
        if tag != "a" or not self.anchor:
            return
        href, label = self.anchor
        self.anchor = None
        text = " ".join(" ".join(label).split())
        if not re.match(r"^(?:Условия|Правила) проведения акции",text,re.I) or not re.search(
            r"скидк\w*(?: [1-9]\d?%)? на первый заказ.{0,100}магнит.{0,80}доставка.{0,75}промокод\w*\s+[«\"]?([А-ЯЁA-Z0-9-]{3,20})",text,re.I):
            return
        u = urlsplit(urljoin(INDEX,href))
        url = u._replace(scheme="https").geturl() if u.scheme in ("http","https") and u.netloc=="magnit.ru" else ""
        if re.fullmatch(RULE_URL,url):
            self.urls.setdefault(url,text)


def stamp(now):
    return now.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")


def parse(text, label):
    text = " ".join(text.split())
    period = re.search(
        rf"(?<!\d)5\.1\. Срок проведения Акции:\s*с\s+(\d{{1,2}}) {MONTH} (20\d\d) г\.? по "
        rf"(\d{{1,2}}) {MONTH} (20\d\d) г\.?\s+(?:включительно\.?\s+)?5\.2\.", text,re.I)
    section = re.search(r"7\.1\.2\. В период, указанный в п\. 5\.1\. Участник должен:\s*(.*?)\s*7\.1\.3\.",text,re.I)
    if not period or not section:
        return None
    rule = re.fullmatch(
        rf"на сайте magnit\.ru или в приложении «Магнит: акции и доставка» оформить заказ (?:первый заказ|впервые) "
        rf"в сервисе на сумму от ([1-9]\d{{2,5}}) рублей[.;]? при оформлении заказа ввести промокод «({CODE})» "
        rf"в поле «Промокод»[.;]? промокод рассчитан на использование Клиентом только при оформлении первого заказа "
        rf"в сервисе[.;]? промокод не действует в магазинах формата «Гипермаркет»[.;]? максимальная сумма скидки по промокоду "
        rf"([1-9]\d{{2,4}}) рублей[.;]?",section[1],re.I)
    profile = {}
    if not rule:
        rule = re.fullmatch(
            rf"в приложении «Магнит: акции и доставка» выбрать доступный формат магазина: Экспресс, Косметик или Мигом "
            rf"и оформить первый заказ на сумму от ([1-9]\d{{2,5}}) рублей[.;]? при оформлении заказа ввести промокод «({CODE})» "
            rf"в поле «Промокод»[.;]? промокод можно использовать только один раз[.;]? промокод действует в магазинах формата "
            rf"«Магнит Мигом», «Магнит Экспресс», «Магнит Косметик»[.;]? максимальная сумма скидки по промокоду "
            rf"([1-9]\d{{2,4}}) рублей[.;]?",section[1],re.I)
        percent = re.search(r"скидка ([1-9]\d?)% на первый заказ",label,re.I)
        heading = re.search(r"Условия проведения акции «[^«»]{0,80}?Скидка ([1-9]\d?)% на первый заказ",text[:2200],re.I)
        if not (rule and percent and heading and percent[1] == heading[1]):
            return None
        profile = {"profile":"app-formats","percent":int(percent[1])}
    if not re.search(r"(?<![\w-])"+re.escape(rule[2])+r"(?![\w-])",label,re.I):
        return None
    if not re.search(r"2\. Форма проведения Открытая Акция\.",text,re.I):
        return None
    try:
        start,end = [dt.date(int(period[i+2]),MONTHS[period[i+1].lower()],int(period[i])) for i in (1,4)]
    except ValueError:
        return None
    if start >= end or (end-start).days > 5*366:
        return None
    return {"kind":"magnit-first","code":rule[2].upper(),"basket":int(rule[1]),"cap":int(rule[3]),
            "startAt":stamp(dt.datetime.combine(start,dt.time.min,MOSCOW)),
            "endAt":stamp(dt.datetime.combine(end,dt.time(23,59,59),MOSCOW)),**profile}


def collect(previous, read, text_class, now):
    when=stamp(now)
    status,html=read(INDEX)
    links=Links()
    if status=="ok":
        links.feed(html)
        if not links.urls:
            status="review"
    saved={r["url"]:r for r in previous if isinstance(r,dict) and isinstance(r.get("url"),str) and re.fullmatch(RULE_URL,r["url"])}
    entries=[]
    active_urls=list(links.urls)[:6] if status=="ok" else list(saved)[:6] if status in ("blocked","unavailable") else []
    for url in active_urls:
        state,html=read(url) if status=="ok" else (status,"")
        row={"url":url,"status":state,"checkedAt":when}
        if state=="ok":
            p=text_class()
            p.feed(html)
            facts=parse(" ".join(p.parts),links.urls[url])
            if not facts:
                row["status"]="review"
            elif facts["endAt"]<when:
                row["status"]="closed"
            else:
                row.update(verifiedAt=when,facts=facts)
        elif state in ("blocked","unavailable"):
            old=saved.get(url,{})
            if old.get("verifiedAt") and old.get("facts",{}).get("endAt","")>=when:
                row.update(verifiedAt=old["verifiedAt"],facts=old["facts"])
        entries.append(row)
    return status,entries
