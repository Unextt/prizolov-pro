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

MONTHS = dict(
    zip(
        "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(),
        range(1, 13),
    )
)
MONTH = "|".join(MONTHS)
import json
import pathlib
import concurrent.futures
import http.client

CONFIG = {o["id"]: o for o in json.loads(pathlib.Path(__file__).with_name("sources.json").read_text())}
DIRECTORIES, SITEMAPS = [], []
for k, o in CONFIG.items():
    if o.get("enabled") is False:
        continue
    target = SITEMAPS if o["type"] == "sitemap" else DIRECTORIES
    target.append((k, o.get("store", ""), o["url"], o.get("pattern", "")))


def sitemap_candidates(url, pattern):
    root_host = urllib.parse.urlsplit(url).hostname

    def allowed_url(value):
        p = urllib.parse.urlsplit(value)
        return (
            p.scheme == "https"
            and not p.username
            and not p.password
            and not p.query
            and p.port in (None, 443)
            and (p.hostname == root_host or (p.hostname or "").endswith("." + root_host))
        )

    def read(value):
        if not allowed_url(value):
            raise ValueError("foreign sitemap")
        allowed, delay = permission(value)
        if not allowed:
            raise ValueError("robots denied")
        raw, _, _ = download(value, delay)
        if len(raw) > 2000000 or b"\0" in raw or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("unsafe sitemap")
        return ET.fromstring(raw)

    root = read(url)
    tag = root.tag.rsplit("}", 1)[-1]
    if tag not in ("sitemapindex", "urlset"):
        raise ValueError("not sitemap")
    roots = [root]
    if tag == "sitemapindex":
        roots = []
        for loc in root.findall(".//{*}loc")[:4]:
            if loc.text and allowed_url(loc.text.strip()):
                try:
                    roots.append(read(loc.text.strip()))
                except (OSError, ValueError, LookupError, ET.ParseError):
                    continue
        if not roots:
            raise ValueError("no readable child sitemap")
    seen = set()
    for doc in roots:
        if doc.tag.rsplit("}", 1)[-1] != "urlset":
            continue
        for loc in doc.findall(".//{*}loc"):
            value = (loc.text or "").strip()
            if not allowed_url(value):
                continue
            p = urllib.parse.urlsplit(value)
            if not re.fullmatch(pattern, p.path) and not (p.hostname != root_host and p.path in ("", "/")):
                continue
            clean = urllib.parse.urlunsplit(("https", p.netloc, p.path.rstrip("/") or "/", "", ""))
            if clean not in seen:
                seen.add(clean)
                yield clean, ""
            if len(seen) >= 500:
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
    text = re.sub(r"«(\d{1,2})»", r"\1", " ".join(text.split()))
    text = re.sub(r"(?<=\d)\s*г\.(?=\s*(?:по|до|[—–-]))", "", text, flags=re.I)
    sep = r"\s*(?:по|до|[—–-])\s*"
    tail = r"(?:\s*(?:года|г\.?))?"
    full = r"(\d{1,2})\s+(" + MONTH + r")\s+(20\d{2})" + tail
    short = r"(\d{1,2})\s+(" + MONTH + r")"
    numeric = r"(\d{1,2})[.](\d{1,2})[.](20\d{2})" + tail

    def month(x):
        return MONTHS[x.lower()] if not x.isdigit() else int(x)

    def date(d, m, y):
        return dt.date(int(y), month(m), int(d))

    for pattern, mode in [
        (full + sep + full, 0),
        (numeric + sep + numeric, 0),
        (short + sep + full, 1),
        (r"(\d{1,2})" + sep + full, 2),
    ]:
        for m in re.finditer(pattern, text, re.I):
            try:
                g = m.groups()
                if mode == 0:
                    a, b = date(*g[:3]), date(*g[3:])
                elif mode == 1:
                    a, b = date(g[0], g[1], g[4]), date(g[2], g[3], g[4])
                else:
                    a, b = date(g[0], g[2], g[3]), date(g[1], g[2], g[3])
            except ValueError:
                continue
            if a <= b and (b - a).days <= 180:
                return a, b
    return None


def clean_times(text):
    text = re.sub(
        r"\b\d{1,2}\s*час(?:а|ов)?\s*\d{1,2}\s*мин(?:ут[аы]?)?\.?\s*(?:\d{1,2}\s*сек(?:унд[аы]?)?\.?)?",
        " ",
        text,
        flags=re.I,
    )
    text = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b(?:\s*ч\.)?", " ", text)
    text = re.sub(r"\b(?:по московскому времени|мск|включительно)\b", " ", text, flags=re.I)
    return " ".join(text.split())


def scoped(text, pattern):
    # Stay in the same clause. Never borrow dates from the next paragraph.
    text = clean_times(text)
    for m in re.finditer(pattern, text, re.I):
        tail = re.sub(r"«(\d{1,2})»", r"\1", text[m.end() : m.end() + 260])
        start = re.match(r"[^0-9;.!?]{0,135}(?=[0-9])", tail)
        if not start or re.search(
            r"вручени|выдач[иа] приз|итог|публикац|определения победител|общий срок", start[0], re.I
        ):
            continue
        chunk = clean_times(tail[start.end() :])
        chunk = re.split(r"[;!?]|(?<!г)\.\s+(?=[А-Я])", chunk)[0]
        if re.match(
            r"\d{1,2}(?:[.]\d{1,2}[.]20\d\d|»?\s+(?:" + MONTH + r")|\s*(?:по|до|[—–-]))", chunk, re.I
        ):
            period = dates(chunk[:94])
            if period:
                return period


def registration_dates(text):
    return scoped(
        text,
        r"регистраци[ия]\s+(?:(?:участниками|участником)\s+)?(?:кассовых )?чек(?:ов|а)\b|при[её]м[а]? чеков\b|чеки принимаются|чек нужно зарегистрировать|зарегистрируй(?:те)? чек(?:и|\(-и\))? (?:в мобильном приложении|в приложении)",
    )


def purchase_dates(text):
    return scoped(
        text,
        r"(?:период|сроки?|срок и время)\s+(?:совершения )?(?:покуп(?:ок|ки)|приобретения (?:продукции|товаров?))|соверш(?:и|айте|ай|ить|ите) (?:разовую )?покупк[уи]|покупки в рамках акции|чеки, подтверждающие покупки, соверш[её]нные|купоны выдаются|покупки, соверш[её]нные в период|покупка или заказ должны быть совершены в период",
    )


def receipt_action(text):
    """A receipt mentioned for prize paperwork is not a request to enter."""
    for m in re.finditer(
        r"(?:регистриру\w*|зарегистрир\w*|сканиру\w*|загруз\w*|грузи\w*|регистраци\w*|при[её]м\w*)"
        r"\s+(?:кассов\w+\s+)?чек\w*|чек нужно зарегистрировать",
        text, re.I,
    ):
        prefix = re.split(r"[.;!?]", text[max(0, m.start() - 70):m.start()])[-1]
        tail = re.split(r"[.;!?]", text[m.end():m.end() + 85])[0]
        clause = prefix + m[0] + tail
        if re.search(r"\b(?:не(?:\s+(?:нужно|требуется|надо))?|(?:нужно|надо|необходимо)\s+ли)\s*$", prefix, re.I) or re.search(
            r"^\s+(?:не\s+(?:нужн|требу|предусмотр|произво|осуществля)|не обязательн)", tail, re.I
        ):
            continue
        if re.search(r"вручени[ея]\s+приз|передач[аиуе]\s+документ|для\s+получения\s+приз|"
                     r"победител\w*\s+(?:может|должен|предоставля\w*)", clause, re.I):
            continue
        return True
    return False


def title_for_card(title, key):
    title = re.sub(r"^(?:главная(?: страница)?|главный заголовок)\s*[—–|:]\s*", "", title, flags=re.I)
    title = re.sub(r"\s*\|\s*(?:официальный сайт|главная(?: страница)?)\s*$", "", title, flags=re.I)
    title = re.sub(r"\s*[—–]\s*акции в «Пят[её]рочке»\s*$", "", title, flags=re.I)
    if key == "element" and re.match(r"энергетик\s+my element\b", title, re.I):
        return "MY ELEMENT · Розыгрыш"
    return title.strip()


MONEY = r"(\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,2}|\d{1,9})(?:[,.](\d{2}))?\s*(?:₽|руб(?:лей|ля)?\b)"


def purchase_minimum_amounts(text):
    """Collect threshold amounts, including coordinated regional alternatives."""
    amounts = set()
    pattern = (
        r"(?:покупк\w*|чек\w*|(?:приобретите|купите|покупайте)\s+[^.;!?]{0,55}?)"
        r"(?:\s+на\s+сумму)?\s+(?:от|не менее)\s+"
        + MONEY
    )

    def add(amount):
        integer = int(re.sub(r"\s+", "", amount[1]))
        fraction = amount[2] or "00"
        if integer or fraction != "00":
            amounts.add(str(integer) + ("." + fraction if fraction != "00" else ""))

    for m in re.finditer(pattern, text, re.I):
        add(m)
        # E.g. a receipt of at least X (region A) and Y (region B).
        # Only follow adjacent, explicitly regional parenthetical alternatives;
        # never collect a prize, other purchase, or number from another clause.
        pos = m.end()
        region = r"\s*\(([^()!?;]{1,160})\)"
        connector = r"\s*(?:,\s*(?:а|и|или)?|и|или|а(?:\s+также)?)\s*(?:от\s+|не\s+менее\s+)?"
        regional = r"обл\b|област|кра[йяе]|республик|москв|город|регион"
        while True:
            first = re.match(region, text[pos:], re.I)
            if not first or not re.search(regional, first[1], re.I):
                break
            next_pos = pos + first.end()
            extra = re.match(connector + MONEY, text[next_pos:], re.I)
            if not extra:
                break
            second = re.match(region, text[next_pos + extra.end():], re.I)
            if not second or not re.search(regional, second[1], re.I):
                break
            add(extra)
            # Its own parenthesis may precede another regional alternative.
            pos = next_pos + extra.end()
    return amounts


def purchase_minimum(text):
    amounts = purchase_minimum_amounts(text)
    return next(iter(amounts)) if len(amounts) == 1 else None


def single(text, pattern):
    found = set()
    for m in re.finditer(
        pattern + r"\s*[:—–-]?\s*(\d{1,2})(?:\s+(" + MONTH + r")\s+|[.](\d{1,2})[.])(20\d{2})", text, re.I
    ):
        try:
            found.add(dt.date(int(m[4]), MONTHS[m[2].lower()] if m[2] else int(m[3]), int(m[1])))
        except ValueError:
            pass
    return next(iter(found)) if len(found) == 1 else None


def result_deadline(text):
    # Only explicit publication deadlines; never infer from draw or delivery dates.
    pattern = (
        r"(?:публикация|размещение)\s+(?:списка\s+победителей|результатов\s+(?:акции|розыгрыша))\s*[:—–-]?\s*(?:осуществляется\s+)?(?:не\s+позднее|до)\s+(\d{1,2})(?:\s+("
        + MONTH
        + r")\s+|[.](\d{1,2})[.])(20\d{2})"
    )
    found = set()
    for m in re.finditer(pattern, text, re.I):
        try:
            found.add(dt.date(int(m[4]), MONTHS[m[2].lower()] if m[2] else int(m[3]), int(m[1])))
        except ValueError:
            continue
    return next(iter(found)) if len(found) == 1 else None


def candidates(raw, url, path_pattern, key):
    parser = Links()
    parser.feed(raw)
    seen = set()
    for href, label in parser.links:
        p = urllib.parse.urlsplit(urllib.parse.urljoin(url, href))
        if (
            p.scheme != "https"
            or p.netloc != urllib.parse.urlsplit(url).netloc
            or not re.fullmatch(path_pattern, p.path)
        ):
            continue
        if key in ("fix", "lenta", "perekrestok", "nado") and not re.search(
            r"розыгрыш|приз|чек|выигр|подар|стимулирующ|участвовать", label, re.I
        ):
            continue
        clean = urllib.parse.urlunsplit(("https", p.netloc, p.path.rstrip("/"), "", ""))
        if clean not in seen:
            seen.add(clean)
            yield clean, label


def fetch_html(url):
    allowed, delay = permission(url)
    if not allowed:
        raise ValueError("robots denied")
    raw, mime, charset = download(url, delay)
    if mime not in ("text/html", "application/xhtml+xml"):
        raise ValueError("not HTML")
    return raw.decode(charset or "utf-8", errors="replace")


RULE_HOSTS = {
    "prosushi.ru",
    "s.myspar.ru",
    "5ka-media.x5static.net",
    "files.perekrestok.ru",
    "cdn.lentochka.lenta.com",
    "magnit-api-cdn.prod.ya.magnit.ru",
}


def rules_pdf_link(html, page):
    parser = Links()
    parser.feed(html)
    for href, label in parser.links:
        url = urllib.parse.urljoin(page, href)
        p = urllib.parse.urlsplit(url)
        if p.scheme != "https" or p.username or p.password or p.query:
            continue
        origin = urllib.parse.urlsplit(page)
        magnit_rules_bucket = (
            origin.scheme == "https" and origin.netloc == "magnit.ru"
            and re.fullmatch(r"/(?:promo-product|anons|popular)/[a-zA-Z0-9_-]+/?", origin.path)
            and p.netloc == "storage.yandexcloud.net"
            and re.fullmatch(
                r"/web-admin-api-core-prod/web-common-content/upload/"
                r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.pdf", p.path
            )
        )
        if p.port not in (None, 443) or (
            not magnit_rules_bucket and p.hostname not in RULE_HOSTS and p.hostname != origin.hostname
        ):
            continue
        if (
            p.path.lower().endswith(".pdf")
            and not re.search(r"recommendation[_-]technology",p.path,re.I)
            and re.search(r"правил|услови", label, re.I)
            and not re.search("посещени|персональн|сайтом|политик|лояльности", label, re.I)
        ):
            return urllib.parse.urlunsplit(("https", p.netloc, p.path, "", ""))
    return None


def rules_html_link(html, page):
    """Only explicit campaign rules on the same HTTPS host, not account or privacy links."""
    parser = Links()
    parser.feed(html)
    host = urllib.parse.urlsplit(page).hostname
    for href, label in parser.links:
        url = urllib.parse.urljoin(page, href)
        p = urllib.parse.urlsplit(url)
        if p.scheme != "https" or p.hostname != host or p.username or p.password or p.query or p.port not in (None, 443):
            continue
        if official_path(url) == official_path(page) or p.path.lower().endswith(".pdf"):
            continue
        if not re.search(r"правила\s+(?:проведения\s+)?акции|условия\s+(?:участия|акции)|правила\s+розыгрыша", label, re.I):
            continue
        if re.search(r"персональн|политик|согласи|лояльности", label, re.I):
            continue
        if not re.search(r"rules|terms|pravila|услов|правил", urllib.parse.unquote(p.path), re.I):
            continue
        return urllib.parse.urlunsplit(("https", p.netloc, p.path, "", ""))
    return None


def bristol_rules_link(html, page):
    """Treat public directories only as pointers to the retailer's rules."""
    parser = Links()
    parser.feed(html)
    for href, label in parser.links:
        p = urllib.parse.urlsplit(urllib.parse.urljoin(page, href))
        if p.scheme != "https" or p.username or p.password or p.query or p.port not in (None, 443):
            continue
        if not re.search(r"правил", label, re.I):
            continue
        official = p.hostname == "prod-cdn.mobile.bristol.ru" and re.fullmatch(r"/images/[a-z0-9]{12,64}", p.path)
        mirror = (
            urllib.parse.urlsplit(page).hostname == p.hostname == "probnick.ru"
            and re.fullmatch(r"/wp-content/uploads/20\d\d/\d\d/[a-z0-9_-]+\.pdf", p.path, re.I)
        )
        if official or mirror:
            return urllib.parse.urlunsplit(("https", p.hostname, p.path, "", ""))
    return None


def bristol_card(url, rules, day, rules_url):
    header = re.search(
        r"правила\s+(?:проведения\s+)?(?:рекламной\s+)?акции\s+«([^»]{5,100})»"
        r"\s+в\s+(?:торговой\s+)?сети\s+«?Бристоль",
        rules[:500], re.I,
    )
    if not header or not re.search(r"розыгрыш\w*\s+(?:еженедельных\s+|главного\s+)?приз", rules, re.I):
        return None
    # The retailer sometimes spells out «часов» after an HH:MM:SS timestamp.
    rules = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\s+час(?:а|ов)?\b", " ", rules, flags=re.I)
    purchase = scoped(rules, r"сроки? подачи заявок и приобретения продукции") or purchase_dates(rules)
    reg = registration_dates(rules)
    loyalty = re.search(r"с применением карты лояльности|с предъявлением карты лояльности", rules, re.I)
    if not purchase or not purchase[0] <= day <= purchase[1] or (reg and not reg[0] <= day <= reg[1]):
        return None
    if not loyalty and not (reg or receipt_action(rules)):
        return None
    # A receipt counted under a loyalty card is not a request to upload it.
    kind = "Чек" if reg or not loyalty else "Карта лояльности"
    end = min(purchase[1], reg[1]) if reg else purchase[1]
    ident = "auto-" + hashlib.sha256(f"bristol:{norm(header[1])}:{purchase[0]}".encode()).hexdigest()[:20]
    row = {
        "id": ident, "title": header[1], "store": "Бристоль", "region": "Россия",
        "kind": kind, "zone": "Europe/Moscow", "site": url, "source": rules_url,
        "rules": rules_url, "checked": str(day), "start": str(purchase[0]), "end": str(end),
        "buyStart": str(purchase[0]), "buyEnd": str(purchase[1]), "stages": [],
        "summary": ("Условия участия и список товаров — в правилах. При покупке предъявите карту лояльности." if kind == "Карта лояльности"
                    else "Проверьте срок и способ регистрации чека в правилах акции."),
        "point": "Условия взяты из правил, а не из каталога скидок.",
    }
    if reg:
        row.update(regStart=str(reg[0]), regEnd=str(reg[1]))
    return row


def read_pdf(url):
    allowed, delay = permission(url)
    if not allowed:
        raise ValueError("robots denied")
    raw, _, _ = download(url, delay)
    if not raw.startswith(b"%PDF-"):
        raise ValueError("not PDF")
    # Local, free text extraction; no OCR or external AI service.
    result = subprocess.run(
        ["pdftotext", "-f", "1", "-l", "8", "-", "-"],
        input=raw,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=12,
        check=True,
    )
    return " ".join(result.stdout.decode("utf-8", errors="replace").split())[:100000]


# Compatibility correction only for the exact old r18 auto-discovery row.
# Verified against the organizer's landing + rules on 2026-12-23. Keep the
# original checked date and do not claim a successful refresh during outage.
_SEVEN_OLD = {
    "id":"auto-323d32807a00285b458b", "title":"ГОНКА ЗА ЧЕКАМИ!",
    "store":"Ozon, Wildberries, Яндекс Маркет, GMA", "region":"", "kind":"Чек",
    "zone":"Europe/Moscow", "site":"https://promo-seven.ru/", "source":"https://promo-seven.ru/",
    "start":"2026-11-01", "end":"2026-12-30", "buyStart":"2026-11-01", "buyEnd":"2026-12-30",
    "summary":"Период участия по данным организатора. Проверьте точное время и условия на сайте.",
    "point":"Автоматическое обнаружение; не проверено редактором.", "stages":[],
    "brand":"SEVEN", "rules":"https://promo-seven.ru/rules", "registration":"https://promo-seven.ru/",
}


def correct_seven_cache(row):
    checked = row.get("checked", "")
    if not isinstance(checked, str) or not re.fullmatch(r"2026-\d{2}-\d{2}", checked) or not "2026-11-12" <= checked <= "2026-12-23":
        return row
    try:
        dt.date.fromisoformat(checked)
    except ValueError:
        return row
    if {k:v for k,v in row.items() if k != "checked"} != _SEVEN_OLD:
        return row
    return {**row, "region":"Россия", "regStart":"2026-11-12", "regEnd":"2026-12-30", "min":"500",
            "results":"https://promo-seven.ru/results", "product":"Продукция SEVEN из магазинов-участников",
            "summary":"Купите товары SEVEN у продавцов из списка на официальном сайте. Загрузите оплаченный чек или заказ: каждые полные 500 ₽ в одном чеке дают один купон. Покупки и загрузка чеков до 30.12.2026 19:00 МСК.",
            "limit":"Отдельные чеки и заказы не складываются. Покупка и загрузка чека до 30.12.2026 19:00 МСК.",
            "point":"Правила, пункты 3.4, 5.2–5.5; срок регистрации и ссылки на магазины указаны на сайте организатора. Сверено 23.12.2026; свежесть уточните на сайте.",
            "stages":[{"id":f"auto-draw-{i}","name":name+" розыгрыш","draw":date,"result":""}
                       for i,(name,date) in enumerate((("Первый","2026-11-29"),("Второй","2026-12-13"),("Третий","2026-12-27"),("Финальный","2026-12-30")),1)]}


def seven_card(url, html, body, rules, rules_url, day):
    """One official campaign: corroborate purchase dates/terms with legal rules,
    and exact receipt-upload cutoff with the organizer's separate landing clause.
    No draw date is used as an inferred upload deadline.
    """
    if url != "https://promo-seven.ru/" or rules_url != "https://promo-seven.ru/rules":
        return None
    if not re.search(r"акци[яи]\s+под названием\s+«Гонка за чеками!»", rules, re.I):
        return None
    buy = purchase_dates(rules)
    if not buy or not re.search(r"до момента окончания регистрации купонов для финального розыгрыша", rules, re.I):
        return None
    # The landing omits the year; accept it only when the end day agrees with
    # the explicit legal purchase interval and the start resolves uniquely inside it.
    dates_seen = list(re.finditer(
        r"регистрация чеков\s+с\s+(\d{1,2})\s+(" + MONTH + r")\s+по\s+(\d{1,2})\s+(" + MONTH +
        r")\s+до\s+(\d{1,2}):(\d{2})\s*мск\b", body, re.I
    ))
    if len(dates_seen) != 1:
        return None
    r = dates_seen[0]
    try:
        end = dt.date(buy[1].year, MONTHS[r[4].lower()], int(r[3]))
        hour, minute = int(r[5]), int(r[6])
        dt.time(hour, minute)
        starts = [dt.date(y, MONTHS[r[2].lower()], int(r[1])) for y in range(buy[0].year, buy[1].year + 1)]
        starts = [x for x in starts if buy[0] <= x <= end]
    except ValueError:
        return None
    if end != buy[1] or len(starts) != 1 or not starts[0] <= day <= end:
        return None
    amount = re.search(r"за каждые полные (\d+)\s*\([^)]{1,30}\)\s*рублей в одном чеке или одном оплаченном заказе\s+участнику предоставляется 1\s*\([^)]{1,30}\)\s*купон", rules, re.I)
    if not amount or not re.search(r"суммирование нескольких отдельных чеков или заказов для получения дополнительных купонов не производится", rules, re.I):
        return None
    value = amount[1]
    if not re.search(r"каждые\s+" + value + r"\s*₽\s+в чеке", body, re.I):
        return None
    links = Links()
    links.feed(html)
    anchors = [(urllib.parse.urljoin(url, target), label) for target, label in links.links]
    if not any(k == "https://promo-seven.ru/results" and re.fullmatch(r"итоги", v, re.I) for k,v in anchors):
        return None
    if not all(any(urllib.parse.urlsplit(k).scheme == "https" and urllib.parse.urlsplit(k).hostname == host
                   and re.search(label, v, re.I) for k,v in anchors) for host,label in (
        ("ozon.onelink.me", r"Ozon"), ("market.yandex.ru", r"Яндекс Маркет"),
        ("www.wildberries.ru", r"Wildberries"), ("gma-shop.ru", r"GMA"),
    )):
        return None
    stages = []
    # The actual planned draws are separate dates, not publication deadlines.
    for match in re.finditer(r"(\d{1,2})\s+(" + MONTH + r")\s+(20\d{2})\s*(?:года|г[.]?)?\s*(?:в \d{1,2}:\d{2}\s*)?[—–-]\s*(первый|второй|третий|финальный) розыгрыш", rules, re.I):
        try:
            draw = dt.date(int(match[3]), MONTHS[match[2].lower()], int(match[1]))
        except ValueError:
            continue
        label = match[4].lower()
        index = ("первый", "второй", "третий", "финальный").index(label) + 1
        if buy[0] <= draw <= end and not any(x["id"] == f"auto-draw-{index}" for x in stages):
            stages.append({"id":f"auto-draw-{index}","name":label.capitalize()+" розыгрыш","draw":str(draw),"result":""})
    cutoff = f"{end:%d.%m.%Y} {hour:02d}:{minute:02d} МСК"
    return {
        "id":"auto-" + hashlib.sha256(url.encode()).hexdigest()[:20],
        "title":"Гонка за чеками!", "store":"Ozon, Wildberries, Яндекс Маркет, GMA",
        "brand":"SEVEN", "region":"Россия", "kind":"Чек", "zone":"Europe/Moscow",
        "site":url, "source":url, "rules":rules_url, "registration":url,
        "results":"https://promo-seven.ru/results", "checked":str(day),
        "start":str(buy[0]), "end":str(end), "buyStart":str(buy[0]), "buyEnd":str(buy[1]),
        "regStart":str(starts[0]), "regEnd":str(end), "min":value,
        "product":"Продукция SEVEN из магазинов-участников",
        "summary":f"Купите товары SEVEN у продавцов из списка на официальном сайте. Загрузите оплаченный чек или заказ: каждые полные {value} ₽ в одном чеке дают один купон. Покупки и загрузка чеков до {cutoff}.",
        "limit":f"Отдельные чеки и заказы не складываются. Покупка и загрузка чека до {cutoff}.",
        "point":"Правила, пункты 3.4, 5.2–5.5; отдельный срок регистрации и ссылки на магазины указаны на сайте организатора.",
        "stages": stages,
    }


def card(key, store, url, label, html, day, rules_text="", rules_url=""):
    from shopping import X5_DANISSIMO, X5_DANISSIMO_PAGE, x5_brand_facts
    if rules_url == X5_DANISSIMO and url == X5_DANISSIMO_PAGE and store == "Перекрёсток":
        facts = x5_brand_facts(rules_text, url)
        if facts and not facts["buyStart"] <= str(day) <= facts["buyEnd"]:
            return None
        if facts:
            campaign_key = f"x5:{norm(facts['title'])}:{facts['buyStart']}"
            return {
                "id":"auto-" + hashlib.sha256(campaign_key.encode()).hexdigest()[:20],
                "title":facts["title"],"store":store,"brand":facts["brand"],"region":"Россия",
                "kind":"Карта лояльности","zone":"Europe/Moscow","site":url,"source":rules_url,
                "rules":rules_url,"registration":url,"checked":str(day),"start":facts["buyStart"],
                "end":facts["campaignEnd"],"buyStart":facts["buyStart"],"buyEnd":facts["buyEnd"],
                "summary":"Перед покупкой активируйте участие на сайте Х5 Клуба. Условия покупки — в правилах.",
                "stages":[],
            }
    parser = TextOnly()
    parser.feed(html)
    body = " ".join(parser.parts)
    if key == "seven-market":
        return seven_card(url, html, body, rules_text, rules_url, day)
    opt = CONFIG.get(key, {})
    text = rules_text + " ; " + body
    if not re.search(
        r"розыгр|выигр|победител|разыгр|\bприз(?:ы|а|ов|ами|ёров)?\b|регистрируй(?:те)? чеки и получай",
        text,
        re.I,
    ):
        return None
    if re.search(
        r"прошедшая акция|подвели итоги акции|(?:акция|конкурс) (?:уже )?заверш[её]н[а]?\b", body[:2600], re.I
    ):
        return None
    if key in ("aura", "krs", "nkz", "ufa") and not re.search(
        "розыгр|выигр|грузи чек|регистрируй чек", body, re.I
    ):
        return None
    reg = registration_dates(rules_text) or registration_dates(body)
    purchase = purchase_dates(rules_text) or purchase_dates(body)
    entry = scoped(
        text,
        r"сроки? (?:участия|выполнения (?:участниками акции )?(?:необходимых )?условий для участия|при[её]ма заявок)|заявки на участие принимаются|публикаци[ия] конкурсных видео|размещени[яе] конкурсных видео|когда нужно зарегистрировать купон\?",
    )
    receipt = bool(reg or receipt_action(rules_text) or receipt_action(body))
    if key == "x5club-home":
        # The public X5 page can link to campaigns for either chain. The campaign
        # itself, not the shared site header or navigation, names its retailers.
        purchase_blocks = re.findall(
            r"(?:купи\w*|покупай\w*|соверш\w*\s+(?:акционн\w*\s+)?покуп\w*|приобрет\w*)[^.;!?]{0,170}",
            text,
            re.I,
        )
        chains = [
            name
            for name, pattern in (("Пятёрочка", r"пят[её]рочк\w*"), ("Перекрёсток", r"перекр[её]ст(?:ок|к\w*)"))
            if any(re.search(pattern, block, re.I) for block in purchase_blocks)
        ]
        if not chains:
            return None
        store = ", ".join(chains)
    if key == "spar" and receipt:
        reg = reg or scoped(body, r"заявки на участие принимаются")
    deadline_pattern = r"(?:последний день регистрации чеков|регистрация чеков для участия в розыгрыше [—–-] до)"
    reg_end = single(rules_text, deadline_pattern) or (single(body, deadline_pattern) if not reg else None)
    if key == "mega" and receipt and entry and "регистрация чеков и купонов" in body.lower():
        reg = entry
    if reg_end and reg and reg_end < reg[1]:
        reg = (reg[0], reg_end)
    # A range directly attached to an invitation or a dated directory listing.
    context = dates(label) or scoped(body, r"период акции:") if key == "pod" else dates(label)
    if not context:
        for m in re.finditer(
            r"совершай\w* покуп|при покупк|включайтесь|грузи чек|регистрируй\w* чек|акция действует только|участники программы лояльности|стартует масштабный розыгрыш|в один кассовый чек",
            body,
            re.I,
        ):
            context = dates(body[max(0, m.start() - 85) : m.start()])
            if context:
                break
    if opt.get("context"):
        context = scoped(text, opt["context"]) or context
    if key == "megahand" and "оставляйте чеки на кассе" not in body.lower():
        return None
    if key == "pushkino":
        reg = None
        if context and re.search(
            r"при[её]м чеков до " + str(context[1].day) + " " + list(MONTHS)[context[1].month - 1], body, re.I
        ):
            reg_end = context[1]
    if key == "pod" and context:
        # The order deadline can precede the end of the draw.
        cap = re.search(r"до (\d{1,2}) (" + MONTH + r") включительно заказывай", body, re.I)
        if cap and context[0].year == context[1].year:
            end = dt.date(context[1].year, MONTHS[cap[2].lower()], int(cap[1]))
            if context[0] <= end <= context[1]:
                purchase = (context[0], end)
    period = reg or entry or purchase or context
    if not period or not period[0] <= day <= period[1] or reg_end and reg_end < day:
        return None
    if not reg and not reg_end and purchase and not purchase[0] <= day <= purchase[1]:
        return None
    if entry and not entry[0] <= day <= entry[1]:
        return None
    if reg_end and not reg and reg_end >= period[0]:
        period = (period[0], reg_end)
    if entry and entry[1] < period[1]:
        period = (period[0], entry[1])
    slug = urllib.parse.urlsplit(url).path.rstrip("/").split("/")[-1]
    ident = "auto-" + hashlib.sha256(url.encode()).hexdigest()[:20]
    from html import unescape

    title_match = re.search(r"<title[^>]*>([^<]{2,180})</title>", html, re.I)
    title = " ".join(unescape(title_match[1]).split()) if title_match else ""
    heading = re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.I | re.S)
    h = " ".join(unescape(re.sub("<[^>]+>", " ", heading[1])).split()) if heading else ""
    official = re.search(r"(?:акции|конкурса)\s+«([^»]{5,100})»", rules_text[:350], re.I)
    if official and key not in ("5ka", "sushi", "pod", "pushkino", "element"):
        title = official[1]
    elif (
        h
        and len(h) > 7
        and not re.search("главный заголовок|^акции$|^как участвовать", h, re.I)
        and key not in ("5ka", "sushi", "pod", "pushkino", "element")
    ):
        title = h
    if key == "tsum":
        title = re.sub(
            "ПРАВИЛА ПРОВЕДЕНИЯ ЕЖЕГОДНОГО НОВОГОДНЕГО РОЗЫГРЫША ПРИЗОВВ",
            "Ежегодный новогодний розыгрыш призов в",
            title,
        )
    if not title or title.lower() in ("главная", "акции", "fix price", "акция", "новости компании"):
        title = (store + " · " + slug.replace("-", " "))[:110]
    if key == "family" or key == "fuji":
        match = re.search(r"(?:акции|акция) [«]([^»]{5,75})", rules_text[:500] or body[:2500], re.I)
        title = (
            match[1]
            if match
            else (
                store + " · " + body[body.find("Стань участником") :].split(" среди ")[0][:80]
                if "Стань участником" in body
                else title
            )
        )
    title = title_for_card(title, key)
    if title.count("«") > title.count("»"):
        title += "»"
    loyalty = not receipt and re.search(
        r"с (?:обязательным )?(?:применением|предъявлением|использованием) (?:активированной )?карты"
        r"|с картой (?:лояльности|[ХX]5|магнит)|предъявив (?:на кассе )?карту",
        text, re.I
    )
    purchase_action = purchase or re.search(
        r"\b(?:купи(?:те)?|покупайте|закажи(?:те)?|совершите\s+покупку|при\s+покупке)\b", text, re.I
    )
    row = {
        "id": ident,
        "title": title[:120],
        "store": store,
        "region": opt.get("region", ""),
        "kind": "Чек" if receipt else "Карта лояльности" if loyalty else "Покупка или заказ" if purchase_action else "Найдена автоматически",
        "zone": opt.get("zone", "Europe/Moscow"),
        "site": url,
        "source": url,
        "checked": day.isoformat(),
        "start": period[0].isoformat(),
        "end": period[1].isoformat(),
        "summary": "Период участия по данным организатора. Проверьте точное время и условия на сайте.",
        "point": "Автоматическое обнаружение; не проверено редактором.",
        "stages": [],
    }

    if key == "spar" and "чек" in body.lower() and not reg:
        return None
    if opt.get("brand"):
        row["brand"] = opt["brand"]
    if rules_url:
        row["rules"] = rules_url
    prize = re.search(
        r"(?i)главный приз\s*[-–—:]?\s*(?:выиграй )?((?:iPhone|PlayStation|сертификат на|пут[её]вка в|поездка в|[0-9][0-9 ]*₽)[^.!?;]{0,42}?)(?= (?-i:[А-ЯЁ])|[.!?;]|$)",
        body,
    )
    if prize and len(prize[1]) >= 9:
        row["awards"] = prize[1].strip()
    if key == "nado":
        network = re.search(r"действует только в «([^»]+)»", body)
        if network:
            row["store"] = network[1]
    if purchase:
        row["start"] = min(row["start"], str(purchase[0]))
        row.update(buyStart=str(purchase[0]), buyEnd=str(purchase[1]))
    if reg:
        row.update(regStart=str(reg[0]), regEnd=str(reg[1]))
    elif reg_end:
        row["regEnd"] = str(reg_end)
    if receipt:
        row["registration"] = url
    if re.search(r"победители|результаты розыгрыш|публикация результат|итоги акции", body, re.I):
        row["results"] = url
    if key == "megahand":
        row["kind"] = "Чек на кассе"
        row["summary"] = "Оставьте чек на кассе. Адрес и время розыгрыша зависят от магазина."
    if key == "botanica" and not rules_text:
        return None
    if key == "dekor" and "зарегистрировали купон" in body.lower():
        row["summary"] = "Уточните правила оформления купона и время очного розыгрыша у организатора."
    if key == "gala" and "galamart-rars.ru" in body:
        row["registration"] = "https://galamart-rars.ru/"
        row["summary"] = (
            "Получите купон и зарегистрируйте чек. Выдачу купонов могут продлить при наличии остатков."
        )
    if key in ("tsum", "fuji"):
        row["rules"] = url
    if key == "botanica" and reg and "11 часов 00 минут" in rules_text:
        row["summary"] = "Зарегистрируйте чек в приложении ТРЦ. В последний день приём до 11:00 МСК."
    if key == "pod" and "Итоги опубликуем на странице акции" in body:
        row["results"] = url
    if key == "element":
        link = re.search(r"https://promo[.]my-element[.]ru/", html)
        if link:
            row["registration"] = link[0]
    if key == "nado":
        products = re.search(
            r"В акции участвуют все товары брендов (.{5,120}?) (?:[А-ЯЁ][а-я]+ (?:руб|₽)|Как |Участвовать|Показать)",
            body,
        )
        if products:
            row["product"] = products[1]
    if opt.get("bodyStart") and opt["bodyStart"] in body:
        body = body[body.index(opt["bodyStart"]) :]
    # An ambiguous official rule is not absent evidence. A narrower landing
    # page excerpt must not turn it into a universal amount.
    amounts = purchase_minimum_amounts(rules_text)
    if not amounts:
        amounts = purchase_minimum_amounts(body)
    minimum = next(iter(amounts)) if len(amounts) == 1 else None
    if minimum:
        row["min"] = minimum
    if key == "gallery":
        total = re.search(r"совершайте покупки от (\d[.]\d{3})₽", body, re.I)
        if total:
            row["min"] = total[1].replace(".", "")
    if key == "element" and "денежные призы" in body:
        row["category"] = "Деньги"
        award = re.search(r"денежные призы по [\d ]+ рублей", body)
        if award:
            row["awards"] = award[0]
    if key == "lavka" and "регистрируйте чеки в чат-боте" in body:
        row["summary"] = "Зарегистрируйте чек в чат-боте по инструкции организатора."
    if key == "botanica" and not reg:
        return None
    if key == "butovo" and "Happy Fox" in body:
        row["summary"] = "Условия регистрации чеков и участия через Happy Fox уточните у стойки информации."

    draw = single(
        text,
        r"(?:итоговый розыгрыш|розыгрыши призов состоятся в субботу|приходите на розыгрыш|приходите на розыгрыш главных призов|дата определения победителей|розыгрыш (?:призов )?состоится|дата проведения розыгрыша призов через сервис генератора случайных чисел)",
    )
    deadline = (
        result_deadline(rules_text)
        or result_deadline(body)
        or single(text, r"публикация итогов розыгрыша на сайте")
    )
    if deadline and period[0] <= deadline <= period[1] + dt.timedelta(days=180):
        row["results"] = url
        row["stages"] = [
            {"id": "auto-result", "name": "Проверка публикации итогов", "draw": "", "result": str(deadline)}
        ]
    if (
        draw
        and period[0] <= draw <= period[1] + dt.timedelta(days=180)
        and (not deadline or draw <= deadline)
    ):
        if not row["stages"]:
            row["stages"] = [{"id": "auto-result", "name": "Розыгрыш", "draw": "", "result": ""}]
        row["stages"][0]["draw"] = str(draw)
    from gurman import GURMAN_PAGE, GURMAN_RULES, apply_terms, terms_from_rules
    if key == "gurman" and url == GURMAN_PAGE:
        # Never convert the default 600 RUB tab on this landing page to a
        # universal threshold when the region-specific rules are missing.
        facts = terms_from_rules(rules_text) if rules_url == GURMAN_RULES and purchase else None
        if not facts:
            return None
        apply_terms(row, facts)
    if re.search(
        r"[\w.+-]+@[\w.-]+\.[a-z]+|(?:\+7|8)[ -]?\(?\d{3}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}",
        row["title"],
        re.I,
    ):
        return None
    return row


def official_path(url):
    p = urllib.parse.urlsplit(url)
    params = sorted(
        (k, v)
        for k, v in urllib.parse.parse_qsl(p.query)
        if not re.match("utm_|yclid|gclid|fbclid|shopcode|erid|ref$", k, re.I)
    )
    return (
        (p.hostname or "").lower().removeprefix("www.")
        + p.path.rstrip("/")
        + ("?" + urllib.parse.urlencode(params) if params else "")
        # This producer publishes independent promos on a single URL. Only
        # our section links, not arbitrary fragments, identify those cards.
        + ("#" + p.fragment if p.hostname == "dobrycola-promo.ru" and p.path in ("","/")
           and p.fragment.startswith(":~:text=") else "")
    )


def eligible_offer(row):
    # Exclude disabled sources even when a previous run cached their cards.
    blocked_hosts = {
        urllib.parse.urlsplit(o["url"]).hostname.removeprefix("www.")
        for o in CONFIG.values() if o.get("enabled") is False
    }
    host = (urllib.parse.urlsplit(row.get("site", "")).hostname or "").removeprefix("www.")
    if any(host == h or host.endswith("." + h) for h in blocked_hosts):
        return False
    if re.search(r"\b(?:ТРЦ|ТЦ|ТК|торговый центр|торговый парк)\b", row.get("store", ""), re.I):
        return False
    region = (row.get("region") or "").strip().casefold()
    if region and region not in {
        "россия", "рф", "вся россия", "москва", "московская область",
        "москва и московская область", "подмосковье", "люберцы", "котельники",
    }:
        return False
    # Do not publish a draw inferred from a title/date alone. A dated purchase clause
    # remains eligible for cached cards from before explicit mechanic labels existed.
    return bool(row.get("buyEnd") or row.get("kind") in {
        "Чек", "Чек на кассе", "Карта лояльности", "Покупка или заказ", "Приложение",
    })


def still_active(row, day):
    return (
        row.get("start", "") <= day <= row.get("end", "")
        and (row.get("regEnd") or row.get("buyEnd") or row.get("end", "")) >= day
    )


def error_code(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return "http-" + str(exc.code)
    if isinstance(exc, socket.gaierror):
        return "dns"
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


ERRORS = (
    OSError,
    ValueError,
    LookupError,
    ET.ParseError,
    EOFError,
    subprocess.SubprocessError,
    http.client.HTTPException,
    RecursionError,
)


def structured(data, kind, opt):
    if len(data) > 2000000:
        raise ValueError("too large")
    if kind in ("rss", "atom"):
        if re.search(rb"<!DOCTYPE|<!ENTITY", data.upper().replace(b"\0", b"")):
            raise ValueError("unsafe feed")
        root = ET.fromstring(data.decode("utf8"))
        for e in root.iter():
            if e.tag.split("}")[-1] in ("item", "entry"):
                link = e.find("{*}link")
                if link is not None:
                    yield link.get("href") or link.text or "", e.findtext("{*}title", "")
    else:
        obj = json.loads(data)
        for part in opt.get("itemsPath", []):
            obj = obj[part]
        todo = [obj]
        while todo:
            v = todo.pop()
            if isinstance(v, list):
                todo.extend(reversed(v[:500]))
            elif isinstance(v, dict):
                link = v.get(opt.get("urlField", "url"))
                name = v.get(opt.get("nameField", "name"), "")
                if isinstance(link, str) and isinstance(name, str):
                    yield link, name
                for key in ("@graph", "itemListElement", "item", "mainEntity"):
                    if key in v:
                        todo.append(v[key])


def listing(key, url, pattern, opt):
    kind = opt.get("type", "html")
    if kind == "page":
        return [(url, "")]
    if kind == "sitemap":
        return list(sitemap_candidates(url, pattern))
    if kind == "html":
        raw = fetch_html(url)
        parser = Links()
        parser.feed(raw)
        links = parser.links
        for js in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", raw, re.S | re.I):
            try:
                links.extend(structured(js, "json", opt))
            except ERRORS:
                pass
    elif kind in ("rss", "atom", "api") and opt.get("permission"):
        allowed, delay = permission(url)
        if not allowed:
            raise ValueError("robots denied")
        links = structured(download(url, delay)[0], kind, opt)
    else:
        raise ValueError("no permission")
    found = {}
    for href, label in links:
        p = urllib.parse.urlsplit(urllib.parse.urljoin(url, href))
        if opt.get("upgrade") and p.scheme == "http" and p.netloc == urllib.parse.urlsplit(url).netloc:
            p = p._replace(scheme="https")
        if (
            p.scheme != "https"
            or p.netloc not in [urllib.parse.urlsplit(url).netloc] + opt.get("hosts", [])
            or not re.fullmatch(pattern, p.path)
        ):
            continue
        if key in ("fix", "lenta", "perekrestok", "nado") and not re.search(
            "розыгрыш|приз|чек|выигр|подар|стимулирующ|участвовать", label, re.I
        ):
            continue
        if not re.search(opt.get("match", ""), p.path + " " + label, re.I):
            continue
        if re.search(r"^итоги |подвели итоги", label, re.I):
            continue
        params = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if k in opt.get("params", [])]
        clean = urllib.parse.urlunsplit(
            (
                "https",
                p.netloc,
                urllib.parse.quote(p.path, safe="/%:@-._~"),
                urllib.parse.urlencode(sorted(params)),
                "",
            )
        )
        if (
            not re.search(r"[\s\\]", clean)
            and len(clean) < 1600
            and official_path(clean) != official_path(url)
        ):
            found.setdefault(clean, label[:320])
        if len(found) >= 500:
            break
    return list(found.items())


def norm(value):
    return re.sub(r"[\W_]+", "", value.casefold().replace("ё", "е"))


def duplicate(a, b):
    if a.get("rules") and official_path(a["rules"]) == official_path(b.get("rules", "")):
        return True
    if official_path(a["site"]) == official_path(b["site"]):
        return True
    title = norm(a.get("title", ""))
    if len(title) < 9 or title != norm(b.get("title", "")):
        return False
    if any(norm(a.get(k, "")) != norm(b.get(k, "")) for k in ("brand", "store", "region")):
        return False
    return bool(a.get("brand") or a.get("store")) and all(
        a.get(k) == b.get(k) for k in ("start", "end", "regEnd", "buyEnd")
    )


def discover(catalog, previous, source_ids=None):
    day = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
    known = {
        official_path(x[k])
        for x in catalog["items"]
        for k in ("site", "source", "registration", "rules")
        if x.get(k)
    }
    from shopping import X5_MILKA_PAGE, X5_MILKA_RULES, x5_milka_card
    milka_path = official_path(X5_MILKA_PAGE)
    from organizer_sections import verified_cached_app
    old = previous.get("discovery", {})
    prior = {
        official_path(x["site"]): correct_seven_cache(dict(x))
        for x in old.get("items", [])
        if eligible_offer(x) and still_active(x, str(day)) and official_path(x["site"]) not in known
    }
    from gurman import correct_cached_gurman
    for path, row in prior.items():
        correct_cached_gurman(row)
        if verified_cached_app(row):
            row["kind"] = "Приложение"
        if path==milka_path:
            # This stable official rule URL was verified independently. Fix an
            # old generic document link even if the current fetch fails; don't
            # promote any current dates, products, or participation claims.
            row["rules"]=X5_MILKA_RULES
        # A failed refresh should keep an eligible card, not keep a page title.
        key = "element" if official_path(row["site"]) == "my-element.ru" else ""
        if row.get("title"):
            row["title"] = title_for_card(row["title"], key)

    def scan(spec):
        key, store, url, pattern = spec
        opt = CONFIG.get(key, {})
        cursor = old.get("sources", {}).get(key, {}).get("cursor", 0)
        info = dict(
            name=opt.get("name") or store or opt.get("brand") or key,
            status="unavailable",
            cursor=cursor,
            count=0,
            checkedAt=stamp(),
        )
        fresh = []
        closed = set()
        try:
            if key == "dobry-partners" and opt.get("type") == "partnerSections":
                from organizer_sections import read_sections
                n, parsed, rows, expired = read_sections(fetch_html(url), day)
                info.update(candidates=n, scanned=n, verifiedSections=parsed, errors=0)
                if not parsed:
                    info["parseReason"] = "unverified-rule-layout"
                else:
                    info["status"] = "ok"
                fresh = [(r, None) for r in rows if eligible_offer(r) and official_path(r["site"]) not in known]
                return key, info, fresh, {official_path(u) for u in expired}
            links = listing(key, url, pattern, opt)
            if not links:
                raise ValueError("directory empty")
            linked = len(links)
            links = [(u, l) for u, l in links if official_path(u) not in known]
            info["alreadyCurated"] = linked - len(links)
            # Keep stable ordering within each tier so successive runs rotate normally.
            links.sort(key=lambda pair: not bool(re.search(
                r"регистрир\w*\s+(?:кассов\w+\s+)?чек|загруз\w*\s+(?:кассов\w+\s+)?чек|регистраци\w*\s+(?:кассов\w+\s+)?чек",
                pair[1], re.I
            )))
            n = len(links)
            off = cursor % max(1, n)
            batch = (links[off:] + links[:off])[: min(16, opt.get("limit", 16))]
            info.update(candidates=n, scanned=len(batch), cursor=(off + len(batch)) % max(1, n), errors=0)
            for link, label in batch:
                try:
                    milka = official_path(link)==milka_path
                    explicit_rules = X5_MILKA_RULES if milka else opt.get("rules") if link == opt.get("rulesFor") else None
                    rules = explicit_rules
                    source_error = None
                    try:
                        html = fetch_html(link)
                    except ERRORS as exc:
                        # Only an explicitly configured public document may fill
                        # in for a failed page; the PDF has its own robots check.
                        info["pageReason"] = error_code(exc)
                        if not (explicit_rules and (milka or opt.get("publicRulesFallback"))):
                            raise
                        source_error = exc
                        html = ""
                    if not rules and opt.get("bristolRules"):
                        rules = bristol_rules_link(html, link)
                    if not rules and not opt.get("bristolRules") and not opt.get("ignorePdf"):
                        rules = rules_pdf_link(html, link)
                    if not rules and opt.get("htmlRules"):
                        rules = rules_html_link(html, link)
                    extracted = ""
                    if rules:
                        try:
                            if milka or opt.get("bristolRules") or rules.lower().endswith(".pdf") or (
                                rules == explicit_rules and opt.get("rulesFormat") == "pdf"
                            ):
                                extracted = read_pdf(rules)
                            else:
                                parser = TextOnly()
                                parser.feed(fetch_html(rules))
                                extracted = " ".join(parser.parts)[:100000]
                        except ERRORS as exc:
                            info["rulesReason"] = error_code(exc)
                            info["rulesErrors"] = info.get("rulesErrors", 0) + 1
                    if milka:
                        row = x5_milka_card(extracted,day) if extracted else None
                        if row is False:
                            closed.add(milka_path)
                            row=None
                            info["parseReason"]="outside-purchase-window"
                        elif not row and extracted:
                            info["parseReason"]="unverified-rule-layout"
                        if not row and not extracted:
                            info["parseReason"]="no-rules-text"
                    elif opt.get("bristolRules"):
                        row = bristol_card(link, extracted, day, rules or "")
                    else:
                        row = card(key, store, link, label, html, day, extracted, rules or "")
                    if not row and official_path(link) in prior:
                        visible = TextOnly()
                        visible.feed(html)
                        evidence = extracted + " ; " + " ".join(visible.parts)
                        new_period = registration_dates(evidence) or purchase_dates(evidence)
                        if (
                            new_period
                            and new_period[1] < day
                            and not (
                                prior[official_path(link)].get("regEnd") and not registration_dates(evidence)
                            )
                        ) or re.search("акция (?:уже )?завершена|подвели итоги акции", evidence, re.I):
                            closed.add(official_path(link))
                    if source_error is not None:
                        if not row or not eligible_offer(row):
                            raise source_error
                        info["rulesFallback"] = info.get("rulesFallback", 0) + 1
                        info["pageReason"] = error_code(source_error)
                        if not milka:
                            row["source"] = rules
                    if row and eligible_offer(row) and official_path(rules or "") not in known:
                        fresh.append(
                            (
                                row,
                                (
                                    hashlib.sha256(extracted.encode()).hexdigest()
                                    if len(extracted) > 400
                                    else None
                                ),
                            )
                        )
                except ERRORS as exc:
                    info["errors"] += 1
                    info["reason"] = error_code(exc)
            if not batch or info["errors"] < len(batch):
                info.update(status="ok")
                info.pop("reason", None)
        except ERRORS as exc:
            info["reason"] = error_code(exc)
        return key, info, fresh, closed

    sources = {}
    items = []
    hashes = set()
    specs = [s for s in DIRECTORIES + SITEMAPS if source_ids is None or s[0] in source_ids]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for key, info, fresh, closed in pool.map(scan, specs):
            sources[key] = info
            for path in closed:
                prior.pop(path, None)
            for row, digest in fresh:
                before = prior.get(official_path(row["site"]))
                if before:
                    row["id"] = before["id"]
                    if info.get("rulesErrors") and before.get("regEnd") and not row.get("regEnd"):
                        continue
                if digest and digest in hashes or any(duplicate(row, x) for x in items + catalog["items"]):
                    continue
                if digest:
                    hashes.add(digest)
                items.append(row)
                info["count"] += 1
                metric = "reconfirmed" if before or any(duplicate(row, x) for x in prior.values()) else "new"
                info[metric] = info.get(metric, 0) + 1
    cached = 0
    for row in prior.values():
        if not any(duplicate(row, x) for x in items + catalog["items"]):
            items.append(row)
            cached += 1
    items.sort(key=lambda x: (x.get("kind") != "Чек", x.get("regEnd") or x["end"], x["id"]))
    cutoff = str(day - dt.timedelta(days=90))
    tracked = {
        x["id"]: x
        for x in old.get("tracked", []) + old.get("items", []) + items
        if x.get("results") and max([x.get("end", "")] + [s.get("result") or s.get("draw", "") for s in x.get("stages", []) if not s.get("personal")]) >= cutoff
        and official_path(x["site"]) not in known
    }
    return dict(
        updated=str(day),
        items=items[:200],
        sources=sources,
        cached=cached,
        tracked=list(tracked.values())[-250:],
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Preview official discovery without writing the public monitor")
    parser.add_argument("--catalog", default="catalog.json", type=pathlib.Path)
    parser.add_argument("--previous", type=pathlib.Path)
    parser.add_argument("--source", required=True, action="append",
                        choices=sorted(s[0] for s in DIRECTORIES + SITEMAPS))
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    previous = json.loads(args.previous.read_text(encoding="utf-8")) if args.previous else {}
    result = discover(catalog, previous, set(args.source))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not any(x["status"] == "ok" and x.get("scanned", 0) for x in result["sources"].values()):
        raise SystemExit(2)
