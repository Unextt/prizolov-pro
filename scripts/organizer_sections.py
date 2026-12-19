"""Section-scoped purchase draws listed by the producer on one public page."""
from collections import Counter
import hashlib
from html.parser import HTMLParser
import re
from urllib.parse import quote

URL = "https://dobrycola-promo.ru/"
STORES = {"Бристоль": r"бристол[ьяе]", "Перекрёсток": r"перекр[её]ст(?:ок|ке|ка)",
          "Дикси": r"дикси"}
FIELDS = {"shopContent__date":"date", "shopContent__title":"title", "shopItem__text":"steps",
          "shopBottomText":"terms"}


APP_ONLY = frozenset({"Бристоль", "Дикси"})


def partner_app_route(store):
    return f"Активируйте участие в приложении «{store}» и купите акционный напиток."


def verified_cached_app(row):
    # Reclassify only the exact old organizer snapshot. This is not a network
    # confirmation, and does not change its checked date, dates or identity.
    store = row.get("store")
    site = row.get("site", "")
    return (
        store in APP_ONLY and row.get("kind") == "Покупка или заказ" and
        row.get("brand") == "Добрый" and row.get("source") == site and
        bool(re.fullmatch(r"https://dobrycola-promo[.]ru/#:~:text=[^<>#?\s]+", site)) and
        bool(re.fullmatch(r"auto-[a-f0-9]{20}", row.get("id", ""))) and
        row.get("summary") == partner_app_route(store) and
        row.get("point") == f"Источник: раздел «{store}» на карте партнёров «Доброго». Полные правила смотрите в приложении сети."
    )


class Sections(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth, self.row, self.field, self.parts, self.rows = 0, {}, None, [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "popupBlock" in cls and re.fullmatch(r"shop_popup\d{1,3}", a.get("data-flag") or ""):
                self.depth, self.row = 1, {}
        if self.depth and tag in ("p", "h1", "h2") and not self.field:
            name = next((f for c,f in FIELDS.items() if c in cls), None)
            if name:
                self.field, self.parts = (tag, name), []

    def handle_data(self, data):
        if self.field:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if self.field and self.field[0] == tag:
            self.row.setdefault(self.field[1], []).append(" ".join(" ".join(self.parts).split()))
            self.field, self.parts = None, []
        if tag == "div" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.rows.append(self.row)
                self.row, self.field, self.parts = {}, None, []


def read_sections(raw, day):
    from discover import dates, purchase_dates, receipt_action
    parser = Sections()
    parser.feed(raw)
    if not parser.rows:
        raise ValueError("directory empty")
    counts = Counter(t.casefold() for row in parser.rows for t in row.get("title", []))
    checked, matches, closed = 0, [], set()
    for b in parser.rows:
        if any(len(b.get(x, [])) != 1 for x in ("title", "date", "terms")):
            continue
        title, display, terms = (b[x][0] for x in ("title", "date", "terms"))
        if not 4 <= len(title) <= 100 or counts[title.casefold()] != 1:
            continue
        steps = " ".join(b.get("steps", []))
        # Never bind a title/logo to conditions from another shop or to the
        # general footer. Require the store independently in the steps AND terms.
        mentioned = [name for name, patt in STORES.items() if re.search(patt, terms + " " + steps, re.I)]
        if len(mentioned) != 1:
            continue
        store = mentioned[0]
        if not all(re.search(STORES[store], s, re.I) for s in (steps, terms)):
            continue
        # Do not advertise a restricted subset of branches as local coverage.
        if re.search(r"только в|за исключением|не распространяется|не проводится|не участву|кроме |переч(?:ень|не) (?:городов|регионов|магазинов)", steps + " " + terms, re.I):
            continue
        if not re.search(r"покупа(?:йте|й)\s+напитки\s+[«\"]?добрый", steps, re.I):
            continue
        if not re.search(r"участву\w*\s+в\s+(?:еженедельн\w*\s+)?розыгрыш", steps, re.I):
            continue
        # App-only classification requires the activation and the named
        # retailer in the same step, not a generic app banner or a footer.
        purchase_step = next((i for i, step in enumerate(b["steps"])
                              if re.search(r'покупа(?:йте|й)\s+напитки\s+[«"]?добрый', step, re.I)), -1)
        if purchase_step < 1 or not any(re.search(
            r'(?:активир\w*|подтверд\w*|нажима\w*)[^.;!?]{0,80}приложени\w*\s+[«"]?(?:Клуб\s+друзей\s+)?' + STORES[store],
            step, re.I
        ) for step in b["steps"][:purchase_step]):
            continue
        if receipt_action(steps) or re.search(
            r"(?:введ\w*|зарегистрир\w*|отсканир\w*|сканиру\w*)[^.;!?]{0,65}(?:штрих[ -]?код|код (?:с|на) упаковк|промокод|qr[ -]?код\s+(?:кассового\s+)?чека)",
            steps, re.I
        ):
            continue
        if re.search(r"\b(?:ТРЦ|ТЦ|казино|букмекер\w*|лотерейны\w*\s+билет\w*|ставк[аиу])\b", steps + " " + terms, re.I):
            continue
        # The headline must agree with the explicit PURCHASE period in its own
        # legal note. Dates for prize distribution frequently end months later.
        period = purchase_dates(terms)
        if not period or period != dates(display):
            continue
        checked += 1
        doc = URL + "#:~:text=" + quote(title, safe="")
        if not period[0] <= day <= period[1]:
            if period[1] < day:
                closed.add(doc)
            continue
        loyalty = bool(re.search(r"с\s+картой\s+[«\"]?[ХX]5\s+Клуб", steps, re.I))
        identity = f"dobry-partner|{store.casefold()}|{title.casefold()}|{period[0]}"
        matches.append({
            "id":"auto-" + hashlib.sha256(identity.encode()).hexdigest()[:20],
            "title":title[:1].upper() + title[1:], "store":store, "brand":"Добрый",
            "site":doc, "source":doc, "checked":str(day), "zone":"Europe/Moscow",
            "buyStart":str(period[0]), "start":str(period[0]), "buyEnd":str(period[1]), "end":str(period[1]),
            "kind":"Карта лояльности" if loyalty else "Приложение",
            "product":"Акционные напитки «Добрый»",
            "summary":partner_app_route(store) +
                      (" При покупке используйте карту «Х5 Клуба»." if loyalty else ""),
            "point":f"Источник: раздел «{store}» на карте партнёров «Доброго». Полные правила смотрите в приложении сети.",
            "stages":[],
        })
    return len(parser.rows), checked, matches, closed
