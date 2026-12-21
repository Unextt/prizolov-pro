"""Public multi-buy catalogue. Unit price, threshold and channel stay together."""
import datetime as dt
import re
from decimal import Decimal
from html.parser import HTMLParser
from da_savings import EXCLUDE, MOSCOW, VOID, stamp, trust_text

CATALOG = "https://vkusvill.ru/offers/bolshe-vygodney.html"
SHOP = "https://vkusvill.ru/shops/?shop_id=3261"
REGION = "Котельники"
FIELDS = {
    "js-product-v-tizer__title-text": "name",
    "js-product-v-tizer__title-weight": "pack",
    "ProductCard__notice": "rule",
    "Price--label": "shown",
    "_last": "shownOld",
    "js-datalayer-catalog-list-price": "price",
    "js-datalayer-catalog-list-price-old": "old",
}
PRICE = r"[1-9]\d{0,4}(?:[.,]\d{1,2})?"
MIN = r"[1-9]\d?|[0-9](?:[.,]\d{1,2})"
RULE = re.compile(rf"При покупке от ({MIN}) (шт|кг) по (\d{{2}})\.(\d{{2}})( только онлайн)?")
HREF = r"/goods/[a-z\d][a-z\d-]{0,135}-(\d{1,9})/"


def clean(text):
    return " ".join(text.split())


class Cards(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.cards, self.context = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        attrs = dict(attrs)
        cls = attrs.get("class", "").split()
        in_list = attrs.get("data-hash") == "bonus_product_list" or bool(self.stack and self.stack[-1][1])
        card = self.stack[-1][2] if self.stack else None
        if in_list and tag == "div" and "ProductCard" in cls:
            card = {"id": attrs.get("data-id", "")}
            self.cards.append(card)
        if card is not None and tag == "a" and "ProductCard__link" in cls:
            card.setdefault("links", []).append(attrs.get("href", ""))
        field = next((name for key, name in FIELDS.items() if key in cls), None)
        parts = [] if field and card is not None else None
        if parts is not None:
            card.setdefault(field, []).append(parts)
        self.stack.append((tag, in_list, card, parts))

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID:
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    def handle_data(self, data):
        if any(f[0] in ("script", "style", "svg", "template", "noscript") for f in self.stack):
            return
        if not self.stack or not self.stack[-1][1]:
            self.context.append(data)
        for _, _, _, parts in self.stack:
            if parts is not None:
                parts.append(data)


def field(card, key):
    values = card.get(key, [])
    return clean("".join(values[0])) if len(values) == 1 else ""


def money(raw):
    if not re.fullmatch(PRICE, raw):
        return None
    d = int(Decimal(raw.replace(",", "."))*100)
    return d if d <= 5000000 else None


def expiry(today, month, day):
    for year in (today.year, today.year + 1):
        try:
            end = dt.date(year, month, day)
        except ValueError:
            continue
        if 0 <= (end-today).days <= 31:
            return stamp(dt.datetime.combine(end, dt.time(23,59,59), MOSCOW))
    return None


def parse_catalogue(source, now):
    parser = Cards()
    parser.feed(source)
    intro = clean(" ".join(parser.context))
    if not (re.search(r"Акция действует во всех магазинах ВкусВилл, а также при заказе доставки и самовывозе\.", intro)
            and re.search(r"Выгодная цена действует при покупке нескольких штук одного продукта", intro)
            and 0 < len(parser.cards) <= 64):
        return []
    found, conflict = {}, set()
    for c in parser.cards:
        href = c.get("links", [])
        link = re.fullmatch(HREF, href[0]) if len(href) == 1 else None
        if not link or link[1] != c["id"]:
            continue
        name, pack, rule = (field(c,k) for k in ("name","pack","rule"))
        if not trust_text(name,150) or EXCLUDE.search(name):
            continue
        pack = pack if re.fullmatch(r"\d+(?:[.,]\d+)? (?:г|кг|л|мл|шт)", pack) else ""
        requirement = RULE.fullmatch(rule)
        visible = re.fullmatch(rf"({PRICE})\s*₽\s*/\s*(шт|кг)", field(c,"shown"))
        old_label = re.fullmatch(rf"({PRICE})\s*₽(?:/[кш][гт])?", field(c,"shownOld"))
        if not requirement or not visible or not old_label or visible[2] != requirement[2]:
            continue
        p, w = money(field(c,"price")), money(field(c,"old"))
        if p is None or w is None or not p < w or money(visible[1]) != p or money(old_label[1]) != w:
            continue
        minimum = int(Decimal(requirement[1].replace(",","."))*100)
        if minimum <= 0 or minimum > 10000 or (visible[2]=="шт" and (minimum < 200 or minimum%100)):
            continue
        end = expiry(now.astimezone(MOSCOW).date(),int(requirement[4]),int(requirement[3]))
        if not end:
            continue
        item = {"id":link[1],"name":name,"pack":pack,"path":href[0],"priceKop":p,"wasKop":w,
                "unit":visible[2],"minimum100":minimum,"onlineOnly":bool(requirement[5]),"endAt":end}
        if item["id"] in found and found[item["id"]] != item:
            conflict.add(item["id"])
        found[item["id"]] = item
    return [v for k,v in found.items() if k not in conflict][:40]


def collect_vv_bulk(previous, read, now):
    state, local = read(SHOP)
    title = re.search(r"<title[^>]*>([^<]+)</title>", local, re.I)
    address = "Кузьминская, 17"
    if state == "ok" and not (title and re.search(r"Котельники, ул\. Кузьминская, д\.\s*17\s*$",clean(title[1]))):
        state = "review"
    offers = []
    if state == "ok":
        state, source = read(CATALOG)
        if state == "ok":
            offers = parse_catalogue(source, now)
            if not offers:
                state = "review"
    when = stamp(now)
    result = {"region":REGION,"status":state,"checkedAt":when}
    if offers:
        result.update(verifiedAt=when,address=address,offers=offers)
    elif state in ("blocked","unavailable") and isinstance(previous,dict) and previous.get("region")==REGION:
        try:
            verified = dt.datetime.fromisoformat(previous.get("verifiedAt","").replace("Z","+00:00"))
            fresh = dt.timedelta(0) <= now-verified <= dt.timedelta(hours=24)
        except (ValueError,TypeError,AttributeError):
            fresh = False
        if fresh and isinstance(previous.get("offers"),list):
            kept = [v for v in previous["offers"] if isinstance(v,dict) and isinstance(v.get("endAt"),str) and v["endAt"]>=when]
            if kept:
                result.update(verifiedAt=previous["verifiedAt"],address=address,offers=kept)
    return result
