"""Offline and optional actual public rules fixture: SHOP_RULES_PDF=/.../file.pdf."""
import datetime as dt
import json
import os
import pathlib
import sys
import unittest
from unittest.mock import patch

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
import monitor
import shopping

DATE_FIXTURE = "2026-12-19T13:00:00Z"
PDF = """Правила рекламной акции «Акция на кассе» в торговой сети «Бристоль».
1.5. Сроки подачи заявок и приобретения продукции: с 00:00:00 часов 01 декабря 2026 г. по 23:59:59 часов 31 января 2027 г.
2.2. Для участия в Акции необходимо:
Перейти на страницу в разделе «Конкурсы»; затем нажать кнопку «Участвовать».
Приобрести с применением Карты Лояльности Бристоль, привязанной к номеру
телефона, не менее 2 (Двух) единиц продукции в любом ассортименте и сочетании, а именно:
Молочный шоколад Тест 90г
4\f
Шоколад Плотный 110 г х 20
Молочный шоколад Тест 90г
(далее - Продукция)
2.3. Общие условия.
2.3.4. Организатор формирует реестр участников на основе количества чеков участников, прошедших модерацию.
"""
OFFICIAL = "https://prod-cdn.mobile.bristol.ru/images/example987654321"
AUTO = dict(id="auto-shelf-test", rules=OFFICIAL, title="Акция на кассе", zone="Europe/Moscow",
            kind="Карта лояльности", store="Бристоль", buyStart="2026-12-01", buyEnd="2027-01-31", end="2099-12-31")

class ShoppingFacts(unittest.TestCase):
    def test_explicit_skus_minimum_and_page_layout(self):
        facts = shopping.bristol_facts(AUTO, PDF)
        self.assertEqual(facts["minimumUnits"], 2)
        self.assertEqual([x["size"] for x in facts["products"]], ["90 г", "110 г"])
        self.assertEqual(facts["buyEnd"], AUTO["buyEnd"])
        for bad in (
            PDF.replace("90г", "90–80г"),
            PDF.replace("2 (Двух)", "2 (Одной)"),
            PDF.replace("110 г", "неизвестный вес"),
            PDF.replace("Бристоль", "Другой магазин", 1),
            PDF.replace("01 декабря", "10 декабря"),
            PDF.replace("«Конкурсы»", "«Другое»"),
            PDF + "\nЗагрузите фотографию кассового чека на сайте.",
            PDF.replace("прошедших модерацию", "на кассе"),
        ):
            self.assertIsNone(shopping.bristol_facts(AUTO, bad))
        self.assertIsNone(shopping.bristol_facts({**AUTO,"kind":"Чек"}, PDF))
        self.assertIsNone(shopping.bristol_facts({**AUTO,"title":"Другая акция"}, PDF))

    def test_public_allowlist(self):
        self.assertTrue(shopping.supported(AUTO, OFFICIAL))
        for url in (OFFICIAL + "?a=2", OFFICIAL.replace("https:", "http:"),
                    OFFICIAL.replace("ru/images", "ru.fake/images"), shopping.BRISTOL_COPY,
                    "https://somewhere.test/rules.pdf"):
            self.assertFalse(shopping.supported(AUTO, url))
        self.assertTrue(shopping.supported({**AUTO, "id":"bristol-milka-26"}, shopping.BRISTOL_COPY))

    def test_monitor_feed_separate_and_never_promotes_conflict_or_bad_fetch(self):
        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return dt.datetime.fromisoformat(DATE_FIXTURE.replace("Z","+00:00")).astimezone(tz)

        parsed = shopping.bristol_facts(AUTO, PDF)
        catalog = {"items":[AUTO.copy()]}
        before = json.dumps(catalog)
        with patch("monitor.dt.datetime", Clock), patch("monitor.download", return_value=(b"%PDF-checked","application/pdf",None)), \
             patch("monitor.permission", return_value=(True,2)) as permission, patch("shopping.facts_from_pdf", return_value=parsed) as read:
            fresh = monitor.run(catalog,{})
            row = fresh["shopping"][AUTO["id"]]
            self.assertEqual((row["status"],row["source"],row["facts"]),("ok",OFFICIAL,parsed))
            self.assertEqual(json.dumps(catalog),before)
            read.assert_called_once()
            for data in (None,{**parsed,"minimumUnits":3}):
                read.return_value = data
                uncertain = monitor.run(catalog, fresh)["shopping"][AUTO["id"]]
                self.assertEqual(uncertain["status"],"review")
                self.assertEqual(uncertain["facts"],parsed)
                self.assertEqual(uncertain["digest"],row["digest"])
            permission.return_value = (False,0)
            read.reset_mock()
            denied = monitor.run(catalog, fresh)["shopping"][AUTO["id"]]
            self.assertEqual(denied["status"],"blocked")
            self.assertEqual(denied["facts"],parsed)
            read.assert_not_called()
            self.assertFalse(monitor.run({"items":[{**AUTO,"rules":"https://other.example/file.pdf"}]}, fresh)["shopping"])

    def test_x5_explicit_scope_not_skus_and_active_source_fallback(self):
        from discover import card
        fixture = (root/"tests/fixtures/x5_brand_rules_sample.txt").read_text()
        source, page = shopping.X5_DANISSIMO, shopping.X5_DANISSIMO_PAGE
        def discover(raw, day=dt.date(2026,12,19)):
            return card("perek-danissimo","Перекрёсток",page,"","",day,raw,source)
        item=discover(fixture)
        self.assertEqual((item["kind"],item["brand"],item["buyEnd"],item["end"]),
                         ("Карта лояльности","Пример","2026-12-27","2027-02-28"))
        self.assertTrue(shopping.supported(item,source))
        self.assertFalse(shopping.supported({**item,"site":"https://example.com/"},source))
        f=shopping.x5_brand_facts(fixture,page,item)
        self.assertEqual((f["minimumUnits"],f["scope"]), (2,"x5-brand"))
        self.assertNotIn("products",f)
        for bad in (fixture.replace("вся продукция","часть продукции"),
                    fixture.replace("После покупки","").replace("До начала совершения покупок","После покупки"),
                    fixture.replace("в 1 (Одном) чеке","в нескольких чеках"),
                    fixture.replace("всех магазинах","некоторых магазинах"),
                    fixture.replace("2 (Двух)","2 (Трёх)"),
                    fixture.replace("кнопку «Активировать участие/Участвовать»","кнопку «Заказать»")):
            self.assertIsNone(shopping.x5_brand_facts(bad,page,item))
        self.assertIsNone(shopping.x5_brand_facts(fixture,page,{**item,"buyEnd":"2026-12-26"}))
        after=discover(fixture,dt.date(2026,12,28))
        self.assertFalse(after and after.get("summary","").startswith("Перед покупкой активируйте"))
        before=shopping.observation({},source,DATE_FIXTURE,"ok","a"*64,f)
        after=shopping.observation(before,source,DATE_FIXTURE,"ok","b"*64,{**f,"minimumUnits":3})
        self.assertEqual((after["status"],after["facts"]),("review",f))

    def test_x5_milka_uses_only_correct_rule_and_keeps_shelf_thresholds_separate(self):
        from discover import discover, rules_pdf_link
        date = dt.date(2026,12,19)
        fixture=(root/"tests/fixtures/x5_milka_rules_sample.txt").read_text()
        row=shopping.x5_milka_card(fixture,date)
        self.assertEqual((row["store"],row["buyEnd"],row["end"]),
                         ("Пятёрочка, Перекрёсток","2027-01-31","2027-03-02"))
        self.assertEqual(row["rules"],shopping.X5_MILKA_RULES)
        self.assertIn("3, 5 или 7",row["summary"])
        self.assertNotIn("20 000",row["summary"])
        self.assertFalse(shopping.x5_milka_card(fixture,dt.date(2027,2,1)))
        self.assertIsNone(shopping.x5_milka_card(fixture.replace("№2","№1"),date))
        self.assertIsNone(shopping.x5_milka_card(fixture.replace("1 (Одной) штуки","2 (Двух) штук"),date))

        bad="https://x5club.ru/docs/recommendation_technology.pdf"
        self.assertIsNone(rules_pdf_link(f'<a href="{bad}">Правила и условия</a>',shopping.X5_MILKA_PAGE))
        legacy={**row,"id":"auto-existing-milka","rules":bad,"store":"Х5 Клуб"}
        old={"discovery":{"items":[legacy]}}
        class Clock(dt.datetime):
            @classmethod
            def now(cls,tz=None):
                return dt.datetime.fromisoformat(DATE_FIXTURE.replace("Z","+00:00")).astimezone(tz)
        with patch("discover.dt.datetime",Clock), patch("discover.fetch_html",side_effect=TimeoutError), \
             patch("discover.read_pdf",return_value=fixture) as read:
            found=discover({"items":[]},old,["x5-milka-rules"])
            read.assert_called_once_with(shopping.X5_MILKA_RULES)
            self.assertEqual((found["items"][0]["id"],found["items"][0]["rules"]),("auto-existing-milka",shopping.X5_MILKA_RULES))
            self.assertEqual(found["items"][0]["store"],"Пятёрочка, Перекрёсток")
            self.assertEqual(found["sources"]["x5-milka-rules"]["pageReason"],"timeout")
            read.side_effect=ValueError("robots denied")
            blocked=discover({"items":[]},old,["x5-milka-rules"])
            self.assertEqual(blocked["items"][0]["store"],"Х5 Клуб")
            self.assertEqual(blocked["items"][0]["rules"],shopping.X5_MILKA_RULES)
            for key,value in (("rulesReason","robots"),("parseReason","no-rules-text")):
                self.assertEqual(blocked["sources"]["x5-milka-rules"][key],value)
            read.side_effect=None
            read.return_value="Замена документа: политика сайта."
            unwitnessed=discover({"items":[]},old,["x5-milka-rules"])
            self.assertEqual(unwitnessed["sources"]["x5-milka-rules"]["parseReason"],"unverified-rule-layout")

    @unittest.skipUnless(os.getenv("X5_MILKA_TEXT"),"optional independently obtained official text")
    def test_actual_milka_clauses(self):
        text=pathlib.Path(os.environ["X5_MILKA_TEXT"]).read_text()
        row=shopping.x5_milka_card(text,dt.date(2026,12,19))
        self.assertEqual((row["buyEnd"],row["end"]),("2027-01-31","2027-03-02"))

    @unittest.skipUnless(os.getenv("X5_RULES_TEXT"),"optional official search extract text")
    def test_actual_x5_rules_text(self):
        raw=pathlib.Path(os.environ["X5_RULES_TEXT"]).read_text()
        f=shopping.x5_brand_facts(raw,shopping.X5_DANISSIMO_PAGE)
        self.assertEqual((f["brand"],f["minimumUnits"],f["buyEnd"],f["campaignEnd"]),
                         ("Даниссимо",2,"2026-12-27","2027-02-28"))

    @unittest.skipUnless(os.getenv("SHOP_RULES_PDF"),"optional independently fetched PDF")
    def test_actual_bristol_public_rules(self):
        items=json.loads((root/"catalog.json").read_text())["items"]
        card=next(a for a in items if a["id"]=="bristol-milka-26")
        facts=shopping.facts_from_pdf(card,pathlib.Path(os.environ["SHOP_RULES_PDF"]).read_bytes())
        self.assertEqual(facts["minimumUnits"],1)
        self.assertEqual({p["size"] for p in facts["products"] if "picnic" in p["name"].lower()},{"52 г","55 г","76 г"})
        self.assertGreater(len(facts["products"]),30)

if __name__ == "__main__":
    unittest.main()
