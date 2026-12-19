"""First-page grocery catalogue, separate from prize discovery and inventory."""
import datetime as dt
import html.parser
import re

CATALOG = "https://market-da.ru/actions/"
SHOPS = "https://market-da.ru/shops/"
REGION = "Котельники"
MOSCOW = dt.timezone(dt.timedelta(hours=3))
MAX_ITEMS = 16
FRESH = dt.timedelta(hours=24)
MONTHS = {m: i for i, m in enumerate(
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), 1
)}
MONTH = "(" + "|".join(MONTHS) + ")"
RANGE = re.compile(
    r"с\s+(\d{1,2})(?:\s+" + MONTH + r")?(?:\s+(20\d\d)(?:\s*г\.?)?)?"
    r"\s+по\s+(\d{1,2})\s+" + MONTH + r"(?:\s+(20\d\d)(?:\s*г\.?)?)?",
    re.I,
)
GROCERY = re.compile(
    r"^(?:филе сельди|майонез|сыр|чипсы|огурчики|шоколад|сок(?:/нектар/напиток)?|нектар|"
    r"хлеб|пирожок|круассан|батон|картофель|салат|яблоки|груши|бананы|ананас|мандарины|"
    r"апельсины|лимон|огурцы|томаты|морковь|капуста|лук|молоко|йогурт|кефир|"
    r"сметана|творог|яйца|макароны|гречка|рис|овсяные хлопья|масло|пельмени)(?=\W|$)",
    re.I,
)
EXCLUDE = re.compile(
    r"алкогол|безалкогол|(?<!\w)(?:вино|вина|винный|вине|пив[оае]|квас|сидр|водк\w*|лик[её]р\w*|коньяк\w*|"
    r"шампанск\w*|ром|виски|табак\w*|сигарет\w*|вейп\w*|кальян\w*|энергетическ\w*)(?!\w)|"
    r"промокод|розыгрыш|победител|по карте|при покупке|по подписке|программ[аеы] лояльности|"
    r"в отдельных магазинах|в определ[её]нных магазинах|не во всех|от двух|от [2-9]\s*шт|18\s*\+",
    re.I,
)
AMOUNT = re.compile(r"(?<!\w)\d+(?:[,.]\d+)?\s*(?:кг|г|мл|л|шт)(?!\w)", re.I)
BODY = {
    "catalog-sections__item-title": "section",
    "catalog-sections__item-date": "period",
    "promotions-card__name": "name",
    "promotions-card__description": "pack",
    "discount-price__new-price-value": "new",
    "discount-price__old-price-value": "old",
    "discount-price__badge": "badge",
    "shop-card__city": "city",
    "shop-card__address": "address",
}
VOID = set("area base br col embed hr img input keygen link meta param source track wbr".split())


def clean(value):
    return " ".join(value.split())


class Catalogue(html.parser.HTMLParser):
    """Only direct catalogue cards, weekly banner, and local locator cards."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.cards, self.banners, self.shops = [], [], [], []

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == "br":
                self.handle_data(" ")
            return
        attrs = dict(attrs)
        cls = attrs.get("class", "").split()
        group = None
        if tag == "a" and "catalog-sections__item" in cls and attrs.get("href") == "/actions/":
            group = {}
            self.banners.append(group)
        elif tag == "article" and "promotions-card" in cls and any(f["list"] for f in self.stack):
            item = re.fullmatch(r"bx_\d+_(\d{1,9})_[0-9a-f]{24,40}", attrs.get("id",""))
            if item:
                group = {"id": item[1]}
                self.cards.append(group)
        elif tag == "article" and "shop-card" in cls:
            group = {}
            self.shops.append(group)
        owner = group if group is not None else next(
            (f["owner"] for f in reversed(self.stack) if f["owner"] is not None), None
        )
        field = next((BODY[c] for c in cls if c in BODY), None)
        if tag == "sup":
            for frame in reversed(self.stack):
                if frame["price"]:
                    field = frame["price"] + "Cents"
                    break
        if not field or owner is None:
            buffer = None
        else:
            buffer = []
            owner.setdefault(field, []).append(buffer)
        price = "new" if "discount-price__new-price" in cls else "old" if "discount-price__old-price" in cls else None
        self.stack.append(dict(tag=tag,owner=owner,buffer=buffer,price=price,list=tag=="ul" and "catalog__list" in cls))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if any(f["tag"] in ("style","script","svg","template") for f in self.stack):
            return
        for frame in self.stack:
            if frame["buffer"] is not None:
                frame["buffer"].append(data)


def field(record, key):
    parts = record.get(key, [])
    return clean("".join(parts[0])) if len(parts) == 1 else ""


def window(text, base=None):
    raw = RANGE.fullmatch(text)
    if not raw:
        return None
    d1, m1, y1, d2, m2, y2 = raw.groups()
    if base is None and not (m1 and y1 and y2):
        return None
    month1, month2 = MONTHS[(m1 or m2).lower()], MONTHS[m2.lower()]
    choices = (int(y1),) if y1 else tuple({d.year for d in base})
    spans = set()
    for year in choices:
        try:
            a = dt.date(year, month1, int(d1))
            b = dt.date(int(y2) if y2 else year + (month2 < month1), month2, int(d2))
        except ValueError:
            continue
        if a <= b and (b-a).days <= 31 and (base is None or base[0] <= a <= b <= base[1]):
            spans.add((a,b))
    return next(iter(spans)) if len(spans) == 1 else None


def stamp(value):
    return value.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")


def trust_text(s, limit):
    return bool(s and len(s) <= limit and all(ch.isprintable() and ch not in "<>" for ch in s))


def price(record, key):
    units, pennies = field(record,key), field(record,key+"Cents")
    if not re.fullmatch(r"\d{1,5}",units) or not re.fullmatch(r"\d{2}\*?",pennies):
        return None, False
    value = int(units)*100 + int(pennies[:2])
    return (value if 0 < value <= 5_000_000 else None), pennies.endswith("*")


def parse_catalogue(source, now):
    p = Catalogue()
    p.feed(source)
    banners = [b for b in p.banners if field(b,"section").casefold() == "еженедельные акции"]
    base = window(re.sub(r"^ПРЕДЛОЖЕНИЕ\s+","",field(banners[0],"period"),flags=re.I)) if len(banners)==1 else None
    if base is None or len(p.cards) > MAX_ITEMS:
        return "review", []
    if base[1] < now.astimezone(MOSCOW).date():
        return "closed", []
    found, conflict = {}, set()
    for card in p.cards:
        title, spec = field(card,"name"), field(card,"pack")
        if not (trust_text(title,130) and trust_text(spec,165) and GROCERY.match(title) and not EXCLUDE.search(title+" "+spec)):
            continue
        value, stars = price(card,"new")
        old, old_star = price(card,"old")
        if value is None or old_star or (card.get("old") and old is None):
            continue
        label = field(card,"badge")
        # Never turn the price of an unconditional listing, hidden label, or multibuy into a discount.
        if old is not None:
            if not old > value or not re.fullmatch(r"[-−–]\s*[1-9]\d?\s*%",label):
                continue
        elif not re.fullmatch(r'Суперцена\s+[«"]Да![»"]',label,re.I):
            continue
        parts = spec.split("*",1)
        if (len(parts)==2) != stars:
            continue
        if len(parts)==2:
            dates = window(parts[1].strip().rstrip("."),base)
            if dates is None:
                continue
        else:
            dates = base
        pack = parts[0].strip().rstrip(".")
        if not AMOUNT.search(pack):
            continue
        a,b = dates
        if b < now.astimezone(MOSCOW).date():
            continue
        item = {"id":card["id"], "name":title,"pack":pack,"priceKop":value,
                "startAt":stamp(dt.datetime.combine(a,dt.time.min,MOSCOW)),
                "endAt":stamp(dt.datetime.combine(b,dt.time(23,59,59),MOSCOW))}
        if old is not None:
            item["wasKop"] = old
        key = (title.casefold(),pack.casefold())
        if key in found and {k:v for k,v in found[key].items() if k!="id"} != {k:v for k,v in item.items() if k!="id"}:
            conflict.add(key)
        else:
            found.setdefault(key,item)
    result = [v for k,v in found.items() if k not in conflict]
    if len({x["id"] for x in result}) != len(result):
        return "review", []
    return ("ok", result) if result else ("review", [])


def parse_shops(source):
    p = Catalogue()
    p.feed(source)
    return list(dict.fromkeys(
        field(r,"address") for r in p.shops
        if field(r,"city").casefold()==REGION.casefold() and trust_text(field(r,"address"),140)
    ))[:10]


def collect_da(previous, read, now):
    local_status, locator = read(SHOPS)
    shops = parse_shops(locator) if local_status == "ok" else []
    status, items = local_status, []
    if local_status == "ok":
        if shops:
            status, source = read(CATALOG)
            if status == "ok":
                status, items = parse_catalogue(source,now)
        else:
            status = "review"
    when = stamp(now)
    result = {"region":REGION,"status":status,"checkedAt":when}
    if status == "ok":
        result.update(verifiedAt=when,shops=shops,offers=items)
    elif status in ("blocked","unavailable") and isinstance(previous,dict) and previous.get("region")==REGION:
        try:
            verified = dt.datetime.fromisoformat(previous.get("verifiedAt","").replace("Z","+00:00"))
            fresh = dt.timedelta(0) <= now - verified <= FRESH
        except (ValueError,TypeError,AttributeError):
            fresh = False
        if fresh and isinstance(previous.get("shops"),list) and isinstance(previous.get("offers"),list):
            kept = [x for x in previous["offers"] if isinstance(x,dict) and isinstance(x.get("endAt"),str) and x["endAt"]>=when]
            if kept:
                result.update(verifiedAt=previous["verifiedAt"],shops=previous["shops"],offers=kept)
    return result
