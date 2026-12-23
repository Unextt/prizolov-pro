"""Region-specific participation terms, only for the official Gurman campaign."""
import re

GURMAN_PAGE = "https://shopgurman.ru/iphonezakolbasu/"
GURMAN_RULES = GURMAN_PAGE + "rules.html"
GURMAN_ID = "auto-1ac4854e30efa04a3f8a"


def terms_from_rules(text):
    """Return local thresholds only when current rules prove all obligations."""
    pattern = (
        r"чек на сумму не менее (\d{1,6}) рублей "
        r"\(в Костромской, Ивановской, Ярославской и Владимирской обл\.\) и (\d{1,6}) рублей "
        r"\(Москва и Московская обл\. и Тверь\) после применения всех скидок"
    )
    amounts = set(re.findall(pattern, " ".join(text.split()), re.I))
    if len(amounts) != 1:
        return None
    _, local = map(int, next(iter(amounts)))
    flat = " ".join(text.split())
    steps = set(re.findall(r"1 шаг из (\d{1,2})", flat, re.I))
    minimum = set(re.findall(
        r"минимальное количество шагов для получения гарантированного приза\s*[—–-]\s*(\d{1,2}) шаг", flat, re.I))
    raffle = set(re.findall(r"в розыгрыше главного приза участвуют все участники, завершившие (\d{1,2}) шаг", flat, re.I))
    if not (steps == minimum == raffle and len(steps) == 1 and local > 0):
        return None
    n = int(next(iter(steps)))
    if not n or not all(re.search(p, flat, re.I) for p in (
        r"предъявить бонусную карту или назвать номер телефона, зарегистрированный в программе",
        r"в акции учитываются покупки любых товаров в фирменных торговых точках, за исключением покупок с доставкой",
        r"шаги фиксируются автоматически в программе лояльности",
    )):
        return None
    return n, local


def apply_terms(row, facts):
    count, minimum = facts
    amount = f"{minimum:,}".replace(",", " ")
    total = f"{count * minimum:,}".replace(",", " ")
    row.update(
        region="Москва и Московская область",
        kind="Карта лояльности",
        min=str(minimum),
        product="Любые товары в фирменных магазинах",
        loyalty="Бонусная карта или привязанный номер телефона при каждой покупке",
        summary=f"Москва и МО: {count} отдельных чеков, каждый от {amount} ₽ после скидок (всего от {total} ₽). "
                "Один чек — один шаг. Предъявляйте бонусную карту или называйте привязанный номер телефона. "
                "Шаги учитываются автоматически. Только фирменные магазины; доставка не участвует. "
                "Проверьте адрес магазина на сайте.",
        point="Правила акции, пп. 2.2, 3.1–3.3, 6.1. Минимум покупки указан за один чек в Москве и МО.",
    )
    # This is loyalty participation, not receipt-upload enrollment.
    row.pop("registration", None)
    row.pop("regStart", None)
    row.pop("regEnd", None)
    return row


def correct_cached_gurman(row):
    """Repair the known December 2026 legacy row, not any future promotion.

    Official campaign rules and FAQ for precisely this offer agree on 800 RUB
    per receipt, five receipts and in-store only. Retain the old checked date
    and ID, and still require live rules on subsequent fresh discoveries.
    """
    if (
        row.get("id") == GURMAN_ID and row.get("site") == row.get("source") == GURMAN_PAGE
        and row.get("rules") == GURMAN_RULES and row.get("store") == "Мясной Гурман"
        and row.get("buyStart") == "2026-12-01" and row.get("buyEnd") == "2026-12-27"
        and row.get("min") == "600" and row.get("kind") == "Покупка или заказ"
        and not row.get("region")
    ):
        apply_terms(row, (5, 800))
    return row
