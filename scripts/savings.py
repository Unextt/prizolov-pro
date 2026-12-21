"""Public fixed-price coupon rules, separate from contest discovery and user accounts."""
import datetime as dt
import html.parser
import http.client
import re
from urllib.error import HTTPError
from urllib.parse import urljoin
from da_savings import collect_da
from vv_bulk_savings import collect_vv_bulk
from magnit_delivery import collect as collect_magnit_delivery
from chibbis_savings import collect as collect_chibbis

INDEX = "https://fix-price.com/rules"
DOC = (
    r"https://fix-price\.com/doc/pravila-provedeniya-akcii-promokod-edadil-na-"
    r"([1-9]\d{1,3})-rublei-s-(\d{8})-po-(\d{8})"
)
MAGNIT_INDEX = "https://magnit.ru/promo-catalog"
VV_PROMOS = "https://vkusvill.ru/promocodes/"
METRO_PROMOS = "https://online.metro-cc.ru/promo/promocode/"
# Explicit non-financial, non-age-restricted categories; other links are never fetched.
MAGNIT_CATEGORIES = {"detskie-igrushki":"Детские игрушки"}
MAGNIT_DOC = r"https://magnit\.ru/promo-product/([1-9]\d{4,10})-(detskie-igrushki)\?shopCode=[1-9]\d{3,10}"
PILOT = [
    f"https://fix-price.com/doc/pravila-provedeniya-akcii-promokod-edadil-na-{n}-rublei-s-01122026-po-31032027"
    for n in (300,400)
]
MOSCOW = dt.timezone(dt.timedelta(hours=3))
MAX_DOCS = 6


class CouponLinks(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            value = urljoin(INDEX, href)
            if re.fullmatch(DOC,value):
                self.urls.add(value)


def stamp(now):
    return now.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")


def parse_coupon(text, url):
    allowed = re.fullmatch(DOC,url)
    if not allowed:
        return None
    text = " ".join(text.split())
    start = re.search(r"Правила проведения акции «Промокод ([A-Z0-9-]+) на ([1-9]\d{1,3}) рублей на заказ от ([1-9]\d{1,5}) рублей»",text,re.I)
    if not start:
        return None
    # Inspect only the actual offer terms, not mixed site navigation. The link,
    # code, monetary values and periods must agree across the official clauses.
    active = text[start.start():].split("© Fix Price",1)[0]
    code, discount, basket = start.groups()
    if code != "E-FIX"+discount or discount != allowed[1] or int(discount) >= int(basket):
        return None
    if re.search(r"розыгрыш|победител|случайным образом|индивидуальный промокод",active,re.I):
        return None
    required = [
        rf"предоставляется Скидка, равная номиналу Промокода [–—-] {discount} руб",
        rf"Наименование Промокода Акции [–—-] {code}",
        rf"скидки в размере {discount} руб\..{{0,290}}сумму от {basket} рублей",
        rf"минимальная стоимость товаров.{{0,90}}не менее {basket} рублей",
        r"мобильном приложении Fix Price",
        r"Доставка курьером до двери.{0,80}Пункт выдачи заказов.{0,80}Самовывоз из магазина",
        r"Применение Промокода на кассе розничного магазина «Fix Price» недоступно",
        r"Промокод можно активировать только один раз",
        r"хоть один товар из алкогольной продукции",
        r"не суммируется с акционными предложениями Программы лояльности",
        r"на стоимость доставки не распространяется",
        r"досрочно прекратить действие Промокода",
        r"Скидка распределяется пропорционально",
        r"номинал Скидки снижается",
    ]
    if any(not re.search(p,active,re.I) for p in required):
        return None
    final = re.search(r"итоговая сумма заказа \(после окончания сборки заказа\) меньше ([1-9]\d{1,5}) рублей",active,re.I)
    period = re.search(
        r"Срок проведения Акции:\s*(\d{2})[.:](\d{2}) часов (\d{2}\.\d{2}\.\d{4})\s*[-–—]\s*"
        r"(\d{2})[.:](\d{2}) часов (\d{2}\.\d{2}\.\d{4}) по московскому времени",active,re.I
    )
    if not final or not period or period[3].replace(".","")!=allowed[2] or period[6].replace(".","")!=allowed[3]:
        return None
    if int(final[1])>int(basket):
        return None
    try:
        first,last=(dt.datetime.strptime(f"{period[i]} {period[i-2]}:{period[i-1]}", "%d.%m.%Y %H:%M").replace(tzinfo=MOSCOW) for i in (3,6))
    except ValueError:
        return None
    if not first < last or (last-first).days>366:
        return None
    return {"kind":"coupon","code":code,"discount":int(discount),"basket":int(basket),"minimumFinal":int(final[1]),
            "startAt":stamp(first),"endAt":stamp(last+dt.timedelta(seconds=59))}


def parse_magnit(text,url):
    allowed=re.fullmatch(MAGNIT_DOC,url)
    if not allowed:
        return None
    from discover import dates
    product=MAGNIT_CATEGORIES[allowed[2]]
    text=" ".join(text.split())
    head=re.search(r"Скидка на категорию\s+"+re.escape(product)+r"\s+[-−–]\s*([1-9]\d?)%\s+Описание\s+",text,re.I)
    if not head:
        return None
    body=re.split(r"Рекомендуем|Приложение Магнит|©",text[head.end():],maxsplit=1)[0]
    if re.search(r"розыгрыш|победител|кредит|подписк|Магнит Пэй|за перв",body,re.I):
        return None
    flags=(
        r"при предъявлении на кассе карты Магнит Плюс",
        r"акция действует во всех магазинах Магнит Семейный и Магнит Экстра",
        r"не суммируется с другими скидками",
        r"кроме акций «1\+1», «2\+1» и акции «Скидка на набор от 2 штук и более»",
    )
    if any(not re.search(f,body,re.I) for f in flags):
        return None
    valid=re.search(r"Акция действует (с [^.]{6,130})(?=\.|$)",body,re.I)
    window=dates(valid[1]) if valid else None
    if not window or (window[1]-window[0]).days>31:
        return None
    first=dt.datetime.combine(window[0],dt.time.min,MOSCOW)
    end=dt.datetime.combine(window[1],dt.time(23,59,59),MOSCOW)
    return {"kind":"discount","category":product,"percent":int(head[1]),"startAt":stamp(first),"endAt":stamp(end)}


def parse_vv(text):
    # This format is one public coupon, not a list of account-specific codes.
    text=" ".join(text.split())
    banner=re.search(r"Промокоды ВкусВилл Воспользуйтесь промокодом на свой первый заказ (.{10,200}?) Как и где ввести промокод",text,re.I)
    if not banner:
        return None
    match=re.fullmatch(r"[-−–]([1-9]\d{1,3})\s*₽ на первый заказ от ([1-9]\d{2,5})\s*₽ ([А-Яа-яЁёA-Za-z0-9-]{3,20}) \3 Промокод скопирован",banner[1])
    guidance=text[banner.end():].split("Как покупать выгодно",1)[0]
    if (not match or int(match[1])>=int(match[2]) or len(guidance)>650 or
        not re.search(r"Делаете заказ своей первой доставки и вводите промокод при ее оформлении",guidance,re.I) or
        re.search(r"розыгрыш|не действует|заверш[её]н|персональн|индивидуальн|кредит|рассрочк|купите алкоголь|\b(?:до|по|с) \d{1,2}[. ]",guidance,re.I)):
        return None
    return {"kind":"vv-first","discount":int(match[1]),"basket":int(match[2]),"code":match[3]}


def parse_metro(text):
    """The public HAPPY coupon only, not range, city or game-derived offers."""
    text=" ".join(text.split())
    head=re.search(r"Промокод «HAPPY» предоставляет скидку ([1-9]\d?)% на первый заказ",text,re.I)
    if not head or len(re.findall(r"Промокод «HAPPY» предоставляет",text,re.I))!=1:
        return None
    terms=re.split(r"ДРУЖИМ\s+Промокод",text[head.start():],maxsplit=1,flags=re.I)[0]
    if (len(terms)>1150 or re.search(
        r"розыгрыш|повторный заказ|персональн|промокод недействителен|акция (?:уже )?заверш|"
        r"(?:до|по|с)\s+\d{1,2}\.\d{1,2}|праздничные дни|только в (?:городе|москве)",terms,re.I)):
        return None
    cap=re.search(r"Максимальный размер скидки на заказ [–—-] ([1-9][\d ]{2,7}) рублей",terms,re.I)
    must=(
        r"на сайте online\.metro-cc\.ru или в мобильном приложении METRO \(18\+\) только для новых клиентов",
        r"Минимальная сумма заказа зависит от региона и может отличаться",
        r"Предложение не действует при покупке в ТЦ METRO и при самовывозе",
        r"Не распространяется на алкогольную продукцию, на б/а продукцию \(б/а пиво, б/а вино\), "
        r"на пиротехнические изделия, а также на товары с отметкой «финальная цена»",
        r"Промокод не суммируется с текущими акциями и скидками",
        r"вправе досрочно изменить условия или завершить проведение акции",
    )
    if not cap or any(not re.search(pattern,terms,re.I) for pattern in must):
        return None
    return {"kind":"metro-first","code":"HAPPY","percent":int(head[1]),"cap":int(cap[1].replace(" ",""))}


class CategoryLinks(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls={}
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag=="a" and href:
            url=urljoin(MAGNIT_INDEX,href)
            match=re.fullmatch(MAGNIT_DOC,url)
            if match:
                self.urls.setdefault(match[1],url)


def collect(previous, permission, download, text_class, now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    when=stamp(now)
    previous=previous if isinstance(previous,dict) else {}
    standalone={"vv":(VV_PROMOS,parse_vv),"metro":(METRO_PROMOS,parse_metro)}
    allowed_urls={url for url,_ in standalone.values()}
    saved={x["url"]:x for x in previous.get("entries",[]) if isinstance(x,dict) and isinstance(x.get("url"),str) and (x["url"] in allowed_urls or re.fullmatch(DOC,x["url"]) or re.fullmatch(MAGNIT_DOC,x["url"]))}
    def read(url):
        try:
            allowed,delay=permission(url)
            if not allowed:
                return "blocked",""
            raw,mime,charset=download(url,delay)
            if mime not in ("text/html","application/xhtml+xml"):
                return "review",""
            return "ok",raw.decode(charset or "utf-8",errors="replace")
        except HTTPError as error:
            return {401:"blocked",403:"blocked",404:"closed",410:"closed"}.get(error.code,"unavailable"),""
        except (OSError,ValueError,EOFError,LookupError,http.client.HTTPException):
            return "unavailable",""
    status,directory=read(INDEX)
    links=CouponLinks()
    if directory:
        links.feed(directory)
    # Check newly announced documents first; retain known active URLs and
    # editorial pilots, subject to the same network permission and cap.
    candidates=sorted(links.urls, key=lambda u: re.fullmatch(DOC,u)[3][4:]+re.fullmatch(DOC,u)[3][2:4]+re.fullmatch(DOC,u)[3][:2],reverse=True)
    candidates=list(dict.fromkeys(PILOT+candidates+[url for url in saved if re.fullmatch(DOC,url)]))[:MAX_DOCS]
    magnit_status,mag_catalog=read(MAGNIT_INDEX)
    category=CategoryLinks()
    if mag_catalog:
        category.feed(mag_catalog)
    categories=list(dict.fromkeys([*category.urls.values(),*(url for url in saved if re.fullmatch(MAGNIT_DOC,url))]))[:3]
    entries=[]
    standalone_status={}
    for source,(url,parse) in standalone.items():
        state,content=read(url)
        facts=None
        if state=="ok":
            parser=text_class()
            parser.feed(content)
            facts=parse(" ".join(parser.parts))
            if not facts:
                state="review"
        standalone_status[source]=state
        row={"url":url,"status":state,"checkedAt":when}
        if facts:
            row.update(facts=facts,verifiedAt=when)
        elif state in ("blocked","unavailable") and saved.get(url,{}).get("facts") and saved[url].get("verifiedAt"):
            row.update(facts=saved[url]["facts"],verifiedAt=saved[url]["verifiedAt"])
        entries.append(row)
    for url in candidates+categories:
        mag=re.fullmatch(MAGNIT_DOC,url)
        source_state=magnit_status if mag else status
        state,html=read(url) if source_state!="blocked" else ("blocked","")
        previous_row=saved.get(url,{})
        if state=="ok":
            parser=text_class()
            parser.feed(html)
            facts=(parse_magnit if mag else parse_coupon)(" ".join(parser.parts),url)
            if not facts:
                state="review"
            elif facts["endAt"]<when:
                state="closed"
            else:
                entries.append({"url":url,"status":"ok","checkedAt":when,"verifiedAt":when,"facts":facts})
                continue
        row={"url":url,"status":state,"checkedAt":when}
        if state in ("unavailable","blocked") and previous_row.get("facts") and previous_row.get("verifiedAt"):
            row.update(facts=previous_row["facts"],verifiedAt=previous_row["verifiedAt"])
        entries.append(row)
    da=collect_da(previous.get("da"),read,now)
    vv_bulk=collect_vv_bulk(previous.get("vvBulk"),read,now)
    magnit_delivery,coupons=collect_magnit_delivery(previous.get("entries",[]),read,text_class,now)
    chibbis=collect_chibbis(read,now)
    entries.extend(coupons)
    sources={"fix":status,"magnit":magnit_status,**standalone_status,"da":da["status"],"vvBulk":vv_bulk["status"],"magnitDelivery":magnit_delivery,"chibbis":chibbis["status"]}
    overall="ok" if "ok" in sources.values() else "blocked" if all(x=="blocked" for x in sources.values()) else "unavailable"
    return {"status":overall,"checkedAt":when,"sources":sources,"entries":entries,"da":da,"vvBulk":vv_bulk,"chibbis":chibbis}
