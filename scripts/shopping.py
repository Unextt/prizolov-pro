"""Conservative shopping facts from known public rules; no inferred SKUs or account use."""
import re
import hashlib
import subprocess

# An independently public copy already catalogued for this specific campaign.
BRISTOL_COPY = "https://probnick.ru/wp-content/uploads/2026/12/rules_milka_bristol.pdf"

# Existing official, publicly linked X5 rules; unknown hosts or endpoints are not
# used. The current monitor honors robots before loading the document.
X5_DANISSIMO = "https://x5club.ru/api/secure/file-storage/file/public?filekey=e5bf357b-393a-40e9-ace8-dff012e8c8cb"
X5_DANISSIMO_PAGE = "https://x5club.ru/danissimo_sparkle"
X5_SCOPE = "x5-brand"


def supported(item, url):
    if item.get("zone") != "Europe/Moscow" or not url:
        return False
    if url == X5_DANISSIMO:
        return item.get("store") == "Перекрёсток" and item.get("site") == X5_DANISSIMO_PAGE
    if item.get("store") != "Бристоль":
        return False
    if url == BRISTOL_COPY:
        return item.get("id") == "bristol-milka-26"
    return bool(re.fullmatch(r"https://prod-cdn\.mobile\.bristol\.ru/images/[a-z0-9]{12,64}", url))


def norm(value):
    return re.sub(r"[\W_]+", "", value.casefold().replace("ё", "е"))


def bristol_facts(item, layout):
    # A supported template must say precisely which action, in what order, and
    # what the boxed list means. Do not recover fragments from arbitrary pages.
    head = re.search(
        r"правила\s+(?:проведения\s+)?(?:рекламной\s+)?акции\s+«([^»]{5,100})»"
        r"\s+в\s+торговой\s+сети\s+«?Бристоль", layout[:700], re.I,
    )
    if not head or norm(head[1]) != norm(item.get("title", "")) or item.get("kind") != "Карта лояльности":
        return None
    from discover import dates

    flat = " ".join(layout.split())
    flat = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\s+час(?:а|ов)?\b", " ", flat, flags=re.I)
    window = re.search(r"сроки подачи заявок и приобретения продукции:\s*([^;]{20,154})", flat, re.I)
    checked = dates(window[1]) if window else None
    if not checked or tuple(map(str, checked)) != (item.get("buyStart"), item.get("buyEnd")):
        return None
    clause = re.search(r"^\s*2\.2\.\s+Для участия в Акции необходимо:\s*(.*?)^\s*2\.3\.", layout, re.I | re.S | re.M)
    if not clause:
        return None
    step = " ".join(clause[1].split())
    if not re.search(r"разделе «Конкурсы»[^.]{0,230}кнопку «Участвовать»", step, re.I):
        # The source uses two bullets, each ending in a semicolon.
        return None
    # Do not assume a loyalty promotion never needs a receipt. Require a registry
    # built from moderated receipts, and reject any explicit upload instructions
    # (including rules outside the purchase paragraph).
    if not re.search(r"формирует реестр.{0,220}чеков участников, прошедших модерацию", flat, re.I):
        return None
    if re.search(
        r"(?:загруз|отправ|зарегистр|предостав)\w*(?:\s+[\w-]+){0,3}\s+(?:кассов\w*\s+)?чек"
        r"|отдельн\w*\s+регистрац\w*\s+чека", flat, re.I,
    ):
        return None
    products = re.search(
        r"с применением\s+Карты Лояльности Бристоль,\s*привязанной к номеру\s+телефона,\s*"
        r"не менее ([1-5])\s*\((Одной|Двух|Тр[её]х|Четыр[её]х|Пяти)\)\s+единиц\w* продукции"
        r"\s+в любом ассортименте и сочетании,\s*а именно:\s*\n"
        r"(.*?)^\s*\(далее\s*[-–—]\s*Продукция\)\s*$",
        clause[1], re.I | re.S | re.M,
    )
    if not products or norm(products[2]) != ("одной", "двух", "трех", "четырех", "пяти")[int(products[1]) - 1]:
        return None
    # Require every non-page line to be a complete entry with a printed weight.
    # A trailing warehouse quantity (e.g. «55г х 35») is not a purchase minimum.
    rows = []
    for line in products[3].splitlines():
        line = " ".join(line.split())
        if not line or line.isdigit():
            continue
        row = re.fullmatch(
            r"([\w «»\"'(),&+.\-/]{4,94}?)\s+(\d{1,4}(?:[.,]\d{1,3})?(?:\s*[-–]\s*\d{1,4}(?:[.,]\d{1,3})?)?)\s*"
            r"(г|кг|мл|л)(?:\s+[хx×]\s+\d{1,3})?", line, re.I,
        )
        if not row or not re.match(r"[А-ЯЁA-Z]", row[1], re.I):
            return None
        name = row[1].strip()
        amount = re.sub(r"\s*[-–]\s*", "–", row[2].replace(".", ","))
        name = name.replace('"', '')
        name = re.sub(r"[А-ЯЁ]{3,}", lambda m:m[0].lower(), name)
        name = name[:1].upper() + name[1:]
        endpoints = [float(n.replace(",", ".")) for n in amount.split("–")]
        if not name or not 0 < endpoints[0] <= endpoints[-1]:
            return None
        val = {"name": name, "size": amount + " " + row[3].lower()}
        if val not in rows:
            rows.append(val)
    if not 1 <= len(rows) <= 64:
        return None
    return {"minimumUnits": int(products[1]), "products": rows,
            "buyStart": str(checked[0]), "buyEnd": str(checked[1])}


def x5_brand_facts(layout, page, item=None):
    # Reusable *whole brand* template; never synthesize a SKU, flavours, or pack
    # sizes when the source only identifies the brand. All fields need textual evidence.
    from discover import dates
    text = " ".join(layout.replace("\u00ad", "").split())
    head = re.search(r"правила\s+(?:проведения\s+)?рекламной акции «([^»]{5,100})»", text[:200], re.I)
    def clause(number, stop):
        match = re.search(r"(?<![.\d])"+re.escape(number)+r"\.?[ ]+(.+?)\s+"+re.escape(stop)+r"\.?(?=[ ])", text, re.I)
        return match[1] if match else ""
    def remove_clock(value):
        return re.sub(r"\d{1,2}\s+(?:час\w*|минут\w*|секунд\w*)\b", "", value, flags=re.I)
    full = clause("1.5","1.6")
    window = dates(remove_clock(full)) if re.search(r"^Сроки проведения Акции",full,re.I) else None
    date_section = clause("1.6","1.7")
    whole = clause("1.16","1.17")
    channels = clause("1.17","1.18")
    identity = clause("2.2.1","2.2.2")
    activation = clause("2.2.2.1","2.2.3")
    purchase = clause("2.2.3","2.3")
    brand = re.fullmatch(r"В Акции участвует вся продукция под брендом «([А-ЯЁA-Z0-9][А-ЯЁA-Z0-9 .-]{1,39})» \(далее\s*[-–—]\s*«Продукция»\)\.?", whole, re.I)
    date_section = remove_clock(date_section)
    checked = dates(date_section) if re.search(r"^Сроки приобретения Продукции.*активации участия", date_section,re.I) else None
    if not head or not checked or not window or not (window[0] <= checked[0] <= checked[1] <= window[1]) or not brand or not re.search(re.escape(page).replace("https:", "https?:"), text, re.I):
        return None
    if not re.search(r"во всех магазинах.+«Перекр[её]сток» и «Перекр[её]сток Доставка»",channels,re.I):
        return None
    if not re.search(r"авторизац\w+ своего аккаунта [XХ]5ID",identity,re.I):
        return None
    if not re.search(r"До начала совершения покупок.+нажать кнопку «Активировать участие/Участвовать»", activation,re.I):
        return None
    qty = re.search(r"под товарным знаком «"+re.escape(brand[1])+r"».{0,95}от ([1-5]) \((Одной|Двух|Тр[её]х|Четыр[её]х|Пяти)\) штук в 1 \(Одном\) чеке с применением карты «[ХX]5 Клуба»", purchase, re.I)
    if not qty or norm(qty[2]) != ("одной","двух","трех","четырех","пяти")[int(qty[1])-1]:
        return None
    if re.search(r"(?:за исключением|кроме)\s+(?:отдельн\w+\s+)?(?:товар|продукц|бренд)|(?:товар|продукц|бренд)\w*[^.]{0,35}не участву\w*", whole+" "+purchase, re.I):
        return None
    if item and (norm(item.get("title","")) != norm(head[1]) or item.get("kind") != "Карта лояльности"
                or tuple(map(str,checked)) != (item.get("buyStart"),item.get("buyEnd"))):
        return None
    return {"scope":X5_SCOPE,"brand":brand[1],"minimumUnits":int(qty[1]),"title":head[1],
            "buyStart":str(checked[0]),"buyEnd":str(checked[1]),"campaignEnd":str(window[1])}


def facts_from_pdf(item, raw):
    if not raw.startswith(b"%PDF-"):
        return None
    layout = subprocess.run(
        ["pdftotext", "-layout", "-f", "1", "-l", "8", "-", "-"],
        input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12, check=True,
    ).stdout
    if len(layout) > 160_000:
        return None
    text = layout.decode("utf-8", errors="strict")
    if item.get("rules") == X5_DANISSIMO:
        return x5_brand_facts(text, X5_DANISSIMO_PAGE, item)
    return bristol_facts(item, text)

X5_MILKA_PAGE = "https://x5club.ru/milka_newyear"
X5_MILKA_RULES = "https://x5club.ru/api/secure/lk-loyalty/docs/file/milka"


def x5_milka_card(rules, day):
    """Verify base and monthly tiers; link each appendixed assortment rather than guessing items."""
    from discover import dates

    text = " ".join(rules.split())
    if not re.search(r"правила рекламной акции «Отмечайте нежность вместе» в торговых сетях «Пят[её]рочка» и «Перекр[её]сток»", text[:450], re.I):
        return None
    def section(n, end):
        m = re.search(r"(?<![.\d])"+re.escape(n)+r"\.\s+(.+?)\s+"+re.escape(end)+r"\.(?=\s)", text, re.I)
        return m[1] if m else ""
    def clock(t):
        return re.sub(r"\d{1,2}\s+(?:час\w*|минут\w*|секунд\w*)\b", "", t, flags=re.I)
    full = section("1.2.1","1.2.2")
    purchase = section("1.2.2","1.2.3")
    general = dates(clock(full)) if full.startswith("Сроки проведения Акции") else None
    buy = dates(clock(purchase)) if purchase.startswith("Сроки приобретения Продукции") else None
    if not general or not buy or not general[0] <= buy[0] <= buy[1] <= general[1]:
        return None
    for store, number in ((r"Пят[её]рочка",1),(r"Перекр[её]сток",2)):
        if not re.search(r"для Торговой сети «"+store+r"» указан в Приложении №\s*"+str(number), text, re.I):
            return None
    if not re.search(r"авторизации своего аккаунта [XХ]5ID", section("2.3.2","2.3.3"), re.I):
        return None
    if not re.search(r"Нажать на кнопку «Участвовать»", section("2.3.3","2.3.4"), re.I):
        return None
    basket = section("2.3.4","2.3.5")
    if not re.search(r"предъявлением активной карты программы лояльности «[ХX]5 Клуб»",basket,re.I) or not re.search(
        r"«Пят[её]рочка доставка» / «Перекр[её]сток доставка продуктов»",basket,re.I
    ) or not re.search(r"привязанная к [XХ]5ID профилю",basket,re.I):
        return None
    for n, amount, spelling in ((6,1,"Одной"),(7,3,"Тр[её]х"),(8,5,"Пяти"),(9,7,"Семи")):
        step = section("2.3."+str(n),"2.3."+str(n+1))
        where = r"Еженедельных призов.+Главного Приза" if n==6 else r"Ежемесячных призов"
        if not re.search(where,step,re.I) or not re.search(r"от "+str(amount)+r" \("+spelling+r"\) штук[аи]? в одном чеке",step,re.I):
            return None
    if not buy[0] <= day <= buy[1]:
        return False
    return {
        "id":"auto-"+hashlib.sha256(f"x5:milka-newyear:{buy[0]}".encode()).hexdigest()[:20],
        "title":"Отмечайте нежность вместе","brand":"Milka","kind":"Карта лояльности","store":"Пятёрочка, Перекрёсток",
        "region":"Россия","zone":"Europe/Moscow","site":X5_MILKA_PAGE,"source":X5_MILKA_PAGE,"registration":X5_MILKA_PAGE,
        "rules":X5_MILKA_RULES,"checked":str(day),"start":str(general[0]),"end":str(general[1]),
        "buyStart":str(buy[0]),"buyEnd":str(buy[1]),"stages":[],
        "product":"Товары из списка своей сети. Пятёрочка: приложение № 1. Перекрёсток: приложение № 2.",
        "loyalty":"Карта Х5 Клуба, привязанная к тому же Х5 ID",
        "summary":"Войдите через Х5 ID и нажмите «Участвовать» на сайте акции. Купите товары из списка своей сети с той же картой Х5 Клуба. Для еженедельного и итогового розыгрыша: от 1 товара в чеке. Для разных ежемесячных призов: от 3, 5 или 7 товаров в одном чеке, чеки не складываются. Подходят магазины и их официальная доставка.",
        "point":"Пункты 1.2, 1.15–1.16, 2.3.2–2.3.9 и приложения № 1–2. Вес и артикулы сверяйте в приложении выбранной сети.",
    }


def observation(prior, source, checked, status, digest="", facts=None):
    """Keep accepted facts on a bad fetch/ambiguous change, but never label them current."""
    same = prior if prior.get("source") == source else {}
    row = {**same, "source": source, "checkedAt": checked, "status": status}
    if facts and status == "ok":
        if same.get("facts") and same["facts"] != facts:
            row["status"] = "review"
        else:
            row.update(facts=facts, digest=digest, acceptedAt=checked)
    return row
