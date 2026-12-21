"""Restaurant deals for Kotelniki. Verify locality, an active listing and exact public terms."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import http.client
import re
from urllib.error import HTTPError
from urllib.parse import urljoin

SET = "https://kotelniki.setsushi.ru"
PATI = "https://sushipati.ru"
UP = "https://upsushi.ru/kotelniki/landing"
UP_PROMOS = UP+"/promotions"
UP_ZONE = UP+"/rest"
DELUXE = "https://deluxe.pizza"
DELUXE_INDEX = DELUXE+"/actions"
DELUXE_ZONE = DELUXE+"/about"
DELUXE_SECOND = DELUXE+"/action/skidka-40"
PIROG = "https://pirogi-osetinskie.ru"
PIROG_ZONE = PIROG+"/osetinskie-pirogi-kotelniki/"
PIROG_RULES = PIROG+"/akczii/"
NIYAMA = "https://niyama.ru"
NIYAMA_PICKUP = NIYAMA+"/about/bonus-program/"
NIYAMA_BRANCH = NIYAMA+"/restaurants/lyubertsy/"
NIYAMA_ORDER = NIYAMA+"/delivery/"
NIYAMA_PROMOS = NIYAMA+"/promos/"
NIYAMA_FIRST = NIYAMA_PROMOS+"20_na_pervyy_zakaz_cherez_mobilnoe_prilozhenie/"

SAD = "https://beliysad.com"
SAD_DELIVERY = SAD+"/aktsii/besplatnaya-dostavka-edy-"
SAD_BIRTHDAY = SAD+"/aktsii/skidka-v-den-rozhdeniya"
SAD_ORDER = SAD+"/delivery"

INDEX = {"niyama":NIYAMA_PICKUP,"niyamaDelivery":NIYAMA_PROMOS,"beliysad":SAD+"/","setsushi": SET+"/promos", "sushipati": PATI+"/actions",
         "upsushi": UP_PROMOS, "deluxe": DELUXE_INDEX, "pirogi":PIROG_ZONE}
SET_ZONE = SET+"/delivery"
RULES = {
    NIYAMA_PICKUP:("niyama","niyama-pickup"),
    NIYAMA_FIRST:("niyamaDelivery","niyama-first"),
    SAD_DELIVERY:("beliysad","sad-delivery"),
    SAD_BIRTHDAY:("beliysad","sad-birthday"),
    SET+"/promos/16":("setsushi","first-gift"),
    SET+"/promos/31":("setsushi","pickup-gift"),
    SET+"/promos/51":("setsushi","happy-hours"),
    PATI+"/actions/4328":("sushipati","delivery-gift"),
    PATI+"/actions/3741":("sushipati","pati-hours"),
    UP_PROMOS:("upsushi","up-birthday"),
    DELUXE_SECOND:("deluxe","deluxe-second"),
    PIROG_RULES:("pirogi","pirogi-bundle"),
}
MAX_TIMEOUTS = (OSError,ValueError,LookupError,EOFError,http.client.HTTPException)


class PublicPage(HTMLParser):
    def __init__(self,url):
        super().__init__(convert_charrefs=True)
        self.url=url
        self.in_title=False
        self.title_parts=[]
        self.links=set()
    def handle_starttag(self, tag, attrs):
        if tag=="title":
            self.in_title=True
        if tag=="a":
            href=dict(attrs).get("href")
            if href:
                ref=urljoin(self.url,href)
                if ref in RULES:
                    self.links.add(ref)
    def handle_endtag(self, tag):
        if tag=="title":
            self.in_title=False
    def handle_data(self,data):
        if self.in_title:
            self.title_parts.append(data.strip())


def compact(s):
    return " ".join(s.replace("\ufe0f","").replace("\u20e3","").replace("ё","е").split())


def excludes(s):
    # Unclear expiry, private targeting, a different geographic scope, or random
    # outcomes do not become live offers. No date is inferred from build timestamps.
    return bool(re.search(
        r"розыгрыш|победител|случайным образом|акция (?:уже )?заверш|не действует в котельник|"
        r"скидка (?:только )?на алкоголь|(?:пиво|вино|водка|шампанское) в подарок|кредит|рассрочк|"
        r"персональн\w+ (?:предложение|промокод|скидка)|"
        r"\b(?:до|по|с)\s+\d{1,2}(?:[.]\d{1,2}(?:[.]|\b)|\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря))",
        s,re.I
    ))


def amount(value):
    return int(re.sub(r"\s","",value))


def set_local(zone):
    zone=compact(zone)
    return bool(re.search(r"доставка и оплата в котельниках",zone,re.I) and re.search(r"адреса самовывоза",zone,re.I))


def pati_local(title):
    return bool(re.search(r"доставка.{0,60}\bкотельники\b",compact(title),re.I))


def up_local(page, body):
    return (bool(re.search(r"Адреса ресторанов UP SUSHI в Котельниках", " ".join(page.title_parts), re.I))
            and bool(re.search(r"Сосновая,?\s+1к4", compact(body), re.I))
            and bool(re.search(r"просторным залом|посадочные столики", compact(body), re.I)))


def parse_pati_hours(body):
    primary=re.search(r"в будние дни с (\d\d:\d\d) до (\d\d:\d\d), вы получаете скидку ([1-9]\d?)%",body,re.I)
    if not primary:
        return None
    rule=body[primary.start():].split("Вернуться назад",1)[0]
    if len(rule)>1600 or excludes(rule) or len(set(re.findall(r"\b([1-9]\d?)%",rule)))!=1:
        return None
    times=re.findall(r"с (\d\d:\d\d) до (\d\d:\d\d)",rule)
    if len(set(times))!=1 or primary[1]>=primary[2] or any(not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in primary.groups()[:2]):
        return None
    constraints=(
        r"акция не действует в праздничные дни",
        r"не суммируется с другими акциями, подарками и спецпредложениями",
        r"не распространяются на сеты \(наборы\), роллы\s*,\s*суши\s*,\s*соусы и напитки",
        r"действуют при заказе через сайт, по телефону, через мобильное приложение",
        r"при заказе через сторонние сервисы указанные акции не действуют",
    )
    if any(not re.search(x,rule,re.I) for x in constraints):
        return None
    # Official listing confirms delivery locality, but its venue is in Lyubertsy.
    return [{"type":"pati-hours","mode":"delivery","percent":int(primary[3]),"from":primary[1],"until":primary[2]}]


def parse_up(body):
    heading=re.search(r"СКИДКА В ДЕНЬ РОЖДЕНИЯ",body,re.I)
    if not heading:
        return None
    rule=re.split(r"КАК УЗНАТЬ О СЕКРЕТНЫХ АКЦИЯХ",body[heading.start():],maxsplit=1,flags=re.I)[0]
    if len(rule)>1450 or excludes(rule) or len(set(re.findall(r"\b([1-9]\d?)%",rule)))!=1:
        return None
    window=re.search(r"Скидка предоставляется (\d{1,2}) дней до дня рождения, и в течение (\d{1,2}) дней после дня рождения",rule,re.I)
    promo=re.search(r"Скидка ([1-9]\d?)% действует только на заказы от ([1-9][\d ]{2,6})\s*(?:р(?:ублей|уб\.)?|₽)(?=\s|[.!]|$)",rule,re.I)
    constraints=(
        r"озвучьте администратору в ресторане",
        r"скидка сработает автоматически после заполнения даты рождения",
        r"предоставить документ удостоверяющий личность",
        r"дата рождения указывается только 1 раз",
        r"исправление невозможно",
        r"не суммируется с другими акциями и промокодами",
    )
    if not window or not promo or any(not re.search(x,rule,re.I) for x in constraints):
        return None
    return [{"type":"up-birthday","mode":"venue","percent":int(promo[1]),"min":amount(promo[2]),
             "before":int(window[1]),"after":int(window[2])}]


def deluxe_local(body):
    text=compact(body)
    return bool(re.search(r"Пицца «Делюкс»", text, re.I) and re.search(
        r"районы для доставки \(города:[^)]*\bКотельники\b",text,re.I))


def pirogi_local(page,body):
    return (bool(re.search(r"Осетинские пироги Котельники", " ".join(page.title_parts), re.I))
            and bool(re.search(r"с доставкой в район м\. Котельники в пекарне",compact(body),re.I)))


def pirogi_amount(body,local=False):
    text=compact(body)
    text=text.split("В корзину",1)[0] if local else text.split("Наши контакты:",1)[0]
    recipe=r"Получите сладкий пирог" if local else r"Получите пирог с капустой или яблоком"
    candidates=re.findall(recipe+r" в подарок[!* ]{1,7}\s*При покупке ([2-9]|1\d) пирогов",text,re.I)
    if not candidates or len(set(candidates))!=1 or excludes(text) or not re.search(r"Скидки и акции не суммируются",text,re.I):
        return None
    return int(candidates[0])


def parse_deluxe(body):
    title=re.search(r"Скидка ([1-9]\d?)% на вторую пиццу (\d{2}) см\s+(\d{3,8})\s+Пицца",body,re.I)
    if not title:
        return None
    rules=body[title.start():].split("Применить Меню",1)[0]
    if len(rules)>1000 or excludes(rules) or re.search(r"только (?:на )?(?:доставку|самовывоз)",rules,re.I):
        return None
    facts=dict(percent=int(title[1]),size=int(title[2]),code=title[3])
    requirements=(
        r"С воскресенья по четверг",
        r"добавьте любые две и более пиццы в корзину \(одна из них должна быть "+title[2]+r" см\)",
        r"примените промокод "+title[3]+r"\b",
        r"скидка "+title[1]+r"% на вторую пиццу "+title[2]+r" см Ваша",
        r"Пиццы XXL в акции не участвуют",
        r"Действует через сайт и мобильное приложение, не суммируется с другими акциями",
        r"Скидка действует на одну пиццу "+title[2]+r" см в заказе, не действует на половинки пицц",
    )
    if any(not re.search(x,rules,re.I) for x in requirements):
        return None
    # Online ordering is confirmed; the promo does not say pickup or delivery.
    return [{"type":"deluxe-second","mode":"unknown","quantity":2,**facts}]


def niyama_local(page,body):
    place=compact(body)
    return bool(re.search(r"Нияма в Люберцах"," ".join(page.title_parts),re.I)
                and re.search(r"Люберцы, Новорязанское шоссе, 7(?:\s|$)",place,re.I)
                and re.search(r"метро Котельники.{0,100}пешком",place,re.I)
                and not re.search(r"ресторан (?:временно |навсегда )?закрыт",place,re.I))


def niyama_pickup(body):
    matches=re.findall(r"Скидка ([1-9]\d?)% на самовывоз Постоянная скидка ([1-9]\d?)% при заказе самовывоза(?= Скидка |\s*$)",body,re.I)
    pairs=set(matches) # desktop/mobile may repeat the exact same copy
    if len(pairs)!=1 or matches[0][0]!=matches[0][1]:
        return None
    return [{"type":"niyama-pickup","mode":"pickup","percent":int(matches[0][0])}]


def sad_local(body):
    return bool(re.search(r"м\. Котельники, микрорайон Белая Дача д\.\s*2(?:\s|$)",compact(body),re.I)
                and not re.search(r"ресторан (?:временно |навсегда )?закрыт",body,re.I))


def parse_sad(body, template):
    body=re.sub(r"\bС кидку\b","Скидку",body)
    block=re.search(r"\b(?:Бесплатная доставка еды|Скидка в день рождения) (?:\d{2}\.\d{2}\.20\d{2}) (.{10,520}?) Ресторан Белый сад -",body,re.I)
    if not block or excludes(block[1]) or re.search(r"только на банкеты|доставка не осуществляется",block[1],re.I):
        return None
    if template=="sad-birthday":
        m=re.fullmatch(r"Скидка ([1-9]\d?)% в ресторане Белый сад, имениннику ко дню рождения! Скидка распространяется на компанию до (\d{1,2}) человек\.",block[1],re.I)
        return [{"type":template,"mode":"venue","percent":int(m[1]),"maxPeople":int(m[2])}] if m and 1<=int(m[2])<=30 else None
    m=re.fullmatch(
        r"Бесплатная доставка еды по районам: ([А-Яа-яЕе, ]+)\. Скидку на доставку от ([\d ]{3,8}) руб\. составляет ([1-9]\d?)%",
        block[1],re.I)
    if not m or "котельники" not in {x.strip().casefold() for x in m[1].split(",")}:
        return None
    minimum=amount(m[2])
    return [{"type":template,"mode":"delivery","percent":int(m[3]),"min":minimum}] if 1<=minimum<=50000 else None


def niyama_first(body):
    header = re.search(r"Скидка ([1-9]\d?)% на ваш первый заказ в мобильном приложении по промокоду ([А-ЯA-Z0-9-]{3,20})!",body,re.I)
    if not header:
        return None
    rule=body[header.start():].split("Применить промокод",1)[0]
    steps=re.findall(r"Введите в корзине промокод ([А-ЯA-Z0-9-]{3,20})",rule,re.I)
    if (len(rule)>1400 or excludes(rule) or [c.upper() for c in steps]!=[header[2].upper()]
        or "Применить промокод" not in body[header.end():]
        or not re.search(r"не суммируется между собой, а также с другими скидками и спецпредложениями",rule,re.I)
        or not re.search(r"Распространяется только на первый заказ из мобильного приложения",rule,re.I)
        or re.search(r"заказ от \d|не менее \d|(?:только|не действует при) на самовывоз",rule,re.I)):
        return None
    return [{"type":"niyama-first","mode":"delivery","percent":int(header[1]),"code":header[2].upper()}]


def niyama_delivery_confirmed(body,f):
    offer=re.findall(r"([1-9]\d?)% скидка на заказы доставки по промокоду ([А-ЯA-Z0-9-]{3,20})",compact(body),re.I)
    return {(int(percent),code.upper()) for percent,code in offer}=={(f["percent"],f["code"])}


def parse(url, body):
    body=compact(body)
    template=RULES.get(url,("",None))[1]
    if not template:
        return None
    if template in ("sad-delivery","sad-birthday"):
        return parse_sad(body,template)
    if template=="niyama-first":
        return niyama_first(body)
    if template=="niyama-pickup":
        return niyama_pickup(body)
    if template=="deluxe-second":
        return parse_deluxe(body)
    if template=="pirogi-bundle":
        quantity=pirogi_amount(body)
        return [{"type":template,"mode":"delivery","quantity":quantity}] if quantity else None
    if template=="pati-hours":
        return parse_pati_hours(body)
    if template=="up-birthday":
        return parse_up(body)
    if template=="first-gift":
        gift=re.search(r"Ролл Филадельфия в подарок для новых пользователей приложения",body,re.I)
        if not gift:
            return None
        offer=body[gift.start():].split("Акции Покупателям",1)[0]
        code=re.search(r"промокод «(\d{3,6})»",offer,re.I)
        minimum=re.search(r"при заказе от ([\d ]{3,8}) рублей",offer,re.I)
        terms=(
            r"действует только на первый заказ в приложении",
            r"действует только 1 раз на номер телефона",
            r"не суммируется с другими промокодами",
            r"гарниры к роллу не идут",
        )
        if not code or not minimum or excludes(offer) or any(not re.search(x,offer,re.I) for x in terms):
            return None
        # The rules do not say whether delivery or pickup is eligible.
        return [{"type":template,"mode":"unknown","min":amount(minimum[1]),"code":code[1]}]
    if template=="pickup-gift":
        offer=re.search(r"Дарим Калифорнию в подарок за самовывоз при заказе от ([\d ]{3,8})\s*₽",body,re.I)
        code=re.search(r"Укажите промо-код при оформлении заказа\s+(\d{3,6})\s+скопировать",body,re.I)
        conditions=(
            r"промокод применяется только на сайте или приложении",
            r"промокод действует только на самовывоз",
            r"не суммируется с другими промокодами",
            r"к подарочному роллу не идет",
        )
        if not offer or not code:
            return None
        offer_body=body[offer.start():].split("Акции Покупателям",1)[0]
        if excludes(offer_body) or any(not re.search(x,offer_body,re.I) for x in conditions):
            return None
        return [{"type":template,"mode":"pickup","min":amount(offer[1]),"code":code[1]}]
    if template=="happy-hours":
        text=re.search(r"Скидка на доставку или самовывоз.{0,900}?Не суммируется с другими акциями",body,re.I)
        if not text or excludes(text[0]):
            return None
        cutoff=re.search(r"Время:\s*с (\d\d:\d\d) до (\d\d:\d\d)",text[0],re.I)
        if not cutoff or not re.search(r"Действует:\s*Понедельник\s*[-–—]\s*Четверг",text[0],re.I):
            return None
        if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",t) for t in cutoff.groups()) or cutoff[1]>=cutoff[2]:
            return None
        if any(not re.search(f,text[0],re.I) for f in (
            r"Действует только в приложении",
            r"Действует на категории:\s*Роллы,\s*Запеченные роллы,\s*Суши",
            r"Не действует на предзаказы после "+re.escape(cutoff[2]),
        )):
            return None
        offers=[]
        for mode,word in (("delivery","доставку"),("pickup","самовывоз")):
            m=re.findall(r"промокод (\d{3,6})\s*[-–—]\s*действует скидка на "+word+r" ([1-9]\d?)%",text[0],re.I)
            if len(m)!=1:
                return None
            code,percent=m[0]
            offers.append({"type":template,"mode":mode,"percent":int(percent),"code":code,"from":cutoff[1],"until":cutoff[2]})
        return offers
    title=re.search(r"пиццу [«\"]Маргарита[»\"] в подарок при заказе от ([\d ]{3,8}) рублей через приложение «Суши Пати» по промокоду ([А-ЯA-Z0-9-]{3,20})",body,re.I)
    if not title:
        return None
    offer=body[title.start():].split("Вернуться назад",1)[0]
    min_step=re.search(r"заказ суммой не менее ([\d ]{3,8}) рублей",offer,re.I)
    code_step=re.search(r"Ввести промокод «([А-ЯA-Z0-9-]{3,20})»",offer,re.I)
    needed=(
        r"действует в любой день недели",
        r"только на заказы с доставкой, сделанные через приложение",
        r"получить подарок можно один раз",
        r"не суммируется с другими акциями",
    )
    if not min_step or not code_step or amount(title[1])!=amount(min_step[1]) or title[2].casefold()!=code_step[1].casefold():
        return None
    if excludes(offer) or any(not re.search(f,offer,re.I) for f in needed):
        return None
    return [{"type":template,"mode":"delivery","min":amount(title[1]),"code":title[2].upper()}]


def collect(previous,permission,download,text_class,now=None):
    from savings import stamp
    when=stamp(now or datetime.now(timezone.utc))
    old=previous if isinstance(previous,dict) else {}
    past={r["url"]:r for r in old.get("entries",[]) if isinstance(r,dict) and isinstance(r.get("url"),str) and r["url"] in RULES}
    sources,entries={},[]

    def read(url):
        try:
            allowed,delay=permission(url)
            if not allowed:
                return "blocked",None,None
            data,mime,charset=download(url,delay)
            if mime not in ("text/html","application/xhtml+xml"):
                return "review",None,None
            html=data.decode(charset or "utf-8",errors="replace")
            page=PublicPage(url)
            page.feed(html)
            parser=text_class()
            parser.feed(html)
            return "ok",page," ".join(parser.parts)
        except HTTPError as error:
            return {401:"blocked",403:"blocked",404:"closed",410:"closed"}.get(error.code,"unavailable"),None,None
        except MAX_TIMEOUTS:
            return "unavailable",None,None

    for name,url in INDEX.items():
        state,page,body=read(url)
        source_rules=[doc for doc in RULES if RULES[doc][0]==name]
        inline=name in ("upsushi","niyama")
        if state=="ok":
            if name=="niyama":
                scope,zone,place=read(NIYAMA_BRANCH)
                if scope!="ok" or not niyama_local(zone,place):
                    state=scope if scope!="ok" else "review"
                else:
                    order,_,order_body=read(NIYAMA_ORDER)
                    offer=parse(NIYAMA_PICKUP,body)
                    if order!="ok":
                        state=order
                    elif not offer or not re.search(
                        rf"Самовывоз со скидкой {offer[0]['percent']}% Выберите удобный ресторан и сделайте заказ «самовывоз»",
                        compact(order_body),re.I
                    ):
                        state="review"
            elif inline:
                scope,zone,place=read(UP_ZONE)
                if scope!="ok" or not up_local(zone,place):
                    state=scope if scope!="ok" else "review"
            elif name=="niyamaDelivery":
                if not re.search(r"(?<![\d-])[1-9]\d?% на первый заказ через мобильное приложение!",compact(body),re.I):
                    state="review"
            elif not set(source_rules)&page.links:
                state="review"
            elif name=="beliysad" and not sad_local(body):
                state="review"
            elif name=="setsushi":
                scope,_,place=read(SET_ZONE)
                if scope!="ok" or not set_local(place):
                    state=scope if scope!="ok" else "review"
            elif name=="sushipati" and not pati_local(" ".join(page.title_parts)):
                state="review"
            elif name=="deluxe":
                scope,_,zone=read(DELUXE_ZONE)
                if scope!="ok" or not deluxe_local(zone):
                    state=scope if scope!="ok" else "review"
            elif name=="pirogi" and not pirogi_local(page,body):
                state="review"
        sources[name]={"status":"review" if state=="closed" else state,"checkedAt":when}
        for doc in source_rules:
            status=state
            facts=None
            if status=="ok":
                if inline:
                    facts=parse(doc,body)
                    if not facts:
                        status="review"
                elif doc not in page.links and name!="niyamaDelivery":
                    status="closed"
                else:
                    status,_,terms=read(doc)
                    if status=="ok":
                        facts=parse(doc,terms)
                        if name=="pirogi" and facts and facts[0]["quantity"]!=pirogi_amount(body,local=True):
                            facts=None
                        if doc==NIYAMA_FIRST and facts:
                            confirm,_,delivery_rules=read(NIYAMA_PICKUP)
                            if (confirm!="ok" or not niyama_delivery_confirmed(delivery_rules,facts[0])
                                or not re.search(rf"(?<![\d-]){facts[0]['percent']}% на первый заказ через мобильное приложение!",compact(body),re.I)):
                                facts=None
                                status=confirm if confirm!="ok" else "review"
                        if name=="beliysad" and facts and doc==SAD_DELIVERY:
                            order,_,order_body=read(SAD_ORDER)
                            if order!="ok" or not sad_local(order_body) or not re.search(r"доступна услуга доставки еды",compact(order_body),re.I):
                                facts=None
                                status=order if order!="ok" else "review"
                        if not facts and status=="ok":
                            status="review"
            row={"url":doc,"status":status,"checkedAt":when}
            if facts:
                row.update(facts=facts,verifiedAt=when)
            elif status in ("blocked","unavailable") and past.get(doc,{}).get("facts") and past[doc].get("verifiedAt"):
                row.update(facts=past[doc]["facts"],verifiedAt=past[doc]["verifiedAt"])
            entries.append(row)
    return {"region":"Котельники","checkedAt":when,"sources":sources,"entries":entries}
